"""Exercise layout, rights and output rules in the product engine."""

from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from core.application.repurpose.composition_service import COMPOSITION_ENGINE_VERSION
from core.application.repurpose.engine_service import DigitalProductEngineService
from core.application.repurpose.export_service import RepurposeExportService
from core.application.repurpose.health_service import ProductHealthService
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.recommendation_service import RecommendationService
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.application.repurpose.validation_service import RepurposeValidationService
from core.domain.repurpose import (
    DESIGN_TEMPLATES,
    MARKETPLACE_PROFILES,
    AudienceProfile,
    KnowledgeRelation,
    KnowledgeRelationType,
    KnowledgeType,
    ProductOverride,
    get_recipe,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError
from tests.test_repurpose_domain import Ids, NOW, StableContext, _catalog


def _services(tmp_path: Path):
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(_catalog())
    products = ProductService(
        store=store,
        extractor=StableContext({"final_script_revision": "revision_final_001"}),  # type: ignore[arg-type]
        clock=lambda: NOW,
        id_factory=Ids(),
    )
    renderer = RepurposeRenderingService(store=store, products=products, clock=lambda: NOW)
    validator = RepurposeValidationService(
        store=store,
        products=products,
        renderer=renderer,
        clock=lambda: NOW,
        id_factory=Ids(),
    )
    return store, products, renderer, validator


def test_knowledge_recipe_theme_and_marketplace_contracts_are_complete() -> None:
    assert {item.value for item in KnowledgeType} == {
        "fact",
        "event",
        "person",
        "place",
        "concept",
        "question",
        "cause_effect",
        "comparison",
        "statistic",
        "definition",
        "relationship",
        "period",
        "claim",
        "visual_candidate",
        "learning_objective",
    }
    flagship = {
        "fact_card_set",
        "timeline_poster",
        "illustrated_mini_guide",
        "quiz_worksheet_pack",
        "learning_pack_bundle",
    }
    assert all(get_recipe(item).flagship for item in flagship)
    assert all(get_recipe(item).recipe_version == 2 for item in flagship)
    assert get_recipe("fact_card_set", 1).recipe_version == 1
    required_themes = {
        "museum_archive",
        "documentary",
        "vintage_editorial",
        "modern_reference",
        "academic_clean",
        "illustrated_learning",
    }
    assert required_themes <= set(DESIGN_TEMPLATES)
    assert set(MARKETPLACE_PROFILES) == {"etsy", "generic"}
    etsy = MARKETPLACE_PROFILES["etsy"]
    assert etsy.max_files == 5
    assert etsy.max_file_size_bytes == 20 * 1024 * 1024


def test_engine_migrates_v1_state_and_persists_relations_variants_and_lines(
    tmp_path: Path,
) -> None:
    store, products, renderer, _ = _services(tmp_path)
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    revision_id = product["revision_id"]
    engine = DigitalProductEngineService(store=store, clock=lambda: NOW)

    migrated = engine.get_state("napoleon")
    assert migrated.schema_version == 2
    assert migrated.knowledge_catalog_revision_id == "knowledge_0001"
    assert len(migrated.knowledge_nodes) == len(_catalog().items)
    first = next(item for item in migrated.knowledge_nodes if item.knowledge_id == "kn_001_fact")
    assert first.revision_number == 1
    assert first.is_current is True
    assert first.product_usage_ids == (product_id,)

    relation = KnowledgeRelation(
        relation_id="relation_001",
        source_knowledge_id="kn_001_fact",
        target_knowledge_id="kn_002_fact",
        relation_type=KnowledgeRelationType.CAUSES,
        source_refs=("source_001",),
    )
    engine.add_relation("napoleon", relation)
    variant = engine.create_variant(
        "napoleon",
        product_id,
        language="en",
        page_size="A4",
        content_count=12,
        audience=AudienceProfile.STUDENT.value,
        theme_id="illustrated_learning",
        density="compact",
        overrides=(
            ProductOverride(
                knowledge_id="kn_001_fact",
                field="body",
                value="Product-only reviewed copy.",
            ),
        ),
        options={"card_mode": "front_back", "ordering": "master"},
    )
    line = engine.create_product_line(
        "napoleon",
        name="Napoleon Classroom Series",
        product_ids=(product_id,),
        theme_id="academic_clean",
        audience="teacher",
    )
    restarted = DigitalProductEngineService(store=store, clock=lambda: NOW).get_state(
        "napoleon", reconcile=False
    )
    assert restarted.relations == (relation,)
    assert restarted.variants == (variant,)
    assert restarted.product_lines == (line,)
    assert line.effective_design_snapshot["snapshot_sha256"]

    preview = renderer.render_preview(
        "napoleon",
        product_id,
        revision_id=revision_id,
        variant_id=variant.variant_id,
    )
    assert preview["variant_id"] == variant.variant_id
    composition = store.load_product_composition(
        "napoleon", product_id, preview["composition_id"]
    )
    assert composition.theme_id == "illustrated_learning"
    assert composition.decisions[0]["engine_version"] == COMPOSITION_ENGINE_VERSION
    assert len(composition.pages) == 6
    assert [page.options["mode"] for page in composition.pages[:2]] == [
        "card_front",
        "card_back",
    ]
    assert composition.pages[0].blocks[0].text == "Product-only reviewed copy."
    assert composition.pages[1].blocks[0].options["title"] == "Evidence & notes"
    assert "Sources:" in composition.pages[1].blocks[0].text


def test_engine_dependency_graph_marks_only_changed_consumers_stale(tmp_path: Path) -> None:
    store, products, _, _ = _services(tmp_path)
    first_product = products.create_product(
        "napoleon",
        recipe_id="fact_card_set",
        selected_knowledge_ids=[f"kn_{index:03d}_fact" for index in range(1, 5)],
    )
    second_product = products.create_product(
        "napoleon",
        recipe_id="fact_card_set",
        selected_knowledge_ids=[f"kn_{index:03d}_fact" for index in range(5, 9)],
    )
    engine = DigitalProductEngineService(store=store, clock=lambda: NOW)
    engine.get_state("napoleon")
    store.save_catalog(_catalog("knowledge_0002", changed=True))
    engine.get_state("napoleon")
    stale = engine.stale_products("napoleon")
    assert set(stale) == {first_product["record"]["product_id"]}
    assert second_product["record"]["product_id"] not in stale


def test_opportunity_engine_is_scored_explainable_and_not_a_sales_claim() -> None:
    values = RecommendationService().recommend(
        _catalog(),
        approved_script=True,
        reusable_visual_count=6,
        approved_products=3,
    )
    assert values
    for value in values:
        assert 0 <= value["score"] <= 100
        assert value["status"] in {"excellent", "strong", "good", "weak", "blocked"}
        assert sum(item["score"] for item in value["score_dimensions"]) == value["score"]
        assert value["opportunity_rule_version"] == "product-opportunity-engine/2"
        assert value["sales_claim"] is False
        assert value["applied_defaults"]


def test_product_health_has_all_areas_and_blocker_precedence(tmp_path: Path) -> None:
    store, products, _, validator = _services(tmp_path)
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    health = ProductHealthService(
        store=store,
        products=products,
        validator=validator,
    ).evaluate(
        "napoleon",
        product["record"]["product_id"],
        mode="premium",
        render_outputs=False,
    )
    assert {item.area for item in health.areas} == {
        "content",
        "factual",
        "visual",
        "layout",
        "print",
        "rights",
        "buyer",
        "listing",
        "marketplace",
    }
    assert health.status == "warning"
    assert not health.blocker_codes
    assert store.load_product_health(
        "napoleon", product["record"]["product_id"], product["revision_id"]
    ) == health


def test_product_update_rejects_listing_metadata_over_profile_limits(
    tmp_path: Path,
) -> None:
    _, products, _, _ = _services(tmp_path)
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    listing = dict(product["revision"]["listing"])
    listing["tags"] = [f"tag-{index}" for index in range(14)]

    with pytest.raises(ValidationError, match="at most 13 tags"):
        products.update_product(
            "napoleon",
            product["record"]["product_id"],
            expected_revision_id=product["revision_id"],
            listing=listing,
        )


def test_variant_export_builds_truthful_buyer_and_listing_artifacts(tmp_path: Path) -> None:
    store, products, renderer, validator = _services(tmp_path)
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    revision_id = product["revision_id"]
    engine = DigitalProductEngineService(store=store, clock=lambda: NOW)
    variant = engine.create_variant(
        "napoleon",
        product_id,
        language="en",
        page_size="US_LETTER",
        content_count=12,
        audience="teacher",
        theme_id="academic_clean",
        density="airy",
        marketplace_profile="generic-local-v1",
        options={"card_mode": "individual_cards"},
    )
    assert validator.validate("napoleon", product_id).valid
    products.approve_product(
        "napoleon", product_id, expected_revision_id=revision_id
    )
    exporter = RepurposeExportService(
        store=store,
        products=products,
        renderer=renderer,
        clock=lambda: NOW,
        id_factory=Ids(),
    )
    manifest = exporter.export(
        "napoleon",
        product_id,
        expected_revision_id=revision_id,
        variant_id=variant.variant_id,
    )
    assert manifest["variant_id"] == variant.variant_id
    assert manifest["marketplace_profile"]["marketplace"] == "generic"
    assert manifest["buyer_experience"]["derived_from_actual_artifacts"] is True
    assert manifest["listing_mockups"]["derived_from_actual_pages"] is True
    assert len(manifest["listing_mockups"]["mockups"]) == 7
    root = store.export_root("napoleon", product_id, manifest["export_id"])
    render_manifest = json.loads(
        (root / "internal" / "render_manifest.json").read_text(encoding="utf-8")
    )
    assert "INDIVIDUAL_PNG" in render_manifest["profiles"]
    assert (root / "internal" / "product_variant.json").is_file()
    assert (root / "listing" / "buyer_experience.json").is_file()
    with ZipFile(root / "customer_download.zip") as archive:
        names = set(archive.namelist())
    assert all(not name.startswith(("listing/", "internal/", "previews/")) for name in names)
    with ZipFile(root / "marketplace_package.zip") as archive:
        marketplace_names = set(archive.namelist())
    assert "listing/mockup_manifest.json" in marketplace_names
    assert any(name.startswith("listing/mockups/") for name in marketplace_names)


def test_create_product_uses_one_catalog_snapshot(tmp_path: Path, monkeypatch) -> None:
    store, products, _, _ = _services(tmp_path)
    load_catalog = store.load_current_catalog
    calls = []

    def tracked_load(topic_id):
        calls.append(topic_id)
        return load_catalog(topic_id)

    monkeypatch.setattr(store, "load_current_catalog", tracked_load)
    created = products.create_product("napoleon", recipe_id="fact_card_set")
    assert calls == ["napoleon"]
    assert created == products.get_product("napoleon", created["record"]["product_id"])


def test_unchanged_graph_keeps_the_wire_format_without_reserializing(
    tmp_path: Path, monkeypatch
) -> None:
    from dataclasses import asdict

    store, products, _, _ = _services(tmp_path)
    products.create_product("napoleon", recipe_id="fact_card_set")
    engine = DigitalProductEngineService(store=store)
    state = engine.get_state("napoleon")
    catalog = store.load_current_catalog("napoleon")
    for record in (catalog.items[0], state):
        assert record.to_dict() == json.loads(json.dumps(asdict(record)))

    def unexpected_write(*args):
        pytest.fail("An unchanged graph should not be serialized or written")

    monkeypatch.setattr(type(state), "to_dict", unexpected_write)
    monkeypatch.setattr(store, "save_engine_state", unexpected_write)
    assert engine.get_state("napoleon") == state
