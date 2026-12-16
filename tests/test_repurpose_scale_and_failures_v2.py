"""Exercise large product workloads and failure recovery."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from core.application.repurpose.engine_service import DigitalProductEngineService
from core.application.repurpose.export_service import RepurposeExportService
from core.application.repurpose.knowledge_service import KnowledgeService
from core.application.repurpose.marketplace import get_marketplace_adapter
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.application.repurpose.validation_service import RepurposeValidationService
from core.domain.repurpose import KnowledgeRelation, KnowledgeRelationType
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError
from tests.test_repurpose_domain import Ids as DomainIds
from tests.test_repurpose_domain import NOW, StableContext, _catalog as domain_catalog
from tests.test_repurpose_security_and_scale import Context, Ids, _catalog


def test_engine_restart_scales_to_1000_knowledge_50_masters_and_36_variants(
    tmp_path: Path,
) -> None:
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(_catalog(1000))
    products = ProductService(
        store=store,
        extractor=Context(),  # type: ignore[arg-type]
        id_factory=Ids(),
    )
    started = time.perf_counter()
    records = []
    for index in range(50):
        start = index * 12
        selected_count = 24 if index == 0 else 12
        selected = [
            f"kn_{value % 1000:04d}"
            for value in range(start, start + selected_count)
        ]
        records.append(
            products.create_product(
                "scale",
                recipe_id="fact_card_set",
                selected_knowledge_ids=selected,
            )
        )
    engine = DigitalProductEngineService(store=store)
    state = engine.get_state("scale")
    first = records[0]
    audiences = ["general", "history_enthusiast", "student", "teacher", "younger_audience"]
    themes = [
        "museum_archive",
        "documentary",
        "vintage_editorial",
        "modern_reference",
        "academic_clean",
        "illustrated_learning",
    ]
    variants = []
    for index in range(36):
        variants.append(
            engine.create_variant(
                "scale",
                first["record"]["product_id"],
                language="en",
                page_size="US_LETTER" if index % 3 == 0 else "A4",
                content_count=(12, 18, 24)[index % 3],
                audience=audiences[index % len(audiences)],
                theme_id=themes[index % len(themes)],
                density=("airy", "comfortable", "compact")[index % 3],
                marketplace_profile=(
                    "generic-local-v1" if index % 2 else "etsy-local-v1"
                ),
                options={
                    "card_mode": (
                        "front_only",
                        "front_back",
                        "individual_cards",
                    )[index % 3],
                    "sequence": index,
                },
            )
        )
    restarted = DigitalProductEngineService(store=store).get_state(
        "scale", reconcile=False
    )
    elapsed = time.perf_counter() - started
    assert len(state.knowledge_nodes) == 1000
    assert len(store.list_product_records("scale")) == 50
    assert len(restarted.variants) == 36
    assert len({item.variant_id for item in variants}) == 36
    assert len(restarted.dependencies) == 24 + 49 * 12
    assert elapsed < 30


def test_variant_and_relation_failures_are_explicit_and_restart_safe(
    tmp_path: Path,
) -> None:
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(domain_catalog())
    products = ProductService(
        store=store,
        extractor=StableContext({"final_script_revision": "revision_final_001"}),  # type: ignore[arg-type]
        clock=lambda: NOW,
        id_factory=DomainIds(),
    )
    card = products.create_product("napoleon", recipe_id="fact_card_set")
    timeline = products.create_product("napoleon", recipe_id="timeline_poster")
    engine = DigitalProductEngineService(store=store, clock=lambda: NOW)
    with pytest.raises(ValidationError, match="cannot exceed enabled master"):
        engine.create_variant(
            "napoleon", card["record"]["product_id"], content_count=49
        )
    with pytest.raises(ValidationError, match="card ordering"):
        engine.create_variant(
            "napoleon",
            card["record"]["product_id"],
            content_count=12,
            options={"ordering": "random"},
        )
    with pytest.raises(ValidationError, match="translated master"):
        engine.create_variant(
            "napoleon",
            card["record"]["product_id"],
            content_count=12,
            language="ru",
        )
    with pytest.raises(ValidationError, match="timeline count"):
        engine.create_variant(
            "napoleon", timeline["record"]["product_id"], content_count=7
        )
    with pytest.raises(ValidationError, match="does not exist"):
        engine.add_relation(
            "napoleon",
            KnowledgeRelation(
                relation_id="relation_missing",
                source_knowledge_id="kn_001_fact",
                target_knowledge_id="missing_node",
                relation_type=KnowledgeRelationType.RELATED_TO,
            ),
        )
    variant = engine.create_variant(
        "napoleon", card["record"]["product_id"], content_count=12
    )
    products.update_product(
        "napoleon",
        card["record"]["product_id"],
        expected_revision_id=card["revision_id"],
        title="Updated master title",
    )
    renderer = RepurposeRenderingService(store=store, products=products)
    with pytest.raises(ValidationError, match="stale for this revision"):
        renderer.render_preview(
            "napoleon",
            card["record"]["product_id"],
            variant_id=variant.variant_id,
        )
    knowledge = KnowledgeService(
        extractor=StableContext({"final_script_revision": "revision_final_001"}),  # type: ignore[arg-type]
        store=store,
        clock=lambda: NOW,
        id_factory=DomainIds(),
    )
    catalog = store.load_current_catalog("napoleon")
    with pytest.raises(ValidationError, match="event or period"):
        knowledge.add_manual_item(
            "napoleon",
            expected_catalog_revision_id=catalog.revision_id,
            item_type="period",
            title="Undated period",
            body="A period description must include an explicit date label.",
            short_body="Undated period",
            language="en",
        )
    state_path = store.repurpose_root("napoleon") / "engine" / "state.v2.json"
    state_path.write_text("{corrupt", encoding="utf-8")
    with pytest.raises(ValidationError, match="invalid digital product engine state"):
        store.load_engine_state("napoleon")


def test_etsy_package_constraints_use_one_central_adapter(tmp_path: Path) -> None:
    adapter = get_marketplace_adapter("etsy", "etsy-local-v1")
    files = []
    for index in range(6):
        path = tmp_path / f"file-{index}.zip"
        path.write_bytes(b"safe")
        files.append(path)
    issues = adapter.validate_package(tuple(files))
    assert [item["code"] for item in issues] == ["marketplace.package.file_count"]
    oversized = tmp_path / "oversized.zip"
    with oversized.open("wb") as stream:
        stream.truncate(20 * 1024 * 1024 + 1)
    issues = adapter.validate_package((oversized,))
    assert [item["code"] for item in issues] == ["marketplace.package.file_size"]


def test_engine_migration_does_not_rewrite_approved_history_or_exports(
    tmp_path: Path,
) -> None:
    store = RepurposeStore(
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
    )
    store.save_catalog(domain_catalog())
    ids = DomainIds()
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
    product = products.create_product("napoleon", recipe_id="fact_card_set")
    product_id = product["record"]["product_id"]
    revision_id = product["revision_id"]
    assert validator.validate("napoleon", product_id).valid
    products.approve_product("napoleon", product_id, expected_revision_id=revision_id)
    manifest = exporter.export(
        "napoleon", product_id, expected_revision_id=revision_id
    )
    revision_path = store.product_revision_path("napoleon", product_id, revision_id)
    record_path = store.product_root("napoleon", product_id) / "record.json"
    export_path = (
        store.export_root("napoleon", product_id, manifest["export_id"])
        / "internal"
        / "export_manifest.json"
    )
    before = (revision_path.read_bytes(), record_path.read_bytes(), export_path.read_bytes())
    DigitalProductEngineService(store=store, clock=lambda: NOW).get_state("napoleon")
    after = (revision_path.read_bytes(), record_path.read_bytes(), export_path.read_bytes())
    assert after == before
