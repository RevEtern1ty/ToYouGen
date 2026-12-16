"""Track extracted knowledge and detect changes in its source revisions."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import re
from typing import Any, Callable

from core.application.repurpose.knowledge_extractor import KnowledgeExtractor
from core.application.repurpose.ids import new_repurpose_id
from core.domain.repurpose import (
    KnowledgeCatalogRevision,
    KnowledgeItem,
    KnowledgeType,
    OriginType,
    VerificationStatus,
    canonical_sha256,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


class KnowledgeService:
    def __init__(
        self,
        *,
        extractor: KnowledgeExtractor | None = None,
        store: RepurposeStore | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self.extractor = extractor or KnowledgeExtractor(store=store)
        self.store = store or self.extractor.store
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory

    def list_items(
        self,
        topic_id: str,
        *,
        item_type: str | None = None,
        review_state: str | None = None,
        query: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        catalog = self.store.load_current_catalog(topic_id)
        stale = self.catalog_is_stale(topic_id, catalog)
        items = list(catalog.items)
        if item_type:
            expected = KnowledgeType(item_type)
            items = [item for item in items if item.type == expected]
        if review_state:
            items = [item for item in items if item.approval_status == review_state]
        if query:
            normalized_query = " ".join(query.casefold().split())
            if len(normalized_query) > 160:
                raise ValidationError("knowledge query must be at most 160 characters")
            items = [
                item
                for item in items
                if normalized_query
                in " ".join(
                    (
                        item.title,
                        item.body,
                        item.answer or "",
                        item.date_label or "",
                    )
                ).casefold()
            ]
        duplicates = _near_duplicates(catalog.items)
        total = len(items)
        page = items[offset : offset + limit]
        return {
            "schema_version": 1,
            "catalog_revision_id": catalog.revision_id,
            "catalog_stale": stale,
            "offset": offset,
            "limit": limit,
            "total": total,
            "items": [
                {
                    **item.to_dict(),
                    "stale": stale or item.stale,
                    **duplicates.get(item.knowledge_id, {}),
                }
                for item in page
            ],
        }

    def review_item(
        self,
        topic_id: str,
        knowledge_id: str,
        *,
        expected_catalog_revision_id: str,
        decision: str,
        title: str | None = None,
        body: str | None = None,
        short_body: str | None = None,
    ) -> KnowledgeCatalogRevision:
        catalog = self.store.load_current_catalog(topic_id)
        if catalog.revision_id != expected_catalog_revision_id:
            from core.domain.artifacts.errors import ArtifactConflictError

            raise ArtifactConflictError("knowledge catalog changed since it was loaded")
        if decision not in {"approve", "override", "reject", "needs_review"}:
            raise ValidationError("knowledge review decision is invalid")
        updated_at = _timestamp(self._clock())
        found = False
        items: list[KnowledgeItem] = []
        for item in catalog.items:
            if item.knowledge_id != knowledge_id:
                items.append(item)
                continue
            found = True
            verification = {
                "approve": (
                    VerificationStatus.VERIFIED
                    if item.verification_status == VerificationStatus.VERIFIED
                    else VerificationStatus.OVERRIDDEN
                ),
                "override": VerificationStatus.OVERRIDDEN,
                "reject": VerificationStatus.REJECTED,
                "needs_review": VerificationStatus.NEEDS_REVIEW,
            }[decision]
            approval = {
                "approve": "approved",
                "override": "approved",
                "reject": "rejected",
                "needs_review": "needs_review",
            }[decision]
            edited = any(value is not None for value in (title, body, short_body))
            items.append(
                replace(
                    item,
                    title=_edited_text(title, item.title, "title"),
                    body=_edited_text(body, item.body, "body"),
                    short_body=_edited_text(short_body, item.short_body, "short_body"),
                    verification_status=verification,
                    approval_status=approval,
                    origin=(OriginType.HUMAN_EDITED if edited else item.origin),
                    updated_at=updated_at,
                    metadata={
                        **item.metadata,
                        "review_decision": decision,
                        "reviewed_at": updated_at,
                        "explicit_factual_override": decision == "override",
                    },
                )
            )
        if not found:
            raise ValidationError(f"knowledge item not found: {knowledge_id}")
        return self._publish_catalog(catalog, items, updated_at)

    def add_manual_item(
        self,
        topic_id: str,
        *,
        expected_catalog_revision_id: str,
        item_type: str,
        title: str,
        body: str,
        short_body: str,
        language: str,
        answer: str | None = None,
        date_label: str | None = None,
    ) -> KnowledgeCatalogRevision:
        expected_type = KnowledgeType(item_type)
        if expected_type == KnowledgeType.QUESTION and not (
            isinstance(answer, str) and answer.strip()
        ):
            raise ValidationError("manual question requires an explicit answer")
        if expected_type in {KnowledgeType.EVENT, KnowledgeType.PERIOD} and not (
            isinstance(date_label, str) and date_label.strip()
        ):
            raise ValidationError("manual event or period requires a date label")
        catalog = self.store.load_current_catalog(topic_id)
        if catalog.revision_id != expected_catalog_revision_id:
            from core.domain.artifacts.errors import ArtifactConflictError

            raise ArtifactConflictError("knowledge catalog changed since it was loaded")
        now = _timestamp(self._clock())
        origin_hash = canonical_sha256(
            {
                "manual": True,
                "type": item_type,
                "title": title,
                "body": body,
                "answer": answer,
                "date_label": date_label,
                "nonce": self._new_id("manual"),
            }
        )
        item = KnowledgeItem(
            knowledge_id=f"kn_{origin_hash[:20]}",
            type=expected_type,
            title=title,
            body=body,
            short_body=short_body,
            language=language,
            origin=OriginType.MANUAL_IMPORT,
            source_refs=(),
            claim_refs=(),
            scene_refs=(),
            script_revision=None,
            visual_refs=(),
            verification_status=VerificationStatus.NEEDS_REVIEW,
            evidence_strength=None,
            approval_status="needs_review",
            created_at=now,
            updated_at=now,
            origin_hash=origin_hash,
            answer=answer,
            date_label=date_label,
            metadata={"manual": True},
        )
        return self._publish_catalog(catalog, [*catalog.items, item], now)

    def catalog_is_stale(
        self,
        topic_id: str,
        catalog: KnowledgeCatalogRevision | None = None,
    ) -> bool:
        catalog = catalog or self.store.load_current_catalog(topic_id)
        current = self.extractor.current_context(topic_id)["upstream_bindings"]
        return catalog.upstream_bindings != current

    def _publish_catalog(
        self,
        current: KnowledgeCatalogRevision,
        items: list[KnowledgeItem],
        created_at: str,
    ) -> KnowledgeCatalogRevision:
        revision = KnowledgeCatalogRevision(
            revision_id=self._new_id("knowledge"),
            topic_id=current.topic_id,
            parent_revision_id=current.revision_id,
            created_at=created_at,
            extractor_version=current.extractor_version,
            upstream_bindings=dict(current.upstream_bindings),
            items=tuple(items),
            content_sha256=canonical_sha256([item.to_dict() for item in items]),
        )
        self.store.save_catalog(revision)
        return revision

    def _new_id(self, prefix: str) -> str:
        if self._id_factory:
            return self._id_factory(prefix)
        return new_repurpose_id(prefix)


def _edited_text(value: str | None, current: str, field: str) -> str:
    if value is None:
        return current
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"knowledge {field} must be non-empty")
    return value.strip()


def _timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _near_duplicates(items: tuple[KnowledgeItem, ...]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    previous: list[tuple[KnowledgeItem, set[str]]] = []
    for item in items:
        tokens = {
            token
            for token in re.findall(r"[^\W_]+", item.body.casefold(), re.UNICODE)
            if len(token) > 1
        }
        if len(tokens) < 4:
            previous.append((item, tokens))
            continue
        for candidate, candidate_tokens in previous:
            if candidate.type != item.type or candidate.language != item.language:
                continue
            union = tokens | candidate_tokens
            score = len(tokens & candidate_tokens) / len(union) if union else 0.0
            if score >= 0.84:
                result[item.knowledge_id] = {
                    "near_duplicate_of": candidate.knowledge_id,
                    "near_duplicate_score": round(score, 3),
                }
                break
        previous.append((item, tokens))
    return result
