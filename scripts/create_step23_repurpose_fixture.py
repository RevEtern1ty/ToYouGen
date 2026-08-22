"""Create deterministic Step 23 Repurpose QA projects in a disposable runtime."""

from __future__ import annotations

import argparse
import io
import os
from datetime import datetime, timezone
from pathlib import Path


FIXTURE_TIME = datetime(2026, 8, 22, 18, 0, tzinfo=timezone.utc)
FIXTURE_TIMESTAMP = "2026-08-22T18:00:00Z"
PROFILES = (
    "healthy",
    "partial",
    "research-heavy",
    "old",
    "stale",
    "messy",
    "minimal",
    "scale",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--profile", choices=(*PROFILES, "all"), default="all")
    return parser.parse_args()


class _Ids:
    def __init__(self, profile: str) -> None:
        self.profile = profile.replace("-", "_")
        self.value = 0

    def revision(self) -> str:
        self.value += 1
        return f"rev_step23_{self.profile}_{self.value:04d}"

    def visual(self, prefix: str) -> str:
        self.value += 1
        return f"{prefix}_step23_{self.profile}_{self.value:04d}"


def main() -> int:
    args = parse_args()
    root = args.runtime_root.resolve(strict=False)
    if not root.is_absolute():
        raise SystemExit("--runtime-root must be absolute")
    root.mkdir(parents=True, exist_ok=True)
    os.environ["TOYOUGEN_RUNTIME_ROOT"] = str(root)

    profiles = PROFILES if args.profile == "all" else (args.profile,)
    for profile in profiles:
        _create_project(profile)
    from core.application.operator.release_service import ReleaseService

    ReleaseService().migrate()
    _prepare_repurpose_profiles(profiles)
    print(f"Created {len(profiles)} Step 23 fixture project(s) in {root}")
    return 0


def _prepare_repurpose_profiles(profiles: tuple[str, ...]) -> None:
    from core.application.repurpose.command_service import RepurposeCommandService

    service = RepurposeCommandService()
    if "stale" in profiles:
        topic_id = "step23_stale"
        catalog = service.extractor.analyze(topic_id)
        records = service.store.list_product_records(topic_id)
        if records:
            product = service.products.get_product(topic_id, records[0].product_id)
        else:
            product = service.products.create_product(
                topic_id,
                recipe_id="fact_card_set",
                title="Stale Product Built Before a Reviewed Knowledge Change",
            )
        if not product["stale"]:
            selected_id = product["revision"]["content_slots"][0]["knowledge_id"]
            item = next(
                item for item in catalog.items if item.knowledge_id == selected_id
            )
            service.knowledge.review_item(
                topic_id,
                selected_id,
                expected_catalog_revision_id=catalog.revision_id,
                decision="override",
                body=f"{item.body} Reviewed correction added after product creation.",
                short_body=f"{item.short_body} Reviewed correction.",
            )
    if "scale" in profiles:
        _prepare_scale_profile(service)


def _prepare_scale_profile(service) -> None:
    from core.application.repurpose.product_service import ProductService
    from core.domain.repurpose import (
        KnowledgeCatalogRevision,
        KnowledgeItem,
        KnowledgeType,
        OriginType,
        VerificationStatus,
        canonical_sha256,
    )

    topic_id = "step23_scale"
    base = service.extractor.analyze(topic_id)
    items = []
    for index in range(500):
        if index < 400:
            kind = KnowledgeType.FACT
        elif index < 450:
            kind = KnowledgeType.EVENT
        else:
            kind = KnowledgeType.QUESTION
        statement = (
            f"Scale evidence item {index + 1} is backed by the deterministic "
            "Step 23 fixture."
        )
        items.append(
            KnowledgeItem(
                knowledge_id=f"knowledge_step23_scale_{index + 1:04d}",
                type=kind,
                title=(
                    f"Which statement is supported by scale item {index + 1}?"
                    if kind == KnowledgeType.QUESTION
                    else f"Scale evidence item {index + 1}"
                ),
                body=statement,
                short_body=statement,
                language="en",
                origin=OriginType.DETERMINISTIC,
                source_refs=(f"scale_source_{index + 1:04d}",),
                claim_refs=(f"scale_claim_{index + 1:04d}",),
                scene_refs=(f"scene_{index % 100 + 1:03d}",),
                script_revision=base.upstream_bindings.get(
                    "final_script_revision"
                ),
                visual_refs=(f"visual_scale_{index % 100 + 1:03d}",),
                verification_status=VerificationStatus.VERIFIED,
                evidence_strength="exact",
                approval_status="approved",
                created_at=FIXTURE_TIMESTAMP,
                updated_at=FIXTURE_TIMESTAMP,
                origin_hash=canonical_sha256(
                    {"fixture": "step23-scale", "index": index, "kind": kind.value}
                ),
                answer=(statement if kind == KnowledgeType.QUESTION else None),
                date_label=(
                    str(1800 + index) if kind == KnowledgeType.EVENT else None
                ),
            )
        )
    catalog = KnowledgeCatalogRevision(
        revision_id="knowledge_step23_scale_0001",
        topic_id=topic_id,
        created_at=FIXTURE_TIMESTAMP,
        extractor_version="step23-scale-fixture/1",
        upstream_bindings=dict(base.upstream_bindings),
        items=tuple(items),
        content_sha256=canonical_sha256([item.to_dict() for item in items]),
        parent_revision_id=base.revision_id,
    )
    service.store.save_catalog(catalog)
    if len(service.store.list_product_records(topic_id)) >= 25:
        return

    class _ScaleIds:
        def __init__(self) -> None:
            self.value = 0

        def __call__(self, prefix: str) -> str:
            self.value += 1
            return f"{prefix}_step23_scale_{self.value:04d}"

    products = ProductService(
        store=service.store,
        extractor=service.extractor,
        id_factory=_ScaleIds(),
        clock=lambda: FIXTURE_TIME,
    )
    fact_ids = [
        item.knowledge_id
        for item in catalog.items
        if item.type == KnowledgeType.FACT
    ]
    for index in range(23):
        products.create_product(
            topic_id,
            recipe_id="fact_card_set",
            title=f"Scale Fact Card Set {index + 1:02d}",
        )
    products.create_product(
        topic_id,
        recipe_id="fact_card_set",
        title="Scale 36-card Set",
        selected_knowledge_ids=fact_ids[:36],
    )
    products.create_product(
        topic_id,
        recipe_id="illustrated_mini_guide",
        title="Scale 20-page Guide",
        selected_knowledge_ids=fact_ids[:19],
    )


def _create_project(profile: str) -> None:
    from core.application.projects.project_service import ProjectService
    from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, TOPICS_FILE

    topic_id = f"step23_{profile.replace('-', '_')}"
    title, language = _identity(profile)
    if not TOPICS_FILE.exists() or topic_id not in _registered_topics(TOPICS_FILE):
        ProjectService().create_project(
            topic_id=topic_id,
            title=title,
            context=_context_text(profile, title),
            niche="education",
            language=language,
            style="documentary",
        )
    topic_root = DATA_DIR / topic_id
    (topic_root / "facts.yaml").write_text(
        "- id: fixture-source\n  note: Deterministic Step 23 QA evidence.\n",
        encoding="utf-8",
    )
    if profile == "old":
        return
    if profile == "research-heavy":
        return
    _create_approved_artifacts(
        topic_id,
        profile=profile,
        title=title,
        language=language,
        output_dir=OUTPUT_DIR,
    )


def _create_approved_artifacts(
    topic_id: str,
    *,
    profile: str,
    title: str,
    language: str,
    output_dir: Path,
) -> None:
    from core.application.artifacts.approval_service import ApprovalService
    from core.application.artifacts.revision_service import ArtifactRevisionService
    from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
    from core.domain.quality import ArtifactFactCheckReport, ValidationReport
    from core.infrastructure.storage.approval_store import ApprovalStore
    from core.infrastructure.storage.draft_store import DraftStore
    from core.infrastructure.storage.quality_report_store import QualityReportStore
    from core.infrastructure.storage.revision_store import RevisionStore

    ids = _Ids(profile)
    revisions_store = RevisionStore(output_dir)
    revisions = ArtifactRevisionService(
        revisions_store,
        clock=lambda: FIXTURE_TIME,
        id_factory=ids.revision,
    )
    approvals = ApprovalService(
        ApprovalStore(output_dir),
        revisions_store,
        DraftStore(output_dir),
        revision_service=revisions,
        clock=lambda: FIXTURE_TIME,
    )
    count = (
        36
        if profile == "scale"
        else 4
        if profile == "minimal"
        else 6
        if profile == "partial"
        else 12
    )
    claims = _claims(profile, count, language)
    scenes = _scenes(topic_id, claims, profile)
    outline = {
        "topic": topic_id,
        "title": title,
        "language": language,
        "target_duration_sec": 480,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": title,
                "purpose": "Present the verified fixture evidence.",
                "key_points": [item["text"] for item in claims[:4]],
                "estimated_duration_sec": 480,
            }
        ],
        "story_plan": None,
    }
    outline_revision = revisions.create_generated_revision(
        topic_id, ArtifactRef(ArtifactKind.OUTLINE), outline
    )
    approvals.approve_revision(
        topic_id, ArtifactRef(ArtifactKind.OUTLINE), outline_revision.revision_id
    )
    plan_revision = revisions.create_generated_revision(
        topic_id,
        ArtifactRef(ArtifactKind.SCENE_PLAN),
        {"topic": topic_id, "scenes": scenes},
    )
    approvals.approve_revision(
        topic_id, ArtifactRef(ArtifactKind.SCENE_PLAN), plan_revision.revision_id
    )
    for scene in scenes:
        scene_ref = ArtifactRef(ArtifactKind.SCENE, scene["id"])
        scene_revision = revisions.create_generated_revision(topic_id, scene_ref, scene)
        approvals.approve_revision(topic_id, scene_ref, scene_revision.revision_id)
        narration = " ".join(
            item["text"]
            for item in claims
            if item["id"] in scene["fact_claim_ids"]
        )
        script_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene["id"])
        script_revision = revisions.create_generated_revision(
            topic_id,
            script_ref,
            {
                "id": scene["id"],
                "title": scene["title"],
                "narration": narration,
                "word_count": len(narration.split()),
                "estimated_duration_sec": max(10, len(narration.split()) // 2),
                "status": "generated",
            },
        )
        approvals.approve_revision(topic_id, script_ref, script_revision.revision_id)
    final_text = "\n\n".join(item["text"] for item in claims)
    final_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    final_revision = revisions.create_generated_revision(
        topic_id, final_ref, final_text
    )
    approvals.approve_revision(topic_id, final_ref, final_revision.revision_id)

    reports = QualityReportStore(output_dir)
    reports.save_validation(
        ValidationReport(
            report_id=f"validation_step23_{profile.replace('-', '_')}",
            topic_id=topic_id,
            artifact_ref=final_ref,
            revision_id=final_revision.revision_id,
            content_sha256=final_revision.content_sha256,
            validator_version="step23-fixture-validator/1",
            created_at=FIXTURE_TIMESTAMP,
            status="passed",
            metrics={"char_count": len(final_text), "word_count": len(final_text.split())},
        )
    )
    results = []
    for item in claims:
        results.append(
            {
                "claim_id": item["id"],
                "claim": item["text"],
                "verdict": "supported",
                "support_type": "exact_fixture_evidence",
                "matcher_version": "step23-fixture/1",
                "evidence": [
                    {
                        "source_id": "fixture-source",
                        "snippet": item["text"],
                    }
                ],
            }
        )
    reports.save_fact_check(
        ArtifactFactCheckReport(
            report_id=f"fact_step23_{profile.replace('-', '_')}",
            topic_id=topic_id,
            artifact_ref=final_ref,
            revision_id=final_revision.revision_id,
            content_sha256=final_revision.content_sha256,
            validator_version="step23-fixture-fact-check/1",
            created_at=FIXTURE_TIMESTAMP,
            status="passed",
            metrics={
                "claims_checked": len(claims),
                "supported": len(claims),
                "contradicted": 0,
                "insufficient": 0,
                "not_checkable": 0,
            },
            details={"claims": claims, "results": results},
        )
    )
    visual_count = 0 if profile == "minimal" else 1 if profile == "partial" else 3
    if visual_count:
        _create_visuals(topic_id, scenes[:visual_count], profile, ids)


def _create_visuals(
    topic_id: str,
    scenes: list[dict[str, object]],
    profile: str,
    ids: _Ids,
) -> None:
    from PIL import Image, ImageDraw

    from core.application.visuals import VisualWorkflowService

    service = VisualWorkflowService(
        clock=lambda: FIXTURE_TIME,
        id_factory=ids.visual,
    )
    dimensions = [(2100, 1500), (1200, 1800), (1800, 900)]
    for index, scene in enumerate(scenes):
        width, height = dimensions[index % len(dimensions)]
        image = Image.new("RGB", (width, height), (44 + index * 35, 85, 130))
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 40, width - 40, height - 40), outline=(235, 220, 170), width=18)
        draw.text((90, 90), f"Step 23 fixture visual {index + 1}", fill="white")
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        imported = service.import_scene_asset(
            topic_id,
            str(scene["id"]),
            "primary",
            filename=f"step23_{profile}_{index + 1}.png",
            content=stream.getvalue(),
            source_type="manual",
            provider="manual",
            model="fixture",
            license_metadata={
                "license_name": "Step 23 deterministic fixture",
                "usage_notes": "Synthetic image created locally for QA.",
                "commercial_use_allowed": True,
            },
        )
        service.approve(
            topic_id,
            str(scene["id"]),
            "primary",
            imported["asset"]["asset_revision_id"],
            approved_by="step23-fixture",
        )


def _claims(profile: str, count: int, language: str) -> list[dict[str, object]]:
    values: list[dict[str, object]] = []
    for index in range(count):
        year = 1812 + index
        if language == "ru":
            text = (
                f"\u0412 {year} \u0433\u043e\u0434\u0443 \u044d\u0442\u0430\u043f {index + 1} \u0431\u044b\u043b \u0437\u0430\u0444\u0438\u043a\u0441\u0438\u0440\u043e\u0432\u0430\u043d "
                "\u0432 \u043f\u0440\u043e\u0432\u0435\u0440\u0435\u043d\u043d\u043e\u043c \u0443\u0447\u0435\u0431\u043d\u043e\u043c \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u0435 \u00ab\u0411\u043e\u0440\u043e\u0434\u0438\u043d\u0441\u043a\u043e\u0435 \u0441\u0440\u0430\u0436\u0435\u043d\u0438\u0435\u00bb."
            )
        else:
            text = (
                f"In {year}, documented stage {index + 1} was recorded in the "
                "approved Step 23 educational evidence."
            )
        if profile == "messy" and index in {1, 2}:
            text = (
                "\u0412 \u0438\u044e\u043d\u0435 1812 \u0433\u043e\u0434\u0430 \u0430\u0440\u043c\u0438\u044f \u041d\u0430\u043f\u043e\u043b\u0435\u043e\u043d\u0430 \u043d\u0430\u0447\u0430\u043b\u0430 \u0434\u0432\u0438\u0436\u0435\u043d\u0438\u0435 \u0432 \u0420\u043e\u0441\u0441\u0438\u044e."
                if index == 1
                else "\u0410\u0440\u043c\u0438\u044f \u041d\u0430\u043f\u043e\u043b\u0435\u043e\u043d\u0430 \u0432\u0441\u0442\u0443\u043f\u0438\u043b\u0430 \u0432 \u0420\u043e\u0441\u0441\u0438\u044e \u0432 \u0438\u044e\u043d\u0435 1812 \u0433\u043e\u0434\u0430."
            )
        values.append(
            {
                "id": f"claim_{index + 1:03d}",
                "text": text,
                "language": language,
                "detected_dates": [str(year)] if index < min(8, count) else [],
                "detected_entities": ["Napoleon"] if index < 4 else [],
            }
        )
    return values


def _scenes(
    topic_id: str,
    claims: list[dict[str, object]],
    profile: str,
) -> list[dict[str, object]]:
    del topic_id
    scenes: list[dict[str, object]] = []
    for index in range(min(8, max(2, len(claims)))):
        selected = claims[index::8] or claims[index : index + 1]
        title = f"Evidence scene {index + 1}"
        if profile == "messy" and index == 0:
            title = "\u041e\u0447\u0435\u043d\u044c \u0434\u043b\u0438\u043d\u043d\u043e\u0435 \u043d\u0430\u0437\u0432\u0430\u043d\u0438\u0435 \u0441\u0446\u0435\u043d\u044b \u0441 \u043a\u0430\u0432\u044b\u0447\u043a\u0430\u043c\u0438, \u043d\u043e\u043c\u0435\u0440\u043e\u043c \u2116 12 \u0438 20 \u00b0C"
        scenes.append(
            {
                "id": f"scene_{index + 1:03d}",
                "section_id": "section_001",
                "order": index + 1,
                "title": title,
                "narration_goal": "Present traceable evidence.",
                "narration": "",
                "duration_sec_estimate": 45,
                "visual_summary": "A deterministic educational evidence panel.",
                "mood": "calm",
                "image_count": 1,
                "fact_claim_ids": [str(item["id"]) for item in selected],
                "status": "planned",
                "beats": [],
            }
        )
    return scenes


def _identity(profile: str) -> tuple[str, str]:
    if profile == "messy":
        return (
            "\u041d\u0430\u043f\u043e\u043b\u0435\u043e\u043d: \u043a\u0430\u043c\u043f\u0430\u043d\u0438\u044f 1812\u20131814 \u2014 \u00ab\u0411\u043e\u0440\u043e\u0434\u0438\u043d\u0441\u043a\u043e\u0435 \u0441\u0440\u0430\u0436\u0435\u043d\u0438\u0435\u00bb \u2116 12",
            "ru",
        )
    names = {
        "healthy": "Museum History: The Documented 1812 Campaign",
        "partial": "Partial Visual History Project",
        "research-heavy": "Research Archive Without a Finished Script",
        "old": "Pre-Step-22 Archived Research Project",
        "stale": "Upstream Change Demonstration Project",
        "minimal": "Minimal Evidence Project",
        "scale": "Large Repurpose Performance Project",
    }
    return names[profile], "en"


def _context_text(profile: str, title: str) -> str:
    return (
        f"{title}\n\n"
        f"Deterministic {profile} project created for Step 23 hostile QA. "
        "It contains no personal data and makes no real historical claim."
    )


def _registered_topics(path: Path) -> set[str]:
    import yaml

    if not path.is_file():
        return set()
    value = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return set(value) if isinstance(value, dict) else set()


if __name__ == "__main__":
    raise SystemExit(main())
