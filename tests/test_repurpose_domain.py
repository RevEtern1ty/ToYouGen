"""Check knowledge records and digital product domain rules."""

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
from core.application.repurpose import export_service as export_module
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


def test_product_creation_requires_approved_final_script(repurpose) -> None:
    _, products, _, _, _ = repurpose
    products.extractor = StableContext({})  # type: ignore[assignment]
    with pytest.raises(ValidationError, match="approved final script"):
        products.create_product("napoleon", recipe_id="fact_card_set")


def test_russian_duplicate_title_is_localized(repurpose) -> None:
    _, products, _, _, _ = repurpose
    product = products.create_product(
        "napoleon", recipe_id="fact_card_set", language="ru"
    )

    duplicate = products.duplicate_product(
        "napoleon", product["record"]["product_id"]
    )

    assert duplicate["record"]["title"].endswith(" - \u043a\u043e\u043f\u0438\u044f")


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


def test_unrelated_catalog_revision_keeps_reordered_product_current(repurpose) -> None:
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
    assert not products.get_product(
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


def test_rebuild_replaces_removed_selected_knowledge_with_current_items(
    repurpose,
) -> None:
    store, products, _, validator, _ = repurpose
    created = products.create_product("napoleon", recipe_id="fact_card_set")
    old_ids = {
        slot["knowledge_id"] for slot in created["revision"]["content_slots"]
    }
    current = _catalog("knowledge_0002")
    replacement_items = tuple(
        replace(item, knowledge_id=f"replacement_{index:03d}")
        if item.type == KnowledgeType.FACT
        else item
        for index, item in enumerate(current.items)
    )
    store.save_catalog(
        replace(
            current,
            items=replacement_items,
            content_sha256=canonical_sha256(
                [item.to_dict() for item in replacement_items]
            ),
        )
    )
    assert products.get_product(
        "napoleon", created["record"]["product_id"]
    )["stale"]

    rebuilt = products.duplicate_product(
        "napoleon", created["record"]["product_id"]
    )
    new_ids = {
        slot["knowledge_id"] for slot in rebuilt["revision"]["content_slots"]
    }
    assert new_ids
    assert old_ids.isdisjoint(new_ids)
    assert not rebuilt["stale"]
    assert validator.validate(
        "napoleon", rebuilt["record"]["product_id"]
    ).valid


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
    assert exporter.download_filename(manifest, "customer") == (
        "Fact_Card_Set_Customer_Files.zip"
    )
    assert exporter.download_filename(manifest, "marketplace") == (
        "Fact_Card_Set_Etsy_Package.zip"
    )
    export_root = store.export_root("napoleon", product_id, manifest["export_id"])
    assert (export_root / "customer_files" / "printable-a4.pdf").read_bytes().startswith(b"%PDF-")
    assert (export_root / "customer_files" / "individual-cards" / "card-001.png").read_bytes().startswith(b"\x89PNG")
    with ZipFile(export_root / "customer_download.zip") as archive:
        names = archive.namelist()
        assert names
        assert all(not name.startswith("/") and ".." not in name.split("/") for name in names)
        assert all(name.startswith("customer_files/") for name in names)
    with ZipFile(export_root / "marketplace_package.zip") as archive:
        names = archive.namelist()
        assert "customer_download.zip" in names
        assert "listing/listing.txt" in names
        assert any(name.startswith("previews/") for name in names)
        assert "internal/product_revision.json" not in names

    store.save_catalog(_catalog("knowledge_0002", changed=True))
    stale = products.get_product("napoleon", product_id)
    assert stale["stale"] is True
    assert stale["effective_status"] == "outdated"
    assert (export_root / "internal" / "export_manifest.json").is_file()
    assert _read_manifest(export_root)["revision_id"] == revision_id


def test_failed_render_and_export_leave_approved_source_intact(
    repurpose,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, products, renderer, validator, exporter = repurpose
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    revision_id = product["revision_id"]

    with monkeypatch.context() as scoped:
        def fail_render(*_args, **_kwargs):
            raise OSError("simulated render worker failure")

        scoped.setattr(renderer, "_render_page", fail_render)
        with pytest.raises(OSError, match="simulated render worker failure"):
            renderer.render_full("napoleon", product_id)

    render_root = store.render_root("napoleon", product_id, revision_id)
    assert not render_root.exists() or not list(render_root.iterdir())
    assert store.load_product_revision(
        "napoleon", product_id, revision_id
    ).revision_sha256

    report = validator.validate("napoleon", product_id)
    assert report.valid
    products.approve_product(
        "napoleon", product_id, expected_revision_id=revision_id
    )
    with monkeypatch.context() as scoped:
        def fail_zip(_staging: Path) -> None:
            raise OSError("simulated ZIP staging failure")

        scoped.setattr(export_module, "_write_marketplace_zip", fail_zip)
        with pytest.raises(OSError, match="simulated ZIP staging failure"):
            exporter.export(
                "napoleon",
                product_id,
                expected_revision_id=revision_id,
            )

    assert store.list_exports("napoleon", product_id) == []
    current = products.get_product("napoleon", product_id)
    assert current["approved"] is True
    assert current["record"]["export_ids"] == []


def test_render_page_count_dimensions_and_png_dpi(repurpose) -> None:
    store, products, renderer, _, _ = repurpose
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    manifest = renderer.render_full("napoleon", product_id)
    root = (
        store.render_root("napoleon", product_id, product["revision_id"])
        / manifest["render_id"]
    )
    pdf = (root / "customer_files" / "printable-a4.pdf").read_bytes()
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 3
    assert b"/MediaBox [0 0 595.28 841.89]" in pdf
    assert b"/ToUnicode" in pdf
    cards = sorted((root / "customer_files" / "individual-cards").glob("*.png"))
    assert len(cards) == 12
    with Image.open(cards[0]) as image:
        assert image.size == (1050, 1500)
        dpi = image.info.get("dpi")
        assert dpi and round(dpi[0]) == round(dpi[1]) == 300


def test_render_uses_edited_copy_and_supports_page_navigation(repurpose) -> None:
    store, products, renderer, _, _ = repurpose
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    before = renderer.render_preview("napoleon", product_id, page=1)
    before_bytes = Path(before["cache_path"]).read_bytes()
    slots = product["revision"]["content_slots"]
    edited_body = "VISIBLE REVIEWED EDIT " * 8
    updates = [
        {
            "slot_id": slot["slot_id"],
            "title": slot["title"],
            "body": edited_body if index == 0 else slot["body"],
            "enabled": slot["enabled"],
            "order": slot["order"],
            "visual_revision_id": slot["visual_revision_id"],
            "factual_override_confirmed": index == 0,
        }
        for index, slot in enumerate(slots)
    ]
    edited = products.update_product(
        "napoleon",
        product_id,
        expected_revision_id=product["revision_id"],
        content_slots=updates,
    )
    first = edited["revision"]["content_slots"][0]
    assert first["body"] == edited_body
    assert first["original_body"] != edited_body
    after = renderer.render_preview("napoleon", product_id, page=1)
    assert Path(after["cache_path"]).read_bytes() != before_bytes
    assert after["page_count"] == 3
    assert renderer.render_preview("napoleon", product_id, page=3)["page"] == 3
    with pytest.raises(ValidationError, match="preview page"):
        renderer.render_preview("napoleon", product_id, page=4)


def test_landscape_render_and_unsupported_design_are_truthful(repurpose) -> None:
    store, products, renderer, validator, _ = repurpose
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    design = {**product["revision"]["design"], "orientation": "landscape"}
    landscape = products.update_product(
        "napoleon",
        product["record"]["product_id"],
        expected_revision_id=product["revision_id"],
        design=design,
    )
    preview = renderer.render_preview(
        "napoleon", product["record"]["product_id"]
    )
    assert preview["width"] == 960
    assert preview["height"] < preview["width"]
    manifest = renderer.render_full(
        "napoleon",
        product["record"]["product_id"],
        profiles=("A4_PDF",),
    )
    root = (
        store.render_root(
            "napoleon", product["record"]["product_id"], landscape["revision_id"]
        )
        / manifest["render_id"]
    )
    assert b"/MediaBox [0 0 841.89 595.28]" in (
        root / "customer_files" / "printable-a4.pdf"
    ).read_bytes()

    unsupported_design = {
        **landscape["revision"]["design"],
        "accent_theme": "custom-brand",
    }
    unsupported = products.update_product(
        "napoleon",
        product["record"]["product_id"],
        expected_revision_id=landscape["revision_id"],
        design=unsupported_design,
    )
    report = validator.validate(
        "napoleon",
        unsupported["record"]["product_id"],
        render_outputs=False,
    )
    assert not report.valid
    assert "unsupported_design_setting" in {item.code for item in report.issues}


def test_collection_defaults_apply_and_unknown_collections_fail(repurpose) -> None:
    _, products, _, _, _ = repurpose
    collection = products.create_collection(
        "napoleon",
        name="Archive Series",
        design_template_id="museum_archive",
        footer="Archive Series - licensed for personal use",
        output_profiles=("A4_PDF",),
    )
    product = products.create_product(
        "napoleon",
        recipe_id="fact_card_set",
        collection_id=collection.collection_id,
    )
    revision = product["revision"]
    assert revision["collection_id"] == collection.collection_id
    assert revision["design"]["template_id"] == "museum_archive"
    assert revision["design"]["footer"] == collection.footer
    assert revision["output_profiles"] == [
        "A4_PDF",
        "INDIVIDUAL_PNG",
        "PREVIEW_PNG",
    ]
    assert revision["listing"]["file_formats"] == ["PDF", "PNG"]
    with pytest.raises(ValidationError, match="collection not found"):
        products.create_product(
            "napoleon",
            recipe_id="fact_card_set",
            collection_id="collection_missing",
        )


def test_quiz_has_answer_key_and_bundle_binds_exact_exports(repurpose) -> None:
    store, products, _, validator, exporter = repurpose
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
    assert [item["folder"] for item in manifest["member_exports"]] == [
        "01_Fact_Card_Set",
        "02_Quiz_and_Answer_Key",
    ]
    root = store.export_root("napoleon", bundle_id, manifest["export_id"])
    with ZipFile(root / "customer_download.zip") as archive:
        names = archive.namelist()
    assert any(name.startswith("customer_files/members/01_Fact_Card_Set/") for name in names)
    assert any(
        name.startswith("customer_files/members/02_Quiz_and_Answer_Key/")
        for name in names
    )


def test_activity_does_not_bind_unrendered_visuals(repurpose) -> None:
    store, products, _, validator, _ = repurpose
    current = store.load_current_catalog("napoleon")
    items = tuple(
        replace(item, visual_refs=("visual_not_rendered",))
        if item.type == KnowledgeType.QUESTION
        else item
        for item in current.items
    )
    store.save_catalog(
        replace(
            current,
            revision_id="knowledge_with_question_visuals",
            parent_revision_id=current.revision_id,
            items=items,
            content_sha256=canonical_sha256([item.to_dict() for item in items]),
        )
    )

    quiz = products.create_product("napoleon", recipe_id="quiz_answer_key")

    assert all(
        slot["visual_revision_id"] is None
        for slot in quiz["revision"]["content_slots"]
    )
    report = validator.validate(
        "napoleon", quiz["record"]["product_id"], render_outputs=False
    )
    assert not any(issue.code.startswith("visual_") for issue in report.issues)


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
    previewed = service.execute(
        RepurposeCommand(
            "products.preview",
            "napoleon",
            {"product_id": product_id, "page": 2},
        )
    )
    assert previewed.payload["result"]["page"] == 2
    assert previewed.payload["result"]["page_count"] == 3
    assert previewed.payload["result"]["content_url"].endswith("/2/content")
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
