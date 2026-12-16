"""Check project isolation, asset safety and resource limits for products."""

from __future__ import annotations

import json
import shutil
import struct
import time
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from core.application.operator import BackupService, OperatorSettingsService
from core.application.topic.topic_initializer import init_topic
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.command_service import RepurposeCommandService
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.application.repurpose.validation_service import (
    RepurposeValidationService,
    effective_print_dpi,
)
from core.application.operator.storage_policy_service import StoragePolicyService
from core.domain.repurpose import (
    KnowledgeCatalogRevision,
    KnowledgeItem,
    KnowledgeType,
    OriginType,
    ProductRevision,
    VerificationStatus,
    canonical_sha256,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore
from core.infrastructure.storage.topic_registry import load_registry, save_registry
from core.domain.artifacts.errors import ArtifactConflictError
from ui.backend.repurpose_handler import RepurposeHandler
from ui.backend.workspace_api import WorkspaceApi
from exceptions.validation import ValidationError


STAMP = "2026-08-22T12:00:00Z"


class Context:
    def __init__(self) -> None:
        self.calls = 0

    def current_context(self, topic_id: str):
        self.calls += 1
        return {"upstream_bindings": {"final_script_revision": "revision_1"}}


class Ids:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self, prefix: str) -> str:
        self.count += 1
        return f"{prefix}_{self.count:05d}"


class License:
    is_documented = True
    commercial_use_allowed = True


class VisualFixture:
    def __init__(self, path: Path, *, approved: bool = True, commercial: bool = True) -> None:
        self.path = path
        self.approved = approved
        self.commercial = commercial

    def load_asset(self, topic_id: str, visual_id: str):
        if topic_id != "scale" or visual_id != "visual_1":
            from exceptions.validation import ValidationError

            raise ValidationError("visual asset not found")
        license_value = License()
        license_value.commercial_use_allowed = self.commercial
        return SimpleNamespace(
            asset_revision_id=visual_id,
            license=license_value,
            width=3000,
            height=2000,
        )

    def asset_path(self, topic_id: str, revision):
        assert topic_id == "scale" and revision.asset_revision_id == "visual_1"
        return self.path

    def list_workspace(self, topic_id: str):
        return {
            "scenes": {
                "scene_1": {
                    "slots": {
                        "primary": {
                            "approved_revision_id": "visual_1" if self.approved else None
                        }
                    }
                }
            }
        }


def _catalog(count: int = 500) -> KnowledgeCatalogRevision:
    items = []
    for index in range(count):
        body = f"Deterministic scale fact {index}."
        items.append(
            KnowledgeItem(
                knowledge_id=f"kn_{index:04d}",
                type=KnowledgeType.FACT,
                title=f"Fact {index}",
                body=body,
                short_body=body,
                language="en",
                origin=OriginType.DETERMINISTIC,
                source_refs=(f"source_{index:04d}",),
                claim_refs=(f"claim_{index:04d}",),
                scene_refs=(f"scene_{index % 100:03d}",),
                script_revision="revision_1",
                visual_refs=(f"visual_{index % 100:03d}",),
                verification_status=VerificationStatus.VERIFIED,
                evidence_strength="exact",
                approval_status="approved",
                created_at=STAMP,
                updated_at=STAMP,
                origin_hash=canonical_sha256({"index": index}),
            )
        )
    return KnowledgeCatalogRevision(
        revision_id="knowledge_scale_1",
        topic_id="scale",
        created_at=STAMP,
        extractor_version="fixture/1",
        upstream_bindings={"final_script_revision": "revision_1"},
        items=tuple(items),
        content_sha256=canonical_sha256([item.to_dict() for item in items]),
    )


def _services(tmp_path: Path):
    store = RepurposeStore(
        output_dir=tmp_path / "output", exports_dir=tmp_path / "exports"
    )
    store.save_catalog(_catalog())
    products = ProductService(
        store=store,
        extractor=Context(),  # type: ignore[arg-type]
        id_factory=Ids(),
    )
    return store, products


def test_effective_dpi_calculation() -> None:
    assert effective_print_dpi(1050, 3.5) == 300
    assert effective_print_dpi(525, 3.5) == 150
    with pytest.raises(Exception):
        effective_print_dpi(0, 3.5)


def test_rights_approval_and_actual_image_header_gate(tmp_path: Path) -> None:
    store, products = _services(tmp_path)
    image_path = tmp_path / "visual.png"
    Image.new("RGB", (3000, 2000), "#335577").save(image_path)
    product = products.create_product("scale", recipe_id="fact_card_set")
    slots = []
    for index, slot in enumerate(product["revision"]["content_slots"]):
        slots.append(
            {
                "slot_id": slot["slot_id"],
                "title": slot["title"],
                "body": slot["body"],
                "enabled": slot["enabled"],
                "order": slot["order"],
                "visual_revision_id": "visual_1" if index == 0 else None,
            }
        )
    edited = products.update_product(
        "scale",
        product["record"]["product_id"],
        expected_revision_id=product["revision_id"],
        content_slots=slots,
        rights_confirmations={"visual_1": False},
    )
    visual = VisualFixture(image_path)
    validator = RepurposeValidationService(
        store=store,
        products=products,
        visual_store=visual,  # type: ignore[arg-type]
        id_factory=Ids(),
    )
    blocked = validator.validate(
        "scale", edited["record"]["product_id"], render_outputs=False
    )
    assert "visual_rights_unconfirmed" in {item.code for item in blocked.issues}

    confirmed = products.update_product(
        "scale",
        edited["record"]["product_id"],
        expected_revision_id=edited["revision_id"],
        content_slots=slots,
        rights_confirmations={"visual_1": True},
    )
    passed = validator.validate(
        "scale", confirmed["record"]["product_id"], render_outputs=False
    )
    assert passed.valid
    visual_check = next(item for item in passed.checks if item["id"] == "visual_rights_and_quality")
    assert visual_check["visuals"][0]["effective_dpi"] > 300

    image_path.write_bytes(_oversized_png_header(10_000, 9_000))
    unsafe = validator.validate(
        "scale", confirmed["record"]["product_id"], render_outputs=False
    )
    assert not unsafe.valid
    assert "visual_unavailable" in {item.code for item in unsafe.issues}


def test_scale_inventory_pagination_and_25_products(tmp_path: Path) -> None:
    store, products = _services(tmp_path)
    started = time.perf_counter()
    created = [
        products.create_product("scale", recipe_id="fact_card_set")
        for _ in range(25)
    ]
    elapsed = time.perf_counter() - started
    products.extractor.calls = 0  # type: ignore[attr-defined]
    assert len(products.list_products("scale")) == 25
    assert products.extractor.calls == 1  # type: ignore[attr-defined]
    assert len(created[0]["revision"]["content_slots"]) == 12
    assert elapsed < 8.0

    from core.application.repurpose.knowledge_service import KnowledgeService

    knowledge = KnowledgeService(
        extractor=Context(),  # type: ignore[arg-type]
        store=store,
    )
    page = knowledge.list_items("scale", offset=100, limit=75)
    assert page["total"] == 500
    assert len(page["items"]) == 75


def test_knowledge_query_duplicate_signal_and_manual_type_requirements(
    tmp_path: Path,
) -> None:
    from core.application.repurpose.knowledge_service import KnowledgeService

    store, _ = _services(tmp_path)
    knowledge = KnowledgeService(
        extractor=Context(),  # type: ignore[arg-type]
        store=store,
        id_factory=Ids(),
    )
    current = store.load_current_catalog("scale")
    with pytest.raises(ValidationError, match="explicit answer"):
        knowledge.add_manual_item(
            "scale",
            expected_catalog_revision_id=current.revision_id,
            item_type="question",
            title="Question without an answer",
            body="What happened during the deterministic campaign event?",
            short_body="What happened?",
            language="en",
        )
    with pytest.raises(ValidationError, match="date label"):
        knowledge.add_manual_item(
            "scale",
            expected_catalog_revision_id=current.revision_id,
            item_type="event",
            title="Event without a date",
            body="A deterministic campaign event happened during the campaign.",
            short_body="Campaign event",
            language="en",
        )

    first = knowledge.add_manual_item(
        "scale",
        expected_catalog_revision_id=current.revision_id,
        item_type="fact",
        title="Supply route fact",
        body="The northern supply route supported the documented campaign advance.",
        short_body="The northern supply route supported the advance.",
        language="en",
    )
    second = knowledge.add_manual_item(
        "scale",
        expected_catalog_revision_id=first.revision_id,
        item_type="fact",
        title="Similar supply route fact",
        body="The northern supply route supported the documented campaign advance.",
        short_body="The northern supply route supported the advance.",
        language="en",
    )
    page = knowledge.list_items(
        "scale", query="northern supply", review_state="needs_review"
    )
    assert page["total"] == 2
    duplicate = next(
        item for item in page["items"] if item.get("near_duplicate_of")
    )
    assert duplicate["near_duplicate_score"] == 1.0
    assert second.revision_id == store.load_current_catalog("scale").revision_id


def test_large_card_and_twenty_page_guide_layouts_are_bounded(tmp_path: Path) -> None:
    store, products = _services(tmp_path)
    knowledge_ids = [f"kn_{index:04d}" for index in range(36)]
    cards = products.create_product(
        "scale",
        recipe_id="fact_card_set",
        selected_knowledge_ids=knowledge_ids,
    )
    guide = products.create_product(
        "scale",
        recipe_id="illustrated_mini_guide",
        selected_knowledge_ids=knowledge_ids[:19],
    )
    renderer = RepurposeRenderingService(store=store, products=products)
    card_revision = ProductRevision.from_dict(cards["revision"])
    guide_revision = ProductRevision.from_dict(guide["revision"])
    assert len(card_revision.content_slots) == 36
    assert renderer._page_count(card_revision) == 9
    assert len(guide_revision.content_slots) == 19
    assert renderer._page_count(guide_revision) == 20

    previews = [
        renderer.render_preview(
            "scale",
            cards["record"]["product_id"],
            profile=("A4_PDF" if index % 2 == 0 else "US_LETTER_PDF"),
        )
        for index in range(3)
    ]
    assert all(item["width"] == 960 for item in previews)


def test_default_ids_keep_deep_windows_render_paths_openable(tmp_path: Path) -> None:
    output_dir = (
        tmp_path
        / "managed_runtime"
        / "profiles"
        / "default_operator"
        / "output"
    )
    store = RepurposeStore(output_dir=output_dir)
    store.save_catalog(_catalog(12))
    products = ProductService(
        store=store,
        extractor=Context(),  # type: ignore[arg-type]
    )
    created = products.create_product("scale", recipe_id="fact_card_set")
    assert len(created["record"]["product_id"]) <= 24
    assert len(created["revision_id"]) <= 33

    rendered = RepurposeRenderingService(store=store, products=products).render_full(
        "scale", created["record"]["product_id"]
    )
    root = store.render_root(
        "scale", created["record"]["product_id"], created["revision_id"]
    ) / rendered["render_id"]
    assert all((root / item["path"]).is_file() for item in rendered["files"])


def test_repurpose_cache_classification_is_rebuildable() -> None:
    classify = StoragePolicyService._classify
    assert classify(
        "output",
        "scale/repurpose/v1/products/product_1/cache/previews/page.png",
        set(),
        set(),
    ) == ("cache", False, None)
    assert classify(
        "output",
        "scale/repurpose/v1/products/product_1/renders/revision_1/page.png",
        set(),
        set(),
    ) == ("render_intermediate", False, None)
    category, protected, reason = classify(
        "output",
        "scale/repurpose/v1/products/product_1/revisions/revision_1.json",
        set(),
        set(),
    )
    assert (category, protected, reason) == (
        "project_output",
        True,
        "project_history_or_current_output",
    )


def test_manifests_do_not_leak_absolute_paths_or_secrets(tmp_path: Path) -> None:
    store, products = _services(tmp_path)
    product = products.create_product("scale", recipe_id="fact_card_set")
    revision = store.load_product_revision(
        "scale", product["record"]["product_id"], product["revision_id"]
    )
    payload = json.dumps(revision.to_dict())
    assert str(tmp_path) not in payload
    assert "api_key" not in payload.casefold()
    assert "token" not in payload.casefold()


def test_backup_includes_repurpose_source_and_optional_exports(tmp_path: Path) -> None:
    settings = OperatorSettingsService(
        base_dir=tmp_path,
        settings_path=tmp_path / "data" / ".toyougen" / "settings.json",
        secrets_path=tmp_path / "data" / ".toyougen" / "secrets.json",
    )
    topics_file = tmp_path / "topics.yaml"
    init_topic(
        "repurpose_backup",
        title="Repurpose Backup",
        data_dir=tmp_path / "data",
        topics_file=topics_file,
    )
    product_revision = (
        tmp_path
        / "output"
        / "repurpose_backup"
        / "repurpose"
        / "v1"
        / "products"
        / "product_1"
        / "revisions"
        / "revision_1.json"
    )
    product_revision.parent.mkdir(parents=True)
    product_revision.write_text('{"fixture": true}', encoding="utf-8")
    export_manifest = (
        tmp_path
        / "exports"
        / "repurpose_backup"
        / "repurpose"
        / "product_1"
        / "export_1"
        / "internal"
        / "export_manifest.json"
    )
    export_manifest.parent.mkdir(parents=True)
    export_manifest.write_text('{"fixture": true}', encoding="utf-8")

    backups = BackupService(settings, topics_file=topics_file)
    created = backups.create_project_backup(
        "repurpose_backup", include_exports=True
    )
    from zipfile import ZipFile

    with ZipFile(created["path"]) as archive:
        names = set(archive.namelist())
    assert (
        "projects/repurpose_backup/output/repurpose/v1/products/product_1/"
        "revisions/revision_1.json"
    ) in names
    assert (
        "projects/repurpose_backup/exports/repurpose/product_1/export_1/"
        "internal/export_manifest.json"
    ) in names

    rehearsal = backups.rehearse_restore(created["backup_id"])
    assert rehearsal["status"] == "PASSED"
    assert rehearsal["runtime_modified"] is False

    for root_name in ("data", "output", "exports"):
        shutil.rmtree(tmp_path / root_name / "repurpose_backup")
    registry = load_registry(topics_file)
    del registry["repurpose_backup"]
    save_registry(registry, topics_file)

    restored = backups.restore_project(created["backup_id"])
    assert restored["duplicate"] is False
    assert product_revision.read_text(encoding="utf-8") == '{"fixture": true}'
    assert export_manifest.read_text(encoding="utf-8") == '{"fixture": true}'


def test_workspace_api_success_malformed_cross_project_and_conflict(tmp_path: Path) -> None:
    store, products = _services(tmp_path)
    command = object.__new__(RepurposeCommandService)
    command.store = store
    command.products = products
    api = object.__new__(WorkspaceApi)
    api.repurpose_handler = RepurposeHandler(command)

    created, status = api._execute(
        "repurpose_product_create",
        {"topic_id": "scale"},
        {},
        lambda: {"recipe_id": "fact_card_set"},
        lambda: None,  # type: ignore[arg-type]
    )
    assert status == 201
    product_id = created["record"]["product_id"]
    revision_id = created["revision_id"]

    with pytest.raises(ValidationError, match="unknown products.create fields"):
        api._execute(
            "repurpose_product_create",
            {"topic_id": "scale"},
            {},
            lambda: {"recipe_id": "fact_card_set", "unexpected": True},
            lambda: None,  # type: ignore[arg-type]
        )
    with pytest.raises(FileNotFoundError):
        api._execute(
            "repurpose_product",
            {"topic_id": "another_project", "product_id": product_id},
            {},
            lambda: {},
            lambda: None,  # type: ignore[arg-type]
        )
    with pytest.raises(ArtifactConflictError):
        api._execute(
            "repurpose_product_update",
            {"topic_id": "scale", "product_id": product_id},
            {},
            lambda: {
                "expected_revision_id": "product_revision_stale",
                "title": "Conflicting edit",
            },
            lambda: None,  # type: ignore[arg-type]
        )
    current, status = api._execute(
        "repurpose_product",
        {"topic_id": "scale", "product_id": product_id},
        {"revision_id": [revision_id]},
        lambda: {},
        lambda: None,  # type: ignore[arg-type]
    )
    assert status == 200 and current["revision_id"] == revision_id


def _oversized_png_header(width: int, height: int) -> bytes:
    def chunk(kind: bytes, value: bytes) -> bytes:
        return (
            struct.pack(">I", len(value))
            + kind
            + value
            + struct.pack(">I", zlib.crc32(kind + value) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")
