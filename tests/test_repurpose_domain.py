from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import re
from zipfile import ZipFile

import pytest
from PIL import Image

from core.application.repurpose import (
    ProductService,
    RepurposeExportService,
    RepurposeRenderingService,
    RepurposeValidationService,
)
from core.application.repurpose.command_service import (
    RepurposeCommand,
    RepurposeCommandService,
)
from core.application.jobs import GenerationJobApplication
from core.domain.repurpose import (
    DesignConfiguration,
    KnowledgeCatalogRevision,
    KnowledgeItem,
    KnowledgeType,
    OriginType,
    ProductRevision,
    VerificationStatus,
    canonical_sha256,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError
from ui.backend.repurpose_handler import RepurposeHandler
from ui.backend.workspace_api import ROUTES


NOW = datetime(2026, 8, 22, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-08-22T12:00:00Z"


class StableContext:
    def __init__(self, bindings: dict[str, str]) -> None:
        self.bindings = bindings

    def current_context(self, topic_id: str) -> dict[str, object]:
        assert topic_id == "napoleon"
        return {"upstream_bindings": dict(self.bindings)}


class Ids:
    def __init__(self) -> None:
        self.value = 0

    def __call__(self, prefix: str) -> str:
        self.value += 1
        return f"{prefix}_{self.value:04d}"


def _knowledge(
    index: int,
    kind: KnowledgeType = KnowledgeType.FACT,
) -> KnowledgeItem:
    body = f"Napoleon fact {index} is supported by the approved project source."
    origin_hash = canonical_sha256({"index": index, "kind": kind.value})
    return KnowledgeItem(
        knowledge_id=f"kn_{index:03d}_{kind.value}",
        type=kind,
        title=f"Napoleon fact {index}",
        body=body,
        short_body=body,
        language="en",
        origin=OriginType.DETERMINISTIC,
        source_refs=(f"source_{index:03d}",),
        claim_refs=(f"claim_{index:03d}",),
        scene_refs=(),
        script_revision="revision_final_001",
        visual_refs=(),
        verification_status=VerificationStatus.VERIFIED,
        evidence_strength="exact",
        approval_status="approved",
        created_at=STAMP,
        updated_at=STAMP,
        origin_hash=origin_hash,
        answer=(body if kind == KnowledgeType.QUESTION else None),
        date_label=(f"180{index}" if kind == KnowledgeType.EVENT else None),
    )


def _catalog(
    revision_id: str = "knowledge_0001",
    *,
    changed: bool = False,
) -> KnowledgeCatalogRevision:
    items = [*(_knowledge(index) for index in range(1, 13))]
    items.extend(_knowledge(index, KnowledgeType.EVENT) for index in range(1, 9))
    items.extend(_knowledge(index, KnowledgeType.QUESTION) for index in range(1, 9))
    if changed:
        items[0] = replace(
            items[0],
            short_body="A reviewed correction for the first fact.",
            updated_at="2026-08-22T13:00:00Z",
        )
    return KnowledgeCatalogRevision(
        revision_id=revision_id,
        topic_id="napoleon",
        parent_revision_id=("knowledge_0001" if revision_id != "knowledge_0001" else None),
        created_at=STAMP,
        extractor_version="test/1",
        upstream_bindings={"final_script_revision": "revision_final_001"},
        items=tuple(items),
        content_sha256=canonical_sha256([item.to_dict() for item in items]),
    )


@pytest.fixture
def repurpose(tmp_path: Path):
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(_catalog())
    ids = Ids()
    context = StableContext({"final_script_revision": "revision_final_001"})
    products = ProductService(
        store=store,
        extractor=context,  # type: ignore[arg-type]
        clock=lambda: NOW,
        id_factory=ids,
    )
    renderer = RepurposeRenderingService(
        store=store,
        products=products,
        clock=lambda: NOW,
    )
    validator = RepurposeValidationService(
        store=store,
        products=products,
        renderer=renderer,
        clock=lambda: NOW,
        id_factory=ids,
    )
    exporter = RepurposeExportService(
        store=store,
        products=products,
        renderer=renderer,
        clock=lambda: NOW,
        id_factory=ids,
    )
    return store, products, renderer, validator, exporter


def test_models_reject_unknown_fields_and_invalid_design() -> None:
    value = _knowledge(1).to_dict()
    value["unexpected"] = True
    with pytest.raises(ValidationError, match="unknown knowledge item fields"):
        KnowledgeItem.from_dict(value)
    with pytest.raises(ValidationError, match="card_columns"):
        DesignConfiguration(card_columns="2")  # type: ignore[arg-type]


def test_store_rejects_path_traversal(tmp_path: Path) -> None:
    store = RepurposeStore(output_dir=tmp_path / "output")
    with pytest.raises(ValidationError):
        store.product_root("napoleon", "../../escape")
    with pytest.raises(ValidationError):
        store.preview_path("napoleon", "product_1", "revision_1", "../bad")
    with pytest.raises(ValidationError):
        store.product_root("napoleon", "p" * 200)


def test_product_revisions_are_immutable_and_restart_safe(repurpose) -> None:
    store, products, _, _, _ = repurpose
    created = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = created["record"]["product_id"]
    first_revision = created["revision_id"]
    updates = [
        {
            "slot_id": slot["slot_id"],
            "title": slot["title"],
            "body": slot["body"],
            "enabled": slot["enabled"],
            "order": len(created["revision"]["content_slots"]) - slot["order"],
            "visual_revision_id": None,
        }
        for slot in created["revision"]["content_slots"]
    ]
    updated = products.update_product(
        "napoleon",
        product_id,
        expected_revision_id=first_revision,
        content_slots=updates,
    )
    assert updated["revision_id"] != first_revision
    assert store.load_product_revision("napoleon", product_id, first_revision).revision_id == first_revision
    restarted = ProductService(
        store=RepurposeStore(output_dir=store.output_dir, exports_dir=store.exports_dir),
        extractor=products.extractor,
        clock=lambda: NOW,
        id_factory=Ids(),
    )
    assert restarted.get_product("napoleon", product_id)["revision_id"] == updated["revision_id"]


def test_stale_rebuild_matches_reordered_slots_by_knowledge_identity(repurpose) -> None:
    store, products, _, validator, _ = repurpose
    created = products.create_product("napoleon", recipe_id="fact_card_set")
    reversed_slots = [
        {
            "slot_id": slot["slot_id"],
            "title": slot["title"],
            "body": slot["body"],
            "enabled": slot["enabled"],
            "order": len(created["revision"]["content_slots"]) - slot["order"],
            "visual_revision_id": None,
        }
        for slot in created["revision"]["content_slots"]
    ]
    reordered = products.update_product(
        "napoleon",
        created["record"]["product_id"],
        expected_revision_id=created["revision_id"],
        content_slots=reversed_slots,
    )
    store.save_catalog(_catalog("knowledge_0002"))
    assert products.get_product(
        "napoleon", reordered["record"]["product_id"]
    )["stale"]

    rebuilt = products.duplicate_product(
        "napoleon", reordered["record"]["product_id"]
    )
    for slot in rebuilt["revision"]["content_slots"]:
        assert slot["body"] == slot["original_body"]
        assert slot["knowledge_id"] == slot["provenance"]["knowledge_id"]
    report = validator.validate(
        "napoleon", rebuilt["record"]["product_id"]
    )
    assert report.valid, [item.to_dict() for item in report.issues]


def test_render_validate_approve_export_and_stale_history(repurpose) -> None:
    store, products, renderer, validator, exporter = repurpose
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    revision_id = product["revision_id"]
    preview = renderer.render_preview("napoleon", product_id)
    assert preview["width"] == 960
    with Image.open(preview["cache_path"]) as image:
        assert image.width == 960

    report = validator.validate("napoleon", product_id)
    assert report.valid, [item.to_dict() for item in report.issues]
    approved = products.approve_product(
        "napoleon", product_id, expected_revision_id=revision_id
    )
    assert approved["approved"] is True
    manifest = exporter.export(
        "napoleon", product_id, expected_revision_id=revision_id
    )
    export_root = store.export_root("napoleon", product_id, manifest["export_id"])
    assert (export_root / "customer_files" / "a4_pdf.pdf").read_bytes().startswith(b"%PDF-")
    assert (export_root / "customer_files" / "individual_png" / "card_001.png").read_bytes().startswith(b"\x89PNG")
    with ZipFile(export_root / "customer_download.zip") as archive:
        names = archive.namelist()
        assert names
        assert all(not name.startswith("/") and ".." not in name.split("/") for name in names)
        assert "internal/product_revision.json" not in names

    store.save_catalog(_catalog("knowledge_0002", changed=True))
    stale = products.get_product("napoleon", product_id)
    assert stale["stale"] is True
    assert stale["effective_status"] == "outdated"
    assert (export_root / "internal" / "export_manifest.json").is_file()
    assert _read_manifest(export_root)["revision_id"] == revision_id


def test_render_page_count_dimensions_and_png_dpi(repurpose) -> None:
    store, products, renderer, _, _ = repurpose
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    manifest = renderer.render_full("napoleon", product_id)
    root = (
        store.render_root("napoleon", product_id, product["revision_id"])
        / manifest["render_id"]
    )
    pdf = (root / "customer_files" / "a4_pdf.pdf").read_bytes()
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 3
    assert b"/MediaBox [0 0 595.28 841.89]" in pdf
    cards = sorted((root / "customer_files" / "individual_png").glob("*.png"))
    assert len(cards) == 12
    with Image.open(cards[0]) as image:
        assert image.size == (1050, 1500)
        dpi = image.info.get("dpi")
        assert dpi and round(dpi[0]) == round(dpi[1]) == 300


def test_quiz_has_answer_key_and_bundle_binds_exact_exports(repurpose) -> None:
    _, products, _, validator, exporter = repurpose
    exported_ids: list[str] = []
    for recipe_id in ("fact_card_set", "quiz_answer_key"):
        product = products.create_product("napoleon", recipe_id=recipe_id)
        product_id = product["record"]["product_id"]
        revision_id = product["revision_id"]
        report = validator.validate("napoleon", product_id)
        assert report.valid
        products.approve_product("napoleon", product_id, expected_revision_id=revision_id)
        exporter.export("napoleon", product_id, expected_revision_id=revision_id)
        exported_ids.append(product_id)
    bundle = products.create_bundle(
        "napoleon", title="Napoleon Learning Pack", member_product_ids=exported_ids
    )
    bundle_id = bundle["record"]["product_id"]
    bundle_revision = bundle["revision_id"]
    report = validator.validate("napoleon", bundle_id)
    assert report.valid
    products.approve_product("napoleon", bundle_id, expected_revision_id=bundle_revision)
    manifest = exporter.export(
        "napoleon", bundle_id, expected_revision_id=bundle_revision
    )
    assert len(manifest["member_exports"]) == 2
    assert all(item["revision_id"] for item in manifest["member_exports"])


@pytest.mark.parametrize(
    "recipe_id,expected_family",
    [
        ("fact_card_set", "card"),
        ("timeline_card_set", "card"),
        ("timeline_poster", "poster"),
        ("illustrated_mini_guide", "document"),
        ("quiz_answer_key", "activity"),
    ],
)
def test_tier_one_recipes_render_without_overflow(
    repurpose,
    recipe_id: str,
    expected_family: str,
) -> None:
    _, products, renderer, _, _ = repurpose
    product = products.create_product("napoleon", recipe_id=recipe_id)
    assert product["record"]["family"] == expected_family
    if recipe_id == "fact_card_set":
        assert len(product["revision"]["content_slots"]) == 12
    manifest = renderer.render_full(
        "napoleon",
        product["record"]["product_id"],
        profiles=("A4_PDF", "PREVIEW_PNG"),
    )
    assert manifest["overflow_pages"] == []
    assert all(len(item["sha256"]) == 64 for item in manifest["files"])


def test_command_handler_uses_persistent_jobs_and_routes(repurpose, tmp_path: Path) -> None:
    store, products, renderer, validator, exporter = repurpose
    service = object.__new__(RepurposeCommandService)
    service.store = store
    service.products = products
    service.renderer = renderer
    service.validator = validator
    service.exporter = exporter
    service.jobs = GenerationJobApplication(
        data_dir=tmp_path / "data",
        output_dir=tmp_path / "output",
    )
    handler = RepurposeHandler(service)
    created, status = handler.execute(
        "repurpose_product_create",
        topic_id="napoleon",
        params={"topic_id": "napoleon"},
        query={},
        body_loader=lambda: {"recipe_id": "fact_card_set"},
    )
    assert status == 201
    product_id = created["record"]["product_id"]
    revision_id = created["revision_id"]
    validated = service.execute(
        RepurposeCommand(
            "products.validate",
            "napoleon",
            {"product_id": product_id, "revision_id": revision_id},
        )
    )
    assert validated.payload["result"]["valid"] is True
    job = validated.payload["job"]
    assert job["status"] == "SUCCEEDED"
    assert service.jobs.job_service.get_job(job["job_id"]).operation == "repurpose.product.validate"
    assert any(route.action == "repurpose_preview_content" for route in ROUTES)
    assert len([route for route in ROUTES if "repurpose" in route.action]) >= 20


def _read_manifest(root: Path) -> dict[str, object]:
    import json

    return json.loads((root / "internal" / "export_manifest.json").read_text(encoding="utf-8"))
