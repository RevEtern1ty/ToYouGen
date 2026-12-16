"""Package customer files separately from internal product provenance."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from core.application.repurpose.ids import new_repurpose_id
from core.application.repurpose.marketplace import (
    get_marketplace_adapter,
    get_marketplace_adapter_by_version,
)
from core.application.repurpose.listing_service import ListingStudioService
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.repurpose import (
    ProductFamily,
    ProductRevision,
    ProductVariant,
    get_recipe,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_publish_directory
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


REPURPOSE_EXPORTER_VERSION = "repurpose-export/3"
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class RepurposeExportService:
    """Publish immutable, self-contained customer packages from approved revisions."""

    def __init__(
        self,
        *,
        store: RepurposeStore | None = None,
        products: ProductService | None = None,
        renderer: RepurposeRenderingService | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self.store = store or RepurposeStore()
        self.products = products or ProductService(store=self.store)
        self.renderer = renderer or RepurposeRenderingService(
            store=self.store, products=self.products
        )
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory
        self.listing_studio = ListingStudioService()

    def export(
        self,
        topic_id: str,
        product_id: str,
        *,
        expected_revision_id: str,
        variant_id: str | None = None,
    ) -> dict[str, Any]:
        product = self.products.get_product(topic_id, product_id)
        record = product["record"]
        if record["current_revision_id"] != expected_revision_id:
            raise ArtifactConflictError("repurpose product changed since it was loaded")
        if record["approved_revision_id"] != expected_revision_id:
            raise ValidationError("the current product revision must be approved")
        if product["stale"]:
            raise ValidationError("stale products cannot be exported")
        validation = product.get("validation")
        if not validation or not validation.get("valid"):
            raise ValidationError("a passing current validation report is required")
        revision = ProductRevision.from_dict(product["revision"])
        variant = self._variant(topic_id, product_id, revision, variant_id)
        if variant is not None and revision.family == ProductFamily.BUNDLE:
            raise ValidationError("bundle variants are not exported separately")
        listing_revision = _listing_revision(revision, variant)
        export_id = self._new_id("export")
        created_at = _timestamp(self._clock())
        root = self.store.export_root(topic_id, product_id, export_id)

        def build(staging: Path) -> None:
            for name in ("customer_files", "listing", "previews", "internal"):
                (staging / name).mkdir(parents=True, exist_ok=True)
            if revision.family == ProductFamily.BUNDLE:
                member_manifests = self._copy_bundle_members(revision, staging)
                render_manifest = None
            else:
                render_manifest = self.renderer.render_full(
                    topic_id,
                    product_id,
                    revision_id=revision.revision_id,
                    variant_id=variant.variant_id if variant else None,
                )
                member_manifests = []
                self._copy_render(topic_id, revision, render_manifest, staging)
            self._write_listing(listing_revision, staging)
            self._write_readme(listing_revision, staging)
            listing_artifacts = self.listing_studio.build(
                listing_revision,
                staging,
                render_manifest=render_manifest,
                member_manifests=member_manifests,
            )
            self._write_internal(
                revision,
                validation,
                render_manifest,
                staging,
                variant=variant,
            )
            _write_customer_zip(staging)
            _write_marketplace_zip(staging)
            adapter = (
                get_marketplace_adapter_by_version(variant.marketplace_profile)
                if variant
                else get_marketplace_adapter(
                    revision.listing.marketplace,
                    revision.listing.profile_version,
                )
            )
            package_issues = adapter.validate_package(
                (staging / "marketplace_package.zip",)
            )
            if any(item["severity"] == "blocker" for item in package_issues):
                codes = ", ".join(str(item["code"]) for item in package_issues)
                raise ValidationError(f"marketplace package is blocked: {codes}")
            inventory = _inventory(staging)
            profile = adapter.profile
            manifest = {
                "schema_version": 1,
                "exporter_version": REPURPOSE_EXPORTER_VERSION,
                "export_id": export_id,
                "topic_id": topic_id,
                "product_id": product_id,
                "revision_id": revision.revision_id,
                "revision_sha256": revision.revision_sha256,
                "variant_id": variant.variant_id if variant else "default",
                "variant_sha256": variant.effective_design_sha256 if variant else None,
                "created_at": created_at,
                "marketplace_profile": profile.to_dict(),
                "marketplace_package_check": {
                    "passed": not package_issues,
                    "reason_codes": [item["code"] for item in package_issues],
                    "uploaded_files": 1,
                    "maximum_files": profile.max_files,
                    "maximum_file_size_bytes": profile.max_file_size_bytes,
                },
                "product_family": revision.family.value,
                "recipe": f"{revision.recipe_id}.v{revision.recipe_version}",
                "member_exports": member_manifests,
                "buyer_experience": {
                    "path": "listing/buyer_experience.json",
                    "customer_file_count": listing_artifacts["buyer_experience"]["customer_file_count"],
                    "derived_from_actual_artifacts": True,
                },
                "listing_mockups": listing_artifacts["mockups"],
                "files": inventory,
                "customer_archive": "customer_download.zip",
                "marketplace_archive": "marketplace_package.zip",
                "immutable": True,
            }
            (staging / "internal" / "export_manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )

        atomic_publish_directory(root, build, replace_existing=False)
        self.store.register_export(
            topic_id, product_id, export_id, updated_at=created_at
        )
        manifest = _read_object(root / "internal" / "export_manifest.json")
        log(
            "[REPURPOSE] export published | "
            f"Topic={topic_id} | Product={product_id} | Export={export_id} | "
            f"Files={len(manifest['files'])}"
        )
        return manifest

    def _copy_render(
        self,
        topic_id: str,
        revision: ProductRevision,
        manifest: dict[str, Any],
        staging: Path,
    ) -> None:
        render_root = (
            self.store.render_root(topic_id, revision.product_id, revision.revision_id)
            / manifest["render_id"]
        )
        for item in manifest.get("files", []):
            relative = _safe_relative(item.get("path"))
            source = render_root.joinpath(*relative.parts)
            if not source.is_file() or _sha256_file(source) != item.get("sha256"):
                raise ValidationError("rendered file failed export integrity check")
            if relative.parts[0] == "customer_files":
                destination = staging.joinpath(*relative.parts)
            elif relative.parts[0] == "previews":
                destination = staging.joinpath(*relative.parts)
            else:
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    def _copy_bundle_members(
        self,
        revision: ProductRevision,
        staging: Path,
    ) -> list[dict[str, str]]:
        bindings: list[dict[str, str]] = []
        used_names: set[str] = set()
        for index, member in enumerate(revision.member_revisions, start=1):
            product_id = member["product_id"]
            revision_id = member["revision_id"]
            product = self.products.get_product(
                revision.topic_id, product_id, revision_id
            )
            if not product["approved"] or product["stale"]:
                raise ValidationError(f"bundle member is no longer ready: {product_id}")
            manifests = [
                item
                for item in product["exports"]
                if item.get("revision_id") == revision_id
            ]
            if not manifests:
                raise ValidationError(f"bundle member has no bound export: {product_id}")
            manifest = manifests[0]
            member_export_id = str(manifest["export_id"])
            source_root = self.store.export_root(
                revision.topic_id, product_id, member_export_id
            )
            member_revision = ProductRevision.from_dict(product["revision"])
            recipe_name = get_recipe(
                member_revision.recipe_id,
                member_revision.recipe_version,
            ).display_name
            folder = _unique_name(
                f"{index:02d}_{_safe_name(recipe_name)}", used_names
            )
            destination = staging / "customer_files" / "members" / folder
            shutil.copytree(source_root / "customer_files", destination)
            listing_source = source_root / "listing"
            if listing_source.is_dir():
                shutil.copytree(
                    listing_source,
                    staging / "listing" / "members" / folder,
                )
            preview_source = source_root / "previews"
            if preview_source.is_dir():
                shutil.copytree(
                    preview_source,
                    staging / "previews" / "members" / folder,
                )
            bindings.append(
                {
                    "product_id": product_id,
                    "revision_id": revision_id,
                    "export_id": member_export_id,
                    "folder": folder,
                }
            )
        return bindings

    def _write_listing(self, revision: ProductRevision, staging: Path) -> None:
        listing = revision.listing.to_dict()
        (staging / "listing" / "listing.json").write_text(
            json.dumps(listing, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        text = "\n\n".join(
            (
                listing["title"],
                listing["short_summary"],
                listing["description"],
                "Tags: " + ", ".join(listing["tags"]),
                "Contents:\n- " + "\n- ".join(listing["contents"]),
                "File formats: " + ", ".join(listing["file_formats"]),
                "Printing:\n" + listing["printing_instructions"],
                "Usage:\n" + listing["usage_notes"],
                "AI disclosure:\n" + listing["ai_disclosure"],
            )
        )
        (staging / "listing" / "listing.txt").write_text(text, encoding="utf-8")

    def _write_readme(self, revision: ProductRevision, staging: Path) -> None:
        if revision.language.casefold().startswith("ru"):
            body = (
                f"{revision.title}\n\n"
                "\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 PDF \u043f\u043e\u0434 \u0440\u0430\u0437\u043c\u0435\u0440 \u0432\u0430\u0448\u0435\u0439 \u0431\u0443\u043c\u0430\u0433\u0438 \u0438 \u043f\u0435\u0447\u0430\u0442\u0430\u0439\u0442\u0435 \u0432 "
                "\u0438\u0441\u0445\u043e\u0434\u043d\u043e\u043c \u043c\u0430\u0441\u0448\u0442\u0430\u0431\u0435. \u041e\u0442\u0434\u0435\u043b\u044c\u043d\u044b\u0435 PNG-\u043a\u0430\u0440\u0442\u043e\u0447\u043a\u0438, \u0435\u0441\u043b\u0438 \u043e\u043d\u0438 \u0435\u0441\u0442\u044c, "
                "\u043f\u043e\u0434\u0433\u043e\u0442\u043e\u0432\u043b\u0435\u043d\u044b \u0432 300 DPI. \u0426\u0432\u0435\u0442\u0430 sRGB \u0440\u0430\u0441\u0441\u0447\u0438\u0442\u0430\u043d\u044b \u043d\u0430 \u0434\u043e\u043c\u0430\u0448\u043d\u044e\u044e \u043f\u0435\u0447\u0430\u0442\u044c. "
                "\u042d\u0442\u043e \u0446\u0438\u0444\u0440\u043e\u0432\u0430\u044f \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0430.\n"
            )
        else:
            body = (
                f"{revision.title}\n\n"
                "Choose the PDF that matches your paper size and print at actual size. "
                "Individual PNG files are 300 DPI where included. Colors are sRGB and "
                "intended for home printing. This package is a digital download.\n"
            )
        (staging / "customer_files" / "README.txt").write_text(body, encoding="utf-8")

    def _write_internal(
        self,
        revision: ProductRevision,
        validation: dict[str, Any],
        render_manifest: dict[str, Any] | None,
        staging: Path,
        *,
        variant: ProductVariant | None = None,
    ) -> None:
        (staging / "internal" / "product_revision.json").write_text(
            json.dumps(revision.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (staging / "internal" / "validation_report.json").write_text(
            json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if render_manifest:
            (staging / "internal" / "render_manifest.json").write_text(
                json.dumps(render_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        if variant is not None:
            (staging / "internal" / "product_variant.json").write_text(
                json.dumps(variant.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

    def _variant(
        self,
        topic_id: str,
        product_id: str,
        revision: ProductRevision,
        variant_id: str | None,
    ) -> ProductVariant | None:
        if not variant_id or variant_id == "default":
            return None
        state = self.store.load_engine_state(topic_id)
        if state is None:
            raise ValidationError("product variant not found")
        variant = next((item for item in state.variants if item.variant_id == variant_id), None)
        if variant is None or variant.product_id != product_id:
            raise ValidationError("product variant not found")
        if variant.base_revision_id != revision.revision_id:
            raise ValidationError("product variant is stale for this revision")
        return variant

    def _new_id(self, prefix: str) -> str:
        if self._id_factory:
            return self._id_factory(prefix)
        return new_repurpose_id(prefix)

    @staticmethod
    def download_filename(manifest: dict[str, Any], package: str) -> str:
        """Return a stable, customer-readable name for an HTTP download."""
        if package not in {"customer", "marketplace"}:
            raise ValidationError("export package must be customer or marketplace")
        recipe_value = str(manifest.get("recipe", "")).rsplit(".v", 1)[0]
        try:
            label = get_recipe(recipe_value).display_name
        except ValidationError:
            label = "Repurpose Product"
        suffix = "Customer_Files" if package == "customer" else "Marketplace_Package"
        profile = manifest.get("marketplace_profile")
        if package == "marketplace" and isinstance(profile, dict):
            try:
                suffix = get_marketplace_adapter(
                    str(profile["marketplace"]), str(profile["profile_version"])
                ).package_label()
            except (KeyError, ValidationError):
                pass
        return f"{_safe_name(label)}_{suffix}.zip"


def _write_customer_zip(staging: Path) -> None:
    archive = staging / "customer_download.zip"
    roots = [staging / "customer_files"]
    _write_archive(staging, archive, roots=roots)


def _listing_revision(
    revision: ProductRevision,
    variant: ProductVariant | None,
) -> ProductRevision:
    if variant is None:
        return revision
    adapter = get_marketplace_adapter_by_version(variant.marketplace_profile)
    audience = variant.audience.value.replace("_", " ")
    russian = variant.language.casefold().startswith("ru")
    variant_note = (
        f"\u0412\u0430\u0440\u0438\u0430\u043d\u0442: {variant.language.upper()}, {variant.page_size}, "
        f"\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u043e\u0432: {variant.content_count}, "
        f"\u0430\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u044f: {audience}, \u0442\u0435\u043c\u0430: {variant.theme_id}, "
        f"\u043f\u043b\u043e\u0442\u043d\u043e\u0441\u0442\u044c: {variant.density}."
        if russian
        else (
            f"Variant: {variant.language.upper()}, {variant.page_size}, "
            f"{variant.content_count} content items, {audience} audience, "
            f"{variant.theme_id} theme, {variant.density} density."
        )
    )
    variant_contents = (
        (
            f"\u042f\u0437\u044b\u043a: {variant.language.upper()}",
            f"\u0420\u0430\u0437\u043c\u0435\u0440 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u044b: {variant.page_size}",
            f"\u0410\u0443\u0434\u0438\u0442\u043e\u0440\u0438\u044f: {audience}",
            f"\u0422\u0435\u043c\u0430: {variant.theme_id.replace('_', ' ')}",
        )
        if russian
        else (
            f"Language: {variant.language.upper()}",
            f"Page size: {variant.page_size}",
            f"Audience: {audience.title()}",
            f"Theme: {variant.theme_id.replace('_', ' ').title()}",
        )
    )
    listing = replace(
        revision.listing,
        marketplace=adapter.profile.marketplace,
        profile_version=adapter.profile.profile_version,
        description=(
            f"{revision.listing.description}\n\n"
            f"{variant_note}"
        ),
        contents=(
            *revision.listing.contents,
            *variant_contents,
        ),
    )
    return replace(
        revision,
        language=variant.language,
        listing=listing,
        revision_sha256="",
    )


def _write_marketplace_zip(staging: Path) -> None:
    archive = staging / "marketplace_package.zip"
    roots = [staging / "listing", staging / "previews"]
    _write_archive(
        staging,
        archive,
        roots=roots,
        extra=((staging / "customer_download.zip", PurePosixPath("customer_download.zip")),),
    )


def _write_archive(
    staging: Path,
    archive: Path,
    *,
    roots: list[Path],
    extra: tuple[tuple[Path, PurePosixPath], ...] = (),
) -> None:
    entries: list[tuple[Path, PurePosixPath]] = []
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = PurePosixPath(path.relative_to(staging).as_posix())
            _safe_relative(relative.as_posix())
            entries.append((path, relative))
    entries.extend(extra)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as output:
        for path, relative in entries:
            info = zipfile.ZipInfo(relative.as_posix(), date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            output.writestr(info, path.read_bytes())


def _inventory(root: Path) -> list[dict[str, Any]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
        }
        for path in sorted(item for item in root.rglob("*") if item.is_file())
    ]


def _safe_relative(value: Any) -> PurePosixPath:
    if not isinstance(value, str) or not value:
        raise ValidationError("export path must be a non-empty string")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or any(part in {"", "."} for part in path.parts):
        raise ValidationError("unsafe export path")
    return path


def _safe_name(value: str) -> str:
    compact = _SAFE_NAME_RE.sub("_", value.strip()).strip("._-")
    return compact[:80] or "product"


def _unique_name(value: str, used: set[str]) -> str:
    candidate = value
    suffix = 2
    while candidate.casefold() in used:
        candidate = f"{value}_{suffix}"
        suffix += 1
    used.add(candidate.casefold())
    return candidate


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"invalid export manifest: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError("invalid export manifest")
    return value


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
