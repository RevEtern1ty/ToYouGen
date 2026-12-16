"""Run the primary digital product workflow from knowledge to delivery."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import shutil
from zipfile import ZipFile

import pytest

from core.application.repurpose.engine_service import DigitalProductEngineService
from core.application.repurpose.export_service import RepurposeExportService
from core.application.repurpose.listing_service import ListingStudioService
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.application.repurpose.validation_service import RepurposeValidationService
from core.domain.repurpose import ProductRevision, canonical_sha256
from core.infrastructure.storage.repurpose_store import RepurposeStore
from tests.test_repurpose_domain import Ids, NOW, StableContext, _catalog


def _language_catalog(language: str):
    catalog = _catalog()
    if language != "ru":
        return catalog
    items = tuple(
        replace(
            item,
            title=f"\u041f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u0439 "
            f"\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b {index}",
            body=(
                "\u041f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u0439 "
                "\u0443\u0447\u0435\u0431\u043d\u044b\u0439 "
                f"\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b {index} "
                "\u0441\u043e\u0434\u0435\u0440\u0436\u0438\u0442 "
                "\u0441\u0432\u044f\u0437\u0430\u043d\u043d\u043e\u0435 \u0441 "
                "\u0438\u0441\u0442\u043e\u0447\u043d\u0438\u043a\u043e\u043c "
                "\u043e\u043f\u0438\u0441\u0430\u043d\u0438\u0435 "
                "\u0441\u043e\u0431\u044b\u0442\u0438\u044f \u0438 "
                "\u0441\u043e\u0445\u0440\u0430\u043d\u044f\u0435\u0442 "
                "\u043a\u0438\u0440\u0438\u043b\u043b\u0438\u0447\u0435\u0441\u043a\u0438\u0439 "
                "\u0442\u0435\u043a\u0441\u0442."
            ),
            short_body=(
                "\u041f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u0439 "
                f"\u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b {index}."
            ),
            language="ru",
            answer=(
                "\u041f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u044b\u0439 "
                f"\u043e\u0442\u0432\u0435\u0442 {index}."
                if item.answer
                else None
            ),
            origin_hash=canonical_sha256({"language": "ru", "index": index}),
        )
        for index, item in enumerate(catalog.items, start=1)
    )
    return replace(
        catalog,
        revision_id="knowledge_ru_0001",
        items=items,
        content_sha256=canonical_sha256([item.to_dict() for item in items]),
    )


@pytest.mark.parametrize(
    ("recipe_id", "theme_id", "language", "page_size", "content_count"),
    (
        ("fact_card_set", "museum_archive", "en", "A4", 12),
        ("timeline_poster", "documentary", "ru", "US_LETTER", 8),
        ("illustrated_mini_guide", "vintage_editorial", "en", "US_LETTER", 16),
        ("quiz_worksheet_pack", "modern_reference", "ru", "A4", 12),
        ("fact_card_set", "academic_clean", "ru", "US_LETTER", 12),
        ("illustrated_mini_guide", "illustrated_learning", "ru", "A4", 16),
    ),
)
def test_flagship_pairwise_render_matrix_covers_themes_languages_and_sizes(
    tmp_path: Path,
    recipe_id: str,
    theme_id: str,
    language: str,
    page_size: str,
    content_count: int,
) -> None:
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(_language_catalog(language))
    products = ProductService(
        store=store,
        extractor=StableContext({"final_script_revision": "revision_final_001"}),  # type: ignore[arg-type]
        clock=lambda: NOW,
        id_factory=Ids(),
    )
    created = products.create_product(
        "napoleon", recipe_id=recipe_id, language=language
    )
    if language == "ru":
        assert any("\u0400" <= char <= "\u04ff" for char in created["revision"]["title"])
        assert all(
            term not in " ".join(created["revision"]["listing"]["tags"])
            for term in ("printable", "digital download", "learning resource")
        )
        if recipe_id == "illustrated_mini_guide":
            assert all(
                not slot["title"].startswith("Fact:")
                for slot in created["revision"]["content_slots"]
            )
    product_id = created["record"]["product_id"]
    variant = DigitalProductEngineService(store=store, clock=lambda: NOW).create_variant(
        "napoleon",
        product_id,
        language=language,
        page_size=page_size,
        content_count=content_count,
        theme_id=theme_id,
    )
    renderer = RepurposeRenderingService(
        store=store,
        products=products,
        clock=lambda: NOW,
    )
    profile = "A4_PDF" if page_size == "A4" else "US_LETTER_PDF"
    preview = renderer.render_preview(
        "napoleon",
        product_id,
        profile=profile,
        variant_id=variant.variant_id,
    )
    composition = store.load_product_composition(
        "napoleon", product_id, preview["composition_id"]
    )
    assert composition.theme_id == theme_id
    assert composition.pages[0].options["language"] == language
    assert preview["overflow"] is False
    if language == "ru" and recipe_id == "fact_card_set":
        staging = tmp_path / "ru-listing"
        (staging / "previews").mkdir(parents=True)
        (staging / "customer_files").mkdir(parents=True)
        shutil.copy2(preview["cache_path"], staging / "previews" / "page-001.png")
        (staging / "customer_files" / "printable.pdf").write_bytes(b"%PDF fixture")
        listing = ListingStudioService().build(
            ProductRevision.from_dict(created["revision"]),
            staging,
            render_manifest={"page_counts": {profile: preview["page_count"]}},
            member_manifests=[],
        )
        assert len(listing["mockups"]["mockups"]) == 7
    assert variant in DigitalProductEngineService(store=store).get_state(
        "napoleon", reconcile=False
    ).variants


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
