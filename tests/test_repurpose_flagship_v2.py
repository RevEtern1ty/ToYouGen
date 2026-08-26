from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

from core.application.repurpose.export_service import RepurposeExportService
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.application.repurpose.validation_service import RepurposeValidationService
from core.domain.repurpose import ProductRevision
from core.infrastructure.storage.repurpose_store import RepurposeStore
from tests.test_repurpose_domain import Ids, NOW, StableContext, _catalog


def test_five_flagship_products_render_validate_export_and_bundle_exact_revisions(
    tmp_path: Path,
) -> None:
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(_catalog())
    ids = Ids()
    products = ProductService(
        store=store,
        extractor=StableContext({"final_script_revision": "revision_final_001"}),  # type: ignore[arg-type]
        clock=lambda: NOW,
        id_factory=ids,
    )
    renderer = RepurposeRenderingService(store=store, products=products, clock=lambda: NOW)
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

    expected_pages = {
        "fact_card_set": 3,
        "timeline_poster": 1,
        "illustrated_mini_guide": 17,
        "quiz_worksheet_pack": 3,
    }
    product_ids: list[str] = []
    revision_ids: dict[str, str] = {}
    for recipe_id in expected_pages:
        created = products.create_product("napoleon", recipe_id=recipe_id)
        product_id = created["record"]["product_id"]
        revision_id = created["revision_id"]
        revision = ProductRevision.from_dict(created["revision"])
        assert revision.recipe_version == 2
        assert len({slot.knowledge_id for slot in revision.content_slots}) == len(
            revision.content_slots
        )
        preview = renderer.render_preview(
            "napoleon",
            product_id,
            revision_id=revision_id,
            profile="A4_PDF",
        )
        assert preview["page_count"] == expected_pages[recipe_id]
        render = renderer.render_full(
            "napoleon", product_id, revision_id=revision_id
        )
        assert render["page_counts"]["A4_PDF"] == expected_pages[recipe_id]
        assert (
            render["composition_snapshots"]["A4_PDF"]["composition_sha256"]
            == preview["composition_sha256"]
        )
        assert not render["overflow_pages"]
        report = validator.validate("napoleon", product_id)
        assert report.valid, [item.to_dict() for item in report.issues]
        products.approve_product(
            "napoleon", product_id, expected_revision_id=revision_id
        )
        exported = exporter.export(
            "napoleon", product_id, expected_revision_id=revision_id
        )
        assert exported["listing_mockups"]["derived_from_actual_pages"] is True
        assert exported["buyer_experience"]["derived_from_actual_artifacts"] is True
        assert exported["marketplace_package_check"]["passed"] is True
        root = store.export_root("napoleon", product_id, exported["export_id"])
        with ZipFile(root / "customer_download.zip") as archive:
            names = set(archive.namelist())
        assert names
        assert all(
            not name.startswith(("listing/", "previews/", "internal/"))
            for name in names
        )
        product_ids.append(product_id)
        revision_ids[product_id] = revision_id

    card_revision = store.load_product_revision(
        "napoleon", product_ids[0], revision_ids[product_ids[0]]
    )
    card_render = renderer.render_full(
        "napoleon", product_ids[0], revision_id=card_revision.revision_id
    )
    assert sum(
        item["profile"] == "INDIVIDUAL_PNG" for item in card_render["files"]
    ) == 12

    timeline_composition_id = renderer.render_preview(
        "napoleon", product_ids[1], revision_id=revision_ids[product_ids[1]]
    )["composition_id"]
    timeline_composition = store.load_product_composition(
        "napoleon", product_ids[1], timeline_composition_id
    )
    decisions = {item["code"]: item["value"] for item in timeline_composition.decisions}
    assert decisions["timeline.chronological"] is True
    assert decisions["timeline.undated"] == []
    assert decisions["timeline.omitted"] == []

    guide_preview = renderer.render_preview(
        "napoleon", product_ids[2], revision_id=revision_ids[product_ids[2]], page=2
    )
    guide_composition = store.load_product_composition(
        "napoleon", product_ids[2], guide_preview["composition_id"]
    )
    assert guide_composition.pages[0].options["mode"] == "cover"
    assert all(page.options["mode"] != "cover" for page in guide_composition.pages[1:])

    quiz_preview = renderer.render_preview(
        "napoleon", product_ids[3], revision_id=revision_ids[product_ids[3]], page=3
    )
    quiz_composition = store.load_product_composition(
        "napoleon", product_ids[3], quiz_preview["composition_id"]
    )
    assert [page.options["mode"] for page in quiz_composition.pages] == [
        "quiz",
        "answer_key",
        "matching_worksheet",
    ]
    assert all(block.options["answer"] for block in quiz_composition.pages[1].blocks)

    bundle = products.create_bundle(
        "napoleon",
        title="Napoleon Learning Bundle",
        member_product_ids=product_ids,
    )
    bundle_id = bundle["record"]["product_id"]
    bundle_revision_id = bundle["revision_id"]
    bundle_revision = ProductRevision.from_dict(bundle["revision"])
    assert bundle_revision.recipe_version == 2
    assert bundle_revision.member_revisions == tuple(
        {"product_id": item, "revision_id": revision_ids[item]}
        for item in product_ids
    )
    report = validator.validate("napoleon", bundle_id)
    assert report.valid, [item.to_dict() for item in report.issues]
    products.approve_product(
        "napoleon", bundle_id, expected_revision_id=bundle_revision_id
    )
    manifest = exporter.export(
        "napoleon", bundle_id, expected_revision_id=bundle_revision_id
    )
    assert len(manifest["member_exports"]) == 4
    assert {
        (item["product_id"], item["revision_id"])
        for item in manifest["member_exports"]
    } == set(revision_ids.items())
    assert len(manifest["listing_mockups"]["mockups"]) == 8
