"""Create an isolated, deterministic Digital Product Engine 2.0 QA project."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path


FIXTURE_TOPIC_ID = "step24_engine2_qa"
FIXTURE_TITLE = "Museum Learning Lab: Documented Campaign Evidence"
FIXTURE_TIME = datetime(2026, 8, 27, 9, 0, tzinfo=timezone.utc)


class _Ids:
    def __init__(self) -> None:
        self.value = 0

    def __call__(self, prefix: str) -> str:
        self.value += 1
        return f"{prefix}_step24_qa_{self.value:04d}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--runtime-root",
        type=Path,
        required=True,
        help="Absolute disposable ToYouGen runtime root.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.runtime_root.is_absolute():
        raise SystemExit("--runtime-root must be absolute")
    runtime_root = args.runtime_root.resolve(strict=False)
    runtime_root.mkdir(parents=True, exist_ok=True)
    os.environ["TOYOUGEN_RUNTIME_ROOT"] = str(runtime_root)

    _create_project_if_missing()

    from core.application.operator.release_service import ReleaseService

    ReleaseService().migrate()
    result = _build_products()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def _create_project_if_missing() -> None:
    from core.application.projects.project_service import ProjectService
    from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, TOPICS_FILE
    from scripts.create_step23_repurpose_fixture import (
        _create_approved_artifacts,
        _registered_topics,
    )

    if TOPICS_FILE.is_file() and FIXTURE_TOPIC_ID in _registered_topics(TOPICS_FILE):
        return
    ProjectService().create_project(
        topic_id=FIXTURE_TOPIC_ID,
        title=FIXTURE_TITLE,
        context=(
            "Deterministic offline Step 24 QA evidence. This synthetic fixture contains "
            "no personal data and makes no claim about a real marketplace product."
        ),
        niche="education",
        language="en",
        style="documentary",
    )
    topic_root = DATA_DIR / FIXTURE_TOPIC_ID
    topic_root.mkdir(parents=True, exist_ok=True)
    (topic_root / "facts.yaml").write_text(
        "- id: fixture-source\n  note: Deterministic Step 24 QA evidence.\n",
        encoding="utf-8",
    )
    _create_approved_artifacts(
        FIXTURE_TOPIC_ID,
        profile="healthy",
        title=FIXTURE_TITLE,
        language="en",
        output_dir=OUTPUT_DIR,
    )


def _build_products() -> dict[str, object]:
    from core.application.repurpose.engine_service import DigitalProductEngineService
    from core.application.repurpose.export_service import RepurposeExportService
    from core.application.repurpose.health_service import ProductHealthService
    from core.application.repurpose.knowledge_extractor import KnowledgeExtractor
    from core.application.repurpose.product_service import ProductService
    from core.application.repurpose.rendering_service import RepurposeRenderingService
    from core.application.repurpose.validation_service import RepurposeValidationService
    from core.application.workspace import TopicWorkspaceService
    from core.infrastructure.storage.repurpose_store import RepurposeStore

    workspace = TopicWorkspaceService()
    store = RepurposeStore(output_dir=workspace.output_dir)
    extractor = KnowledgeExtractor(workspace_service=workspace, store=store)
    existing = store.list_product_records(FIXTURE_TOPIC_ID)
    if existing:
        if len(existing) < 5:
            raise RuntimeError(
                "partial Step 24 fixture found; use a new disposable runtime root"
            )
        state = DigitalProductEngineService(store=store).get_state(FIXTURE_TOPIC_ID)
        return {
            "reused": True,
            "runtime_root": str(workspace.output_dir.parent),
            "topic_id": FIXTURE_TOPIC_ID,
            "knowledge_count": len(state.knowledge_nodes),
            "product_ids": [item.product_id for item in existing],
            "variant_ids": [item.variant_id for item in state.variants],
            "product_line_ids": [item.line_id for item in state.product_lines],
        }

    catalog = extractor.analyze(FIXTURE_TOPIC_ID)
    ids = _Ids()
    products = ProductService(
        store=store,
        extractor=extractor,
        clock=lambda: FIXTURE_TIME,
        id_factory=ids,
    )
    renderer = RepurposeRenderingService(
        store=store,
        products=products,
        clock=lambda: FIXTURE_TIME,
    )
    validator = RepurposeValidationService(
        store=store,
        products=products,
        renderer=renderer,
        clock=lambda: FIXTURE_TIME,
        id_factory=ids,
    )
    exporter = RepurposeExportService(
        store=store,
        products=products,
        renderer=renderer,
        clock=lambda: FIXTURE_TIME,
        id_factory=ids,
    )
    engine = DigitalProductEngineService(store=store, clock=lambda: FIXTURE_TIME)
    health = ProductHealthService(
        store=store,
        products=products,
        validator=validator,
    )

    recipes = (
        ("fact_card_set", "Museum Evidence Cards"),
        ("timeline_poster", "Documented Evidence Timeline"),
        ("illustrated_mini_guide", "Museum Learning Mini Guide"),
        ("quiz_worksheet_pack", "Evidence Quiz and Worksheet Pack"),
    )
    product_ids: list[str] = []
    export_ids: list[str] = []
    for recipe_id, title in recipes:
        created = products.create_product(
            FIXTURE_TOPIC_ID,
            recipe_id=recipe_id,
            title=title,
        )
        product_id = created["record"]["product_id"]
        revision_id = created["revision_id"]
        rights = {
            str(slot["visual_revision_id"]): True
            for slot in created["revision"]["content_slots"]
            if slot.get("visual_revision_id")
        }
        if rights:
            # The fixture created these synthetic images locally and owns their rights.
            created = products.update_product(
                FIXTURE_TOPIC_ID,
                product_id,
                expected_revision_id=revision_id,
                rights_confirmations=rights,
            )
            revision_id = created["revision_id"]
        report = validator.validate(FIXTURE_TOPIC_ID, product_id)
        if not report.valid:
            raise RuntimeError(
                f"fixture product {recipe_id} failed validation: "
                f"{[item.code for item in report.issues]}"
            )
        health.evaluate(
            FIXTURE_TOPIC_ID,
            product_id,
            mode="production",
            render_outputs=False,
        )
        products.approve_product(
            FIXTURE_TOPIC_ID,
            product_id,
            expected_revision_id=revision_id,
        )
        exported = exporter.export(
            FIXTURE_TOPIC_ID,
            product_id,
            expected_revision_id=revision_id,
        )
        product_ids.append(product_id)
        export_ids.append(str(exported["export_id"]))

    card_record = store.load_product_record(FIXTURE_TOPIC_ID, product_ids[0])
    card_revision = store.load_product_revision(
        FIXTURE_TOPIC_ID,
        product_ids[0],
        card_record.current_revision_id,
    )
    card_variant = engine.create_variant(
        FIXTURE_TOPIC_ID,
        product_ids[0],
        language="en",
        page_size="US_LETTER",
        content_count=sum(item.enabled for item in card_revision.content_slots),
        audience="teacher",
        theme_id="academic_clean",
        density="compact",
        marketplace_profile="generic-local-v1",
        options={"card_mode": "front_back", "ordering": "chronological"},
    )
    variant_render = renderer.render_full(
        FIXTURE_TOPIC_ID,
        product_ids[0],
        revision_id=card_record.current_revision_id,
        variant_id=card_variant.variant_id,
    )
    line = engine.create_product_line(
        FIXTURE_TOPIC_ID,
        name="Museum Learning Series",
        product_ids=product_ids,
        theme_id="museum_archive",
        audience="teacher",
    )

    bundle = products.create_bundle(
        FIXTURE_TOPIC_ID,
        title="Museum Learning Bundle",
        member_product_ids=product_ids,
    )
    bundle_id = bundle["record"]["product_id"]
    bundle_revision_id = bundle["revision_id"]
    bundle_report = validator.validate(FIXTURE_TOPIC_ID, bundle_id)
    if not bundle_report.valid:
        raise RuntimeError(
            "fixture bundle failed validation: "
            f"{[item.code for item in bundle_report.issues]}"
        )
    products.approve_product(
        FIXTURE_TOPIC_ID,
        bundle_id,
        expected_revision_id=bundle_revision_id,
    )
    bundle_export = exporter.export(
        FIXTURE_TOPIC_ID,
        bundle_id,
        expected_revision_id=bundle_revision_id,
    )
    product_ids.append(bundle_id)
    export_ids.append(str(bundle_export["export_id"]))

    state = engine.get_state(FIXTURE_TOPIC_ID)
    return {
        "reused": False,
        "runtime_root": str(workspace.output_dir.parent),
        "topic_id": FIXTURE_TOPIC_ID,
        "knowledge_count": len(catalog.items),
        "product_ids": product_ids,
        "export_ids": export_ids,
        "variant_ids": [card_variant.variant_id],
        "variant_render_ids": [str(variant_render["render_id"])],
        "product_line_ids": [line.line_id],
        "dependency_count": len(state.dependencies),
        "network_calls": 0,
    }


if __name__ == "__main__":
    raise SystemExit(main())
