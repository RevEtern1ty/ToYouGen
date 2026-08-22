from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from core.application.repurpose.ids import new_repurpose_id
from core.application.visuals import VisualWorkflowService
from core.application.workspace import TopicWorkspaceService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.quality import ArtifactFactCheckReport
from core.domain.repurpose import (
    KnowledgeCatalogRevision,
    KnowledgeItem,
    KnowledgeType,
    OriginType,
    VerificationStatus,
    canonical_sha256,
)
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.quality_report_store import QualityReportStore
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


KNOWLEDGE_EXTRACTOR_VERSION = "repurpose-deterministic/1"
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)


class KnowledgeExtractor:
    """Derive traceable reusable knowledge without claiming semantic certainty."""

    def __init__(
        self,
        *,
        workspace_service: TopicWorkspaceService | None = None,
        visual_service: VisualWorkflowService | None = None,
        quality_store: QualityReportStore | None = None,
        store: RepurposeStore | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self.workspace = workspace_service or TopicWorkspaceService()
        self.visuals = visual_service or VisualWorkflowService(
            workspace_service=self.workspace
        )
        self.quality_store = quality_store or QualityReportStore(
            self.workspace.output_dir
        )
        self.store = store or RepurposeStore(output_dir=self.workspace.output_dir)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory

    def analyze(self, topic_id: str) -> KnowledgeCatalogRevision:
        log(f"[REPURPOSE] knowledge analysis started | Topic={topic_id}")
        context = self.current_context(topic_id)
        workspace = context["workspace"]
        final_summary = workspace["final_script"]["summary"]
        approved_revision_id = final_summary.get("approved_revision_id")
        approved_content_sha256 = final_summary.get("approved_content_sha256")
        report = context["fact_report"]
        visual_by_scene = context["visual_by_scene"]
        visual_bindings = context["visual_bindings"]
        scene_by_claim = _scene_claim_index(workspace)
        language = _project_language(workspace)
        created_at = _timestamp(self._clock())
        previous = self._optional_current(topic_id)
        previous_by_origin = {
            item.origin_hash: item for item in previous.items
        } if previous else {}

        items: list[KnowledgeItem] = []
        if report is not None:
            claims = {
                str(item.get("id")): item
                for item in report.details.get("claims", [])
                if isinstance(item, dict) and isinstance(item.get("id"), str)
            }
            for result in report.details.get("results", []):
                if not isinstance(result, dict):
                    continue
                claim_id = str(result.get("claim_id") or "")
                claim = claims.get(claim_id, {})
                claim_text = str(result.get("claim") or claim.get("text") or "").strip()
                if not claim_text:
                    continue
                claim_language = _normalized_language(
                    claim.get("language") or language
                )
                verified = result.get("verdict") == "supported"
                source_refs = _source_refs(result)
                scene_refs = tuple(sorted(scene_by_claim.get(claim_id, ())))
                visual_refs = tuple(
                    visual_by_scene[scene_id]["asset_revision_id"]
                    for scene_id in scene_refs
                    if scene_id in visual_by_scene
                )
                base_metadata = {
                    "fact_report_id": report.report_id,
                    "fact_report_revision_id": report.revision_id,
                    "verdict": result.get("verdict"),
                    "support_type": result.get("support_type"),
                    "matcher_version": result.get("matcher_version"),
                }
                fact = self._item(
                    KnowledgeType.FACT,
                    title=_short_title(claim_text),
                    body=claim_text,
                    short_body=_short_body(claim_text),
                    language=claim_language,
                    source_refs=source_refs,
                    claim_refs=(claim_id,) if claim_id else (),
                    scene_refs=scene_refs,
                    script_revision=approved_revision_id,
                    visual_refs=visual_refs,
                    verification=(
                        VerificationStatus.VERIFIED
                        if verified
                        else VerificationStatus.NEEDS_REVIEW
                    ),
                    evidence_strength=(
                        str(result.get("support_type") or "supported")
                        if verified
                        else None
                    ),
                    metadata=base_metadata,
                    created_at=created_at,
                    previous_by_origin=previous_by_origin,
                )
                items.append(fact)
                dates = claim.get("detected_dates", [])
                if isinstance(dates, list):
                    for date_label in _unique_strings(dates):
                        items.append(
                            self._item(
                                KnowledgeType.EVENT,
                                title=_short_title(claim_text),
                                body=claim_text,
                                short_body=_short_body(claim_text),
                                language=claim_language,
                                source_refs=source_refs,
                                claim_refs=(claim_id,) if claim_id else (),
                                scene_refs=scene_refs,
                                script_revision=approved_revision_id,
                                visual_refs=visual_refs,
                                verification=(
                                    VerificationStatus.VERIFIED
                                    if verified
                                    else VerificationStatus.NEEDS_REVIEW
                                ),
                                evidence_strength=(
                                    str(result.get("support_type") or "supported")
                                    if verified
                                    else None
                                ),
                                date_label=date_label,
                                metadata={**base_metadata, "date_extraction": "deterministic"},
                                created_at=created_at,
                                previous_by_origin=previous_by_origin,
                            )
                        )
                if verified:
                    items.append(
                        self._item(
                            KnowledgeType.QUESTION,
                            title=_question_title(claim_text, claim_language),
                            body=_question_body(claim_language),
                            short_body=_question_body(claim_language),
                            language=claim_language,
                            source_refs=source_refs,
                            claim_refs=(claim_id,) if claim_id else (),
                            scene_refs=scene_refs,
                            script_revision=approved_revision_id,
                            visual_refs=visual_refs,
                            verification=VerificationStatus.VERIFIED,
                            evidence_strength=str(
                                result.get("support_type") or "supported"
                            ),
                            answer=claim_text,
                            metadata={
                                **base_metadata,
                                "answer_origin": "verified_fact",
                            },
                            created_at=created_at,
                            previous_by_origin=previous_by_origin,
                        )
                    )
            items.extend(
                self._entity_candidates(
                    report,
                    claims,
                    language=language,
                    script_revision=approved_revision_id,
                    created_at=created_at,
                    previous_by_origin=previous_by_origin,
                )
            )
        items.extend(
            self._concept_candidates(
                workspace,
                language=language,
                script_revision=approved_revision_id,
                created_at=created_at,
                previous_by_origin=previous_by_origin,
            )
        )
        items = _deduplicate_items(items)
        parent_id = previous.revision_id if previous else None
        bindings = _upstream_bindings(
            final_summary,
            report,
            visual_bindings,
            workspace,
        )
        content_sha256 = canonical_sha256([item.to_dict() for item in items])
        if (
            previous is not None
            and previous.content_sha256 == content_sha256
            and previous.upstream_bindings == bindings
        ):
            log(
                "[REPURPOSE] knowledge analysis completed without changes | "
                f"Topic={topic_id} | Revision={previous.revision_id}"
            )
            return previous
        revision_id = self._new_id("knowledge")
        catalog = KnowledgeCatalogRevision(
            revision_id=revision_id,
            topic_id=topic_id,
            parent_revision_id=parent_id,
            created_at=created_at,
            extractor_version=KNOWLEDGE_EXTRACTOR_VERSION,
            upstream_bindings=bindings,
            items=tuple(items),
            content_sha256=content_sha256,
        )
        self.store.save_catalog(catalog)
        counts = Counter(item.type.value for item in catalog.items)
        log(
            "[REPURPOSE] knowledge analysis completed | "
            f"Topic={topic_id} | Items={len(items)} | "
            f"Facts={counts.get('fact', 0)} | Events={counts.get('event', 0)}"
        )
        return catalog

    def current_context(self, topic_id: str) -> dict[str, Any]:
        workspace = self.workspace.get_workspace(topic_id).to_dict()
        final_summary = workspace["final_script"]["summary"]
        report = self._current_fact_report(
            topic_id,
            final_summary.get("approved_revision_id"),
            final_summary.get("approved_content_sha256"),
        )
        visual_workspace = self.visuals.get_workspace(topic_id)
        visual_by_scene, visual_bindings = _approved_visuals(visual_workspace)
        return {
            "workspace": workspace,
            "fact_report": report,
            "visual_workspace": visual_workspace,
            "visual_by_scene": visual_by_scene,
            "visual_bindings": visual_bindings,
            "upstream_bindings": _upstream_bindings(
                final_summary,
                report,
                visual_bindings,
                workspace,
            ),
        }

    def _current_fact_report(
        self,
        topic_id: str,
        revision_id: Any,
        content_sha256: Any,
    ) -> ArtifactFactCheckReport | None:
        if not isinstance(revision_id, str) or not isinstance(content_sha256, str):
            return None
        reports = self.quality_store.list_fact_checks(
            topic_id,
            ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        )
        matches = [
            report
            for report in reports
            if report.revision_id == revision_id
            and report.content_sha256 == content_sha256
        ]
        return matches[-1] if matches else None

    def _entity_candidates(
        self,
        report: ArtifactFactCheckReport,
        claims: Mapping[str, dict[str, Any]],
        *,
        language: str,
        script_revision: str | None,
        created_at: str,
        previous_by_origin: Mapping[str, KnowledgeItem],
    ) -> list[KnowledgeItem]:
        occurrences: dict[str, list[str]] = {}
        bodies: dict[str, str] = {}
        for claim_id, claim in claims.items():
            entities = claim.get("detected_entities", [])
            if not isinstance(entities, list):
                continue
            for entity in _unique_strings(entities):
                occurrences.setdefault(entity, []).append(claim_id)
                bodies.setdefault(entity, str(claim.get("text") or entity))
        items: list[KnowledgeItem] = []
        for entity, claim_ids in sorted(occurrences.items()):
            if len(claim_ids) < 2:
                continue
            items.append(
                self._item(
                    KnowledgeType.PERSON,
                    title=entity,
                    body=bodies[entity],
                    short_body=_short_body(bodies[entity]),
                    language=language,
                    source_refs=(),
                    claim_refs=tuple(sorted(claim_ids)),
                    scene_refs=(),
                    script_revision=script_revision,
                    visual_refs=(),
                    verification=VerificationStatus.NEEDS_REVIEW,
                    evidence_strength=None,
                    metadata={
                        "candidate_classification": "person_or_place",
                        "fact_report_id": report.report_id,
                        "occurrence_count": len(claim_ids),
                    },
                    created_at=created_at,
                    previous_by_origin=previous_by_origin,
                )
            )
        return items

    def _concept_candidates(
        self,
        workspace: Mapping[str, Any],
        *,
        language: str,
        script_revision: str | None,
        created_at: str,
        previous_by_origin: Mapping[str, KnowledgeItem],
    ) -> list[KnowledgeItem]:
        outline = workspace.get("outline", {}).get("outline")
        if not isinstance(outline, dict):
            return []
        items: list[KnowledgeItem] = []
        for section in outline.get("sections", []):
            if not isinstance(section, dict):
                continue
            title = str(section.get("title") or "").strip()
            points = section.get("key_points", [])
            if not title or not isinstance(points, list):
                continue
            body = "; ".join(_unique_strings(points)).strip() or str(
                section.get("purpose") or title
            )
            items.append(
                self._item(
                    KnowledgeType.CONCEPT,
                    title=title,
                    body=body,
                    short_body=_short_body(body),
                    language=language,
                    source_refs=(),
                    claim_refs=(),
                    scene_refs=(),
                    script_revision=script_revision,
                    visual_refs=(),
                    verification=VerificationStatus.NEEDS_REVIEW,
                    evidence_strength=None,
                    metadata={
                        "outline_section_id": section.get("id"),
                        "candidate_extractor": "outline_section",
                    },
                    created_at=created_at,
                    previous_by_origin=previous_by_origin,
                )
            )
        return items

    def _item(
        self,
        item_type: KnowledgeType,
        *,
        title: str,
        body: str,
        short_body: str,
        language: str,
        source_refs: tuple[str, ...],
        claim_refs: tuple[str, ...],
        scene_refs: tuple[str, ...],
        script_revision: str | None,
        visual_refs: tuple[str, ...],
        verification: VerificationStatus,
        evidence_strength: str | None,
        metadata: dict[str, Any],
        created_at: str,
        previous_by_origin: Mapping[str, KnowledgeItem],
        answer: str | None = None,
        date_label: str | None = None,
    ) -> KnowledgeItem:
        origin_payload = {
            "type": item_type.value,
            "body": body,
            "answer": answer,
            "date_label": date_label,
            "source_refs": list(source_refs),
            "claim_refs": list(claim_refs),
            "script_revision": script_revision,
        }
        origin_hash = canonical_sha256(origin_payload)
        previous = previous_by_origin.get(origin_hash)
        knowledge_id = (
            previous.knowledge_id
            if previous is not None
            else f"kn_{origin_hash[:20]}"
        )
        retained_status = (
            previous.verification_status
            if previous is not None
            and previous.verification_status
            in {VerificationStatus.OVERRIDDEN, VerificationStatus.REJECTED}
            else verification
        )
        approval_status = (
            previous.approval_status
            if previous is not None
            else (
                "approved"
                if retained_status == VerificationStatus.VERIFIED
                else "needs_review"
            )
        )
        return KnowledgeItem(
            knowledge_id=knowledge_id,
            type=item_type,
            title=title,
            body=body,
            short_body=short_body,
            language=language or "und",
            origin=OriginType.DETERMINISTIC,
            source_refs=source_refs,
            claim_refs=claim_refs,
            scene_refs=scene_refs,
            script_revision=script_revision,
            visual_refs=visual_refs,
            verification_status=retained_status,
            evidence_strength=evidence_strength,
            approval_status=approval_status,
            created_at=(previous.created_at if previous else created_at),
            updated_at=(previous.updated_at if previous else created_at),
            origin_hash=origin_hash,
            stale=False,
            answer=answer,
            date_label=date_label,
            metadata=metadata,
        )

    def _optional_current(self, topic_id: str) -> KnowledgeCatalogRevision | None:
        try:
            return self.store.load_current_catalog(topic_id)
        except FileNotFoundError:
            return None

    def _new_id(self, prefix: str) -> str:
        if self._id_factory:
            return self._id_factory(prefix)
        return new_repurpose_id(prefix)


def knowledge_summary(
    catalog: KnowledgeCatalogRevision,
    *,
    reusable_visual_count: int,
    approved_script: bool,
    stale: bool,
) -> dict[str, Any]:
    counts = Counter(item.type.value for item in catalog.items)
    verified = Counter(
        item.type.value
        for item in catalog.items
        if item.verification_status
        in {VerificationStatus.VERIFIED, VerificationStatus.OVERRIDDEN}
        and item.approval_status != "rejected"
    )
    return {
        "revision_id": catalog.revision_id,
        "created_at": catalog.created_at,
        "extractor_version": catalog.extractor_version,
        "stale": stale,
        "total": len(catalog.items),
        "counts": dict(sorted(counts.items())),
        "verified_counts": dict(sorted(verified.items())),
        "verified_facts": verified.get("fact", 0),
        "dated_events": verified.get("event", 0),
        "people": counts.get("person", 0),
        "places": counts.get("place", 0),
        "concepts": counts.get("concept", 0),
        "questions": verified.get("question", 0),
        "reusable_visuals": reusable_visual_count,
        "approved_script": approved_script,
        "derivation": {
            "verified_facts": "supported current fact-check results",
            "dated_events": "date-bearing supported fact-check claims",
            "people": "repeated named-entity candidates requiring review",
            "concepts": "outline-section candidates requiring review",
            "questions": "deterministic questions with answers bound to verified facts",
            "reusable_visuals": "current approved non-stale project visual revisions",
        },
    }


def _upstream_bindings(
    final_summary: Mapping[str, Any],
    report: ArtifactFactCheckReport | None,
    visual_bindings: Mapping[str, str],
    workspace: Mapping[str, Any],
) -> dict[str, str]:
    values: dict[str, str] = {}
    for key, raw in (
        ("final_script_revision", final_summary.get("approved_revision_id")),
        ("final_script_sha256", final_summary.get("approved_content_sha256")),
        ("scene_plan_sha256", workspace.get("scenes", {}).get("scene_plan_content_sha256")),
    ):
        if isinstance(raw, str) and raw:
            values[key] = raw
    if report is not None:
        values["fact_report_id"] = report.report_id
        values["fact_report_sha256"] = canonical_sha256(report.to_dict())
    values.update(visual_bindings)
    return dict(sorted(values.items()))


def _approved_visuals(
    workspace: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    by_scene: dict[str, dict[str, Any]] = {}
    bindings: dict[str, str] = {}
    for scene in workspace.get("scenes", []):
        if not isinstance(scene, dict):
            continue
        scene_id = scene.get("scene_id")
        if not isinstance(scene_id, str):
            continue
        for slot_kind, slot in scene.get("slots", {}).items():
            if not isinstance(slot, dict) or not slot.get("coverage_ready"):
                continue
            selection = slot.get("selection", {})
            approved_id = selection.get("approved_revision_id")
            if not isinstance(approved_id, str):
                continue
            revision = next(
                (
                    item
                    for item in selection.get("revisions", [])
                    if isinstance(item, dict)
                    and item.get("asset_revision_id") == approved_id
                ),
                None,
            )
            if revision is None:
                continue
            if slot_kind == "primary" or scene_id not in by_scene:
                by_scene[scene_id] = revision
            bindings[f"visual:{approved_id}"] = str(revision.get("content_sha256") or approved_id)
    return by_scene, bindings


def reusable_visuals(workspace: Mapping[str, Any]) -> list[dict[str, Any]]:
    visuals, _ = _approved_visuals(workspace)
    return [dict(value) for _, value in sorted(visuals.items())]


def _scene_claim_index(workspace: Mapping[str, Any]) -> dict[str, set[str]]:
    index: dict[str, set[str]] = {}
    for item in workspace.get("scenes", {}).get("scenes", []):
        if not isinstance(item, dict):
            continue
        scene_id = item.get("scene_id")
        scene = item.get("scene")
        if not isinstance(scene_id, str) or not isinstance(scene, dict):
            continue
        for claim_id in scene.get("fact_claim_ids", []):
            if isinstance(claim_id, str):
                index.setdefault(claim_id, set()).add(scene_id)
    return index


def _source_refs(result: Mapping[str, Any]) -> tuple[str, ...]:
    values: list[str] = []
    for evidence in result.get("evidence", []):
        if isinstance(evidence, dict) and isinstance(evidence.get("source_id"), str):
            values.append(evidence["source_id"])
    return tuple(sorted(set(values)))


def _project_language(workspace: Mapping[str, Any]) -> str:
    metadata = workspace.get("topic_metadata", {})
    return _normalized_language(metadata.get("language") or "und")


def _normalized_language(value: Any) -> str:
    raw = str(value).strip() or "und"
    return {
        "english": "en",
        "russian": "ru",
        "ukrainian": "uk",
    }.get(raw.casefold(), raw)


def _short_title(value: str) -> str:
    compact = " ".join(value.split())
    words = compact.split()
    if len(words) <= 10 and len(compact) <= 90:
        return compact
    return " ".join(words[:10]).rstrip(".,;:") + "..."


def _short_body(value: str, limit: int = 240) -> str:
    compact = " ".join(value.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rsplit(" ", 1)[0].rstrip(".,;:") + "..."


def _question_title(fact: str, language: str) -> str:
    title = _short_title(fact)
    normalized = language.casefold()
    if normalized.startswith("ru"):
        return f"\u041a\u0430\u043a\u043e\u0439 \u0444\u0430\u043a\u0442 \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0430\u0435\u0442\u0441\u044f \u043e: {title}"
    if normalized.startswith("uk"):
        return f"\u042f\u043a\u0438\u0439 \u0444\u0430\u043a\u0442 \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043e \u0449\u043e\u0434\u043e: {title}"
    return f"What fact is supported about: {title}"


def _question_body(language: str) -> str:
    normalized = language.casefold()
    if normalized.startswith("ru"):
        return "\u0417\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0443\u0442\u0432\u0435\u0440\u0436\u0434\u0435\u043d\u0438\u0435, \u043f\u043e\u0434\u0442\u0432\u0435\u0440\u0436\u0434\u0451\u043d\u043d\u043e\u0435 \u043c\u0430\u0442\u0435\u0440\u0438\u0430\u043b\u0430\u043c\u0438 \u043f\u0440\u043e\u0435\u043a\u0442\u0430."
    if normalized.startswith("uk"):
        return "\u0417\u0430\u043f\u0438\u0448\u0456\u0442\u044c \u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u043d\u044f, \u043f\u0456\u0434\u0442\u0432\u0435\u0440\u0434\u0436\u0435\u043d\u0435 \u043c\u0430\u0442\u0435\u0440\u0456\u0430\u043b\u0430\u043c\u0438 \u043f\u0440\u043e\u0454\u043a\u0442\u0443."
    return "Write the supported statement from the project evidence."


def _unique_strings(value: list[Any]) -> list[str]:
    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip() and item not in result:
            result.append(item.strip())
    return result


def _deduplicate_items(items: list[KnowledgeItem]) -> list[KnowledgeItem]:
    unique: dict[str, KnowledgeItem] = {}
    for item in items:
        unique.setdefault(item.knowledge_id, item)
    return sorted(unique.values(), key=lambda item: item.type.value)


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
