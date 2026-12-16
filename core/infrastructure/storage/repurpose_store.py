"""Store project knowledge, product versions, listings and export metadata."""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

from core.application.topic.validation import resolve_topic_path, validate_topic_id
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.repurpose import (
    CollectionPreset,
    CompositionDocument,
    DigitalProductEngineState,
    KnowledgeCatalogRevision,
    ProductHealth,
    ProductRecord,
    ProductRevision,
    RepurposeValidationReport,
)
from core.infrastructure.storage.artifact_paths import validate_storage_id
from core.infrastructure.storage.atomic import atomic_publish_files, atomic_write_json
from core.infrastructure.storage.paths import (
    EXPORTS_DIR,
    OUTPUT_DIR,
    ensure_within_root,
    filesystem_path,
)
from exceptions.validation import ValidationError


REPURPOSE_STORAGE_SCHEMA_VERSION = 1
REPURPOSE_DIRECTORY = "repurpose"


class RepurposeStore:
    """Persist project-scoped immutable Repurpose revisions and atomic pointers."""

    def __init__(
        self,
        *,
        output_dir: Path | None = None,
        exports_dir: Path | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.exports_dir = Path(exports_dir) if exports_dir is not None else EXPORTS_DIR
        self._lock = threading.RLock()

    def save_catalog(self, catalog: KnowledgeCatalogRevision) -> Path:
        root = self.knowledge_root(catalog.topic_id)
        revision_path = filesystem_path(
            ensure_within_root(
                root / "revisions" / f"{catalog.revision_id}.json",
                root,
            )
        )
        pointer_path = filesystem_path(ensure_within_root(root / "current.json", root))
        with self._lock:
            if revision_path.exists():
                raise FileExistsError(
                    f"knowledge revision already exists: {catalog.revision_id}"
                )
            atomic_write_json(revision_path, catalog.to_dict())
            atomic_write_json(
                pointer_path,
                {
                    "schema_version": REPURPOSE_STORAGE_SCHEMA_VERSION,
                    "revision_id": catalog.revision_id,
                    "content_sha256": catalog.content_sha256,
                    "updated_at": catalog.created_at,
                },
            )
        return revision_path

    def load_current_catalog(self, topic_id: str) -> KnowledgeCatalogRevision:
        root = self.knowledge_root(topic_id)
        pointer = _read_object(root / "current.json", "knowledge pointer")
        return self.load_catalog(topic_id, _safe_id(pointer.get("revision_id"), "revision_id"))

    def load_catalog(
        self,
        topic_id: str,
        revision_id: str,
    ) -> KnowledgeCatalogRevision:
        root = self.knowledge_root(topic_id)
        path = filesystem_path(
            ensure_within_root(
                root / "revisions" / f"{_safe_id(revision_id, 'revision_id')}.json",
                root,
            )
        )
        catalog = KnowledgeCatalogRevision.from_dict(
            _read_object(path, "knowledge catalog")
        )
        if catalog.topic_id != topic_id or catalog.revision_id != revision_id:
            raise ValidationError("knowledge catalog identity does not match storage path")
        return catalog

    def list_catalogs(self, topic_id: str) -> list[KnowledgeCatalogRevision]:
        root = self.knowledge_root(topic_id) / "revisions"
        if not root.exists():
            return []
        catalogs = [
            KnowledgeCatalogRevision.from_dict(_read_object(path, "knowledge catalog"))
            for path in root.glob("*.json")
            if path.is_file()
        ]
        return sorted(catalogs, key=lambda item: (item.created_at, item.revision_id))

    def save_new_product(
        self,
        record: ProductRecord,
        revision: ProductRevision,
    ) -> None:
        if record.current_revision_id != revision.revision_id:
            raise ValidationError("product record current revision mismatch")
        if record.product_id != revision.product_id or record.topic_id != revision.topic_id:
            raise ValidationError("product record identity mismatch")
        root = self.product_root(record.topic_id, record.product_id)
        record_path = root / "record.json"
        revision_path = self.product_revision_path(
            record.topic_id,
            record.product_id,
            revision.revision_id,
        )
        with self._lock:
            if record_path.exists() or root.exists():
                raise ArtifactConflictError(
                    f"repurpose product already exists: {record.product_id}"
                )
            atomic_publish_files(
                {
                    revision_path: _json_writer(revision.to_dict()),
                    record_path: _json_writer(record.to_dict()),
                }
            )

    def save_product_revision(
        self,
        record: ProductRecord,
        revision: ProductRevision,
        *,
        expected_current_revision_id: str,
    ) -> None:
        root = self.product_root(record.topic_id, record.product_id)
        record_path = root / "record.json"
        revision_path = self.product_revision_path(
            record.topic_id,
            record.product_id,
            revision.revision_id,
        )
        with self._lock:
            current = self.load_product_record(record.topic_id, record.product_id)
            if current.current_revision_id != expected_current_revision_id:
                raise ArtifactConflictError("repurpose product changed since it was loaded")
            if revision.parent_revision_id != expected_current_revision_id:
                raise ArtifactConflictError("product revision parent is not current")
            if revision_path.exists():
                raise FileExistsError(
                    f"product revision already exists: {revision.revision_id}"
                )
            atomic_publish_files(
                {
                    revision_path: _json_writer(revision.to_dict()),
                    record_path: _json_writer(record.to_dict()),
                }
            )

    def save_product_record(
        self,
        record: ProductRecord,
        *,
        expected_current_revision_id: str | None = None,
    ) -> Path:
        path = self.product_root(record.topic_id, record.product_id) / "record.json"
        with self._lock:
            current = self.load_product_record(record.topic_id, record.product_id)
            if (
                expected_current_revision_id is not None
                and current.current_revision_id != expected_current_revision_id
            ):
                raise ArtifactConflictError("repurpose product changed since it was loaded")
            return atomic_write_json(path, record.to_dict())

    def load_product_record(self, topic_id: str, product_id: str) -> ProductRecord:
        root = self.product_root(topic_id, product_id)
        record = ProductRecord.from_dict(_read_object(root / "record.json", "product record"))
        if record.topic_id != topic_id or record.product_id != product_id:
            raise ValidationError("product record identity does not match storage path")
        return record

    def load_product_revision(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str,
    ) -> ProductRevision:
        path = self.product_revision_path(topic_id, product_id, revision_id)
        revision = ProductRevision.from_dict(_read_object(path, "product revision"))
        if (
            revision.topic_id != topic_id
            or revision.product_id != product_id
            or revision.revision_id != revision_id
        ):
            raise ValidationError("product revision identity does not match storage path")
        return revision

    def list_product_records(self, topic_id: str) -> list[ProductRecord]:
        root = self.repurpose_root(topic_id) / "products"
        if not root.exists():
            return []
        records: list[ProductRecord] = []
        for child in sorted(root.iterdir()):
            if child.name.startswith(".") or not child.is_dir():
                continue
            _safe_id(child.name, "product_id")
            records.append(self.load_product_record(topic_id, child.name))
        return sorted(records, key=lambda item: (item.updated_at, item.product_id), reverse=True)

    def save_validation(self, report: RepurposeValidationReport) -> Path:
        root = self.product_root(report.topic_id, report.product_id)
        path = filesystem_path(
            ensure_within_root(
                root / "validation" / f"{report.revision_id}.json",
                root,
            )
        )
        return atomic_write_json(path, report.to_dict())

    def load_validation(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str,
    ) -> dict[str, Any] | None:
        root = self.product_root(topic_id, product_id)
        path = filesystem_path(
            ensure_within_root(
                root / "validation" / f"{_safe_id(revision_id, 'revision_id')}.json",
                root,
            )
        )
        if not path.is_file():
            return None
        value = _read_object(path, "product validation")
        if (
            value.get("topic_id") != topic_id
            or value.get("product_id") != product_id
            or value.get("revision_id") != revision_id
        ):
            raise ValidationError("product validation identity mismatch")
        return value

    def save_collection(self, collection: CollectionPreset) -> Path:
        root = self.repurpose_root(collection.topic_id) / "collections"
        path = ensure_within_root(root / f"{collection.collection_id}.json", root)
        return atomic_write_json(path, collection.to_dict())

    def list_collections(self, topic_id: str) -> list[CollectionPreset]:
        root = self.repurpose_root(topic_id) / "collections"
        if not root.exists():
            return []
        return sorted(
            [
                CollectionPreset.from_dict(_read_object(path, "collection preset"))
                for path in root.glob("*.json")
                if path.is_file()
            ],
            key=lambda item: (item.updated_at, item.collection_id),
            reverse=True,
        )

    def save_engine_state(self, state: DigitalProductEngineState) -> Path:
        """Atomically persist additive Step 24 state inside the existing project root."""
        root = self.repurpose_root(state.topic_id) / "engine"
        path = filesystem_path(ensure_within_root(root / "state.v2.json", root))
        with self._lock:
            return atomic_write_json(path, state.to_dict(), indent=None)

    def load_engine_state(self, topic_id: str) -> DigitalProductEngineState | None:
        root = self.repurpose_root(topic_id) / "engine"
        path = filesystem_path(ensure_within_root(root / "state.v2.json", root))
        if not path.is_file():
            return None
        state = DigitalProductEngineState.from_dict(
            _read_object(path, "digital product engine state")
        )
        if state.topic_id != topic_id:
            raise ValidationError("digital product engine identity mismatch")
        return state

    def save_product_composition(
        self,
        topic_id: str,
        composition: CompositionDocument,
    ) -> Path:
        root = self.product_root(topic_id, composition.product_id) / "compositions"
        path = filesystem_path(
            ensure_within_root(root / f"{composition.composition_id}.json", root)
        )
        return atomic_write_json(path, composition.to_dict())

    def load_product_composition(
        self,
        topic_id: str,
        product_id: str,
        composition_id: str,
    ) -> CompositionDocument:
        root = self.product_root(topic_id, product_id) / "compositions"
        path = filesystem_path(
            ensure_within_root(
                root / f"{_safe_id(composition_id, 'composition_id')}.json",
                root,
            )
        )
        composition = CompositionDocument.from_dict(
            _read_object(path, "product composition")
        )
        if composition.product_id != product_id:
            raise ValidationError("product composition identity mismatch")
        return composition

    def save_product_health(self, topic_id: str, health: ProductHealth) -> Path:
        root = self.product_root(topic_id, health.product_id) / "health"
        path = filesystem_path(
            ensure_within_root(root / f"{health.revision_id}.json", root)
        )
        return atomic_write_json(path, health.to_dict())

    def load_product_health(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str,
    ) -> ProductHealth | None:
        root = self.product_root(topic_id, product_id) / "health"
        path = filesystem_path(
            ensure_within_root(
                root / f"{_safe_id(revision_id, 'revision_id')}.json",
                root,
            )
        )
        if not path.is_file():
            return None
        health = ProductHealth.from_dict(_read_object(path, "product health"))
        if health.product_id != product_id or health.revision_id != revision_id:
            raise ValidationError("product health identity mismatch")
        return health

    def preview_path(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str,
        profile: str,
        page: int = 1,
        variant_id: str = "default",
    ) -> Path:
        if isinstance(page, bool) or not isinstance(page, int) or page < 1 or page > 999:
            raise ValidationError("preview page must be between 1 and 999")
        root = self.product_root(topic_id, product_id) / "cache" / "previews"
        return filesystem_path(
            ensure_within_root(
                root
                / _safe_id(revision_id, "revision_id")
                / _safe_id(variant_id, "variant_id")
                / _safe_id(profile, "profile")
                / f"page_{page:03d}.png",
                root,
            )
        )

    def render_root(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str,
    ) -> Path:
        root = self.product_root(topic_id, product_id) / "renders"
        return filesystem_path(
            ensure_within_root(root / _safe_id(revision_id, "revision_id"), root)
        )

    def export_project_root(self, topic_id: str) -> Path:
        topic_id = validate_topic_id(topic_id)
        project_root = resolve_topic_path(self.exports_dir, topic_id)
        return ensure_within_root(project_root / REPURPOSE_DIRECTORY, self.exports_dir)

    def export_root(self, topic_id: str, product_id: str, export_id: str) -> Path:
        root = self.export_project_root(topic_id)
        return filesystem_path(
            ensure_within_root(
                root
                / _safe_id(product_id, "product_id")
                / _safe_id(export_id, "export_id"),
                root,
            )
        )

    def list_exports(self, topic_id: str, product_id: str) -> list[dict[str, Any]]:
        root = self.export_project_root(topic_id) / _safe_id(product_id, "product_id")
        if not root.exists():
            return []
        exports: list[dict[str, Any]] = []
        for child in sorted(root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            manifest_path = child / "internal" / "export_manifest.json"
            if manifest_path.is_file():
                exports.append(_read_object(manifest_path, "repurpose export manifest"))
        return sorted(
            exports,
            key=lambda item: (str(item.get("created_at") or ""), str(item.get("export_id") or "")),
            reverse=True,
        )

    def register_export(
        self,
        topic_id: str,
        product_id: str,
        export_id: str,
        *,
        updated_at: str,
    ) -> ProductRecord:
        with self._lock:
            current = self.load_product_record(topic_id, product_id)
            if export_id in current.export_ids:
                raise ArtifactConflictError(f"export already registered: {export_id}")
            updated = replace(
                current,
                export_ids=(*current.export_ids, export_id),
                updated_at=updated_at,
            )
            self.save_product_record(
                updated,
                expected_current_revision_id=current.current_revision_id,
            )
            return updated

    def repurpose_root(self, topic_id: str) -> Path:
        topic_id = validate_topic_id(topic_id)
        project_root = resolve_topic_path(self.output_dir, topic_id)
        return ensure_within_root(
            project_root / REPURPOSE_DIRECTORY / f"v{REPURPOSE_STORAGE_SCHEMA_VERSION}",
            self.output_dir,
        )

    def knowledge_root(self, topic_id: str) -> Path:
        return self.repurpose_root(topic_id) / "knowledge"

    def product_root(self, topic_id: str, product_id: str) -> Path:
        root = self.repurpose_root(topic_id) / "products"
        return ensure_within_root(root / _safe_id(product_id, "product_id"), root)

    def product_revision_path(
        self,
        topic_id: str,
        product_id: str,
        revision_id: str,
    ) -> Path:
        root = self.product_root(topic_id, product_id)
        return filesystem_path(
            ensure_within_root(
                root / "revisions" / f"{_safe_id(revision_id, 'revision_id')}.json",
                root,
            )
        )


def _safe_id(value: Any, name: str) -> str:
    if not isinstance(value, str) or len(value) > 128:
        raise ValidationError(f"{name} must be a string")
    try:
        return validate_storage_id(value, name)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def _read_object(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"{label} not found: {path.name}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"invalid {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError(f"invalid {label}: root must be an object")
    return value


def _json_writer(value: object):
    payload = json.dumps(value, indent=2, ensure_ascii=False)

    def write(path: Path) -> None:
        path.write_text(payload, encoding="utf-8")

    return write
