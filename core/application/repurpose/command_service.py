"""Dispatch Repurpose Studio requests to project-scoped operations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from core.application.jobs import GenerationJobApplication
from core.application.repurpose.export_service import RepurposeExportService
from core.application.repurpose.engine_service import DigitalProductEngineService
from core.application.repurpose.health_service import ProductHealthService
from core.application.repurpose.knowledge_extractor import (
    KnowledgeExtractor,
    knowledge_summary,
    reusable_visuals,
)
from core.application.repurpose.knowledge_service import KnowledgeService
from core.application.repurpose.product_service import ProductService
from core.application.repurpose.recommendation_service import (
    RecommendationService,
    rank_recommendations,
)
from core.application.repurpose.rendering_service import RepurposeRenderingService
from core.application.repurpose.validation_service import RepurposeValidationService
from core.application.workspace import TopicWorkspaceService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.repurpose import (
    DESIGN_TEMPLATES,
    MARKETPLACE_PROFILES,
    RECIPES,
    KnowledgeRelation,
    ProductOverride,
)
from core.infrastructure.storage.repurpose_store import RepurposeStore
from exceptions.validation import ValidationError


REPURPOSE_COMMAND_SCHEMA_VERSION = 1
REPURPOSE_APPLICATION_GRAPH = "digital_product_engine_v2"
SUPPORTED_REPURPOSE_COMMANDS = frozenset(
    {
        "overview.get",
        "knowledge.analyze",
        "knowledge.list",
        "knowledge.review",
        "knowledge.add",
        "recommendations.get",
        "recipes.list",
        "products.list",
        "products.create",
        "products.get",
        "products.update",
        "products.duplicate",
        "products.validate",
        "products.approve",
        "products.preview",
        "products.render",
        "products.export",
        "products.exports",
        "collections.list",
        "collections.create",
        "bundles.create",
        "engine.get",
        "knowledge.relations.upsert",
        "variants.create",
        "product_lines.create",
        "products.health",
    }
)


@dataclass(frozen=True)
class RepurposeCommand:
    name: str
    topic_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    schema_version: int = REPURPOSE_COMMAND_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != REPURPOSE_COMMAND_SCHEMA_VERSION:
            raise ValidationError("unsupported repurpose command schema")
        if self.name not in SUPPORTED_REPURPOSE_COMMANDS:
            raise ValidationError(f"unsupported repurpose command: {self.name}")
        if not isinstance(self.topic_id, str) or not self.topic_id:
            raise ValidationError("repurpose command topic_id is required")
        _canonical(self.payload)

    @property
    def command_id(self) -> str:
        encoded = json.dumps(
            self.to_dict(include_id=False), sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        return "repurpose_" + hashlib.sha256(encoded).hexdigest()[:20]

    def to_dict(self, *, include_id: bool = True) -> dict[str, Any]:
        value = {
            "schema_version": self.schema_version,
            "name": self.name,
            "topic_id": self.topic_id,
            "payload": _canonical(self.payload),
        }
        if include_id:
            value["command_id"] = self.command_id
        return value


@dataclass(frozen=True)
class RepurposeCommandResult:
    command: RepurposeCommand
    payload: Mapping[str, Any]
    http_status: int = 200


class RepurposeCommandService:
    """Canonical Repurpose commands shared by local HTTP and future CLI adapters."""

    def __init__(
        self,
        *,
        workspace: TopicWorkspaceService | None = None,
        jobs: GenerationJobApplication | None = None,
        store: RepurposeStore | None = None,
    ) -> None:
        self.workspace = workspace or TopicWorkspaceService()
        self.jobs = jobs or GenerationJobApplication(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
        )
        self.store = store or RepurposeStore(output_dir=self.workspace.output_dir)
        self.extractor = KnowledgeExtractor(
            workspace_service=self.workspace,
            store=self.store,
        )
        self.knowledge = KnowledgeService(extractor=self.extractor, store=self.store)
        self.recommendations = RecommendationService()
        self.products = ProductService(store=self.store, extractor=self.extractor)
        self.renderer = RepurposeRenderingService(
            store=self.store, products=self.products
        )
        self.validator = RepurposeValidationService(
            store=self.store,
            products=self.products,
            renderer=self.renderer,
        )
        self.exporter = RepurposeExportService(
            store=self.store,
            products=self.products,
            renderer=self.renderer,
        )
        self.engine = DigitalProductEngineService(store=self.store)
        self.health = ProductHealthService(
            store=self.store,
            products=self.products,
            validator=self.validator,
        )

    def execute(self, command: RepurposeCommand) -> RepurposeCommandResult:
        name = command.name
        topic = command.topic_id
        data = _canonical(command.payload)
        if name == "overview.get":
            _reject_unknown(data, set(), name)
            return self._result(command, self._overview(topic))
        if name == "knowledge.analyze":
            _reject_unknown(data, set(), name)
            return self._job_result(
                command,
                "repurpose.knowledge.analyze",
                lambda checkpoint: self._analyze(topic, checkpoint),
                status=201,
            )
        if name == "knowledge.list":
            _reject_unknown(
                data,
                {"item_type", "review_state", "query", "offset", "limit"},
                name,
            )
            return self._result(
                command,
                self.knowledge.list_items(
                    topic,
                    item_type=_optional_string(data, "item_type"),
                    review_state=_optional_string(data, "review_state"),
                    query=_optional_string(data, "query"),
                    offset=_integer(data, "offset", 0, 0, 1_000_000),
                    limit=_integer(data, "limit", 100, 1, 500),
                ),
            )
        if name == "knowledge.review":
            _reject_unknown(
                data,
                {
                    "knowledge_id",
                    "expected_catalog_revision_id",
                    "decision",
                    "title",
                    "body",
                    "short_body",
                },
                name,
            )
            catalog = self.knowledge.review_item(
                topic,
                _required_string(data, "knowledge_id"),
                expected_catalog_revision_id=_required_string(
                    data, "expected_catalog_revision_id"
                ),
                decision=_required_string(data, "decision"),
                title=_optional_string(data, "title"),
                body=_optional_string(data, "body"),
                short_body=_optional_string(data, "short_body"),
            )
            return self._result(command, catalog.to_dict(), status=201)
        if name == "knowledge.add":
            _reject_unknown(
                data,
                {
                    "expected_catalog_revision_id",
                    "item_type",
                    "title",
                    "body",
                    "short_body",
                    "language",
                    "answer",
                    "date_label",
                },
                name,
            )
            catalog = self.knowledge.add_manual_item(
                topic,
                expected_catalog_revision_id=_required_string(
                    data, "expected_catalog_revision_id"
                ),
                item_type=_required_string(data, "item_type"),
                title=_required_string(data, "title"),
                body=_required_string(data, "body"),
                short_body=_required_string(data, "short_body"),
                language=_required_string(data, "language"),
                answer=_optional_string(data, "answer"),
                date_label=_optional_string(data, "date_label"),
            )
            return self._result(command, catalog.to_dict(), status=201)
        if name == "recommendations.get":
            _reject_unknown(data, set(), name)
            return self._job_result(
                command,
                "repurpose.recommendations",
                lambda checkpoint: self._recommend(topic, checkpoint),
            )
        if name == "recipes.list":
            _reject_unknown(data, set(), name)
            return self._result(
                command,
                {
                    "recipes": [item.to_dict() for item in RECIPES.values()],
                    "design_templates": [
                        item.to_dict() for item in DESIGN_TEMPLATES.values()
                    ],
                    "marketplace_profiles": [
                        item.to_dict() for item in MARKETPLACE_PROFILES.values()
                    ],
                },
            )
        if name == "engine.get":
            _reject_unknown(data, set(), name)
            return self._result(command, self._engine_service().get_state(topic).to_dict())
        if name == "knowledge.relations.upsert":
            _reject_unknown(data, {"relation"}, name)
            relation = KnowledgeRelation.from_dict(_required_object(data, "relation"))
            return self._result(
                command,
                self._engine_service().add_relation(topic, relation).to_dict(),
                status=201,
            )
        if name == "variants.create":
            _reject_unknown(
                data,
                {
                    "product_id",
                    "base_revision_id",
                    "language",
                    "page_size",
                    "content_count",
                    "audience",
                    "theme_id",
                    "density",
                    "marketplace_profile",
                    "overrides",
                    "options",
                },
                name,
            )
            raw_overrides = data.get("overrides", [])
            if not isinstance(raw_overrides, list):
                raise ValidationError("overrides must be a list")
            variant = self._engine_service().create_variant(
                topic,
                _required_string(data, "product_id"),
                base_revision_id=_optional_string(data, "base_revision_id"),
                language=str(data.get("language") or "en"),
                page_size=str(data.get("page_size") or "A4"),
                content_count=(
                    _integer(data, "content_count", 12, 1, 100)
                    if "content_count" in data
                    else None
                ),
                audience=str(data.get("audience") or "general"),
                theme_id=_optional_string(data, "theme_id"),
                density=str(data.get("density") or "comfortable"),
                marketplace_profile=str(data.get("marketplace_profile") or "etsy-local-v1"),
                overrides=tuple(ProductOverride.from_dict(item) for item in raw_overrides),
                options=_optional_object(data, "options") or {},
            )
            return self._result(command, variant.to_dict(), status=201)
        if name == "product_lines.create":
            _reject_unknown(data, {"name", "product_ids", "theme_id", "audience"}, name)
            line = self._engine_service().create_product_line(
                topic,
                name=_required_string(data, "name"),
                product_ids=_required_string_list(data, "product_ids"),
                theme_id=_required_string(data, "theme_id"),
                audience=str(data.get("audience") or "general"),
            )
            return self._result(command, line.to_dict(), status=201)
        if name == "products.list":
            _reject_unknown(data, {"family", "status", "collection_id"}, name)
            return self._result(
                command,
                {
                    "products": self.products.list_products(
                        topic,
                        family=_optional_string(data, "family"),
                        status=_optional_string(data, "status"),
                        collection_id=_optional_string(data, "collection_id"),
                    )
                },
            )
        if name == "products.create":
            _reject_unknown(
                data,
                {"recipe_id", "title", "language", "knowledge_ids", "collection_id"},
                name,
            )
            value = self.products.create_product(
                topic,
                recipe_id=_required_string(data, "recipe_id"),
                title=_optional_string(data, "title"),
                language=_optional_string(data, "language"),
                selected_knowledge_ids=_optional_string_list(data, "knowledge_ids"),
                collection_id=_optional_string(data, "collection_id"),
            )
            self._engine_service().get_state(topic)
            return self._result(command, value, status=201)
        if name == "products.get":
            _reject_unknown(data, {"product_id", "revision_id"}, name)
            return self._result(
                command,
                self.products.get_product(
                    topic,
                    _required_string(data, "product_id"),
                    _optional_string(data, "revision_id"),
                ),
            )
        if name == "products.update":
            allowed = {
                "product_id",
                "expected_revision_id",
                "title",
                "language",
                "content_slots",
                "design",
                "output_profiles",
                "listing",
                "rights_confirmations",
                "collection_id",
            }
            _reject_unknown(data, allowed, name)
            values = {key: value for key, value in data.items() if key not in {"product_id", "expected_revision_id"}}
            value = self.products.update_product(
                topic,
                _required_string(data, "product_id"),
                expected_revision_id=_required_string(data, "expected_revision_id"),
                **values,
            )
            self._engine_service().get_state(topic)
            return self._result(command, value, status=201)
        if name == "products.duplicate":
            _reject_unknown(data, {"product_id", "title"}, name)
            value = self.products.duplicate_product(
                topic,
                _required_string(data, "product_id"),
                title=_optional_string(data, "title"),
            )
            self._engine_service().get_state(topic)
            return self._result(command, value, status=201)
        if name == "products.validate":
            _reject_unknown(data, {"product_id", "revision_id"}, name)
            return self._job_result(
                command,
                "repurpose.product.validate",
                lambda checkpoint: self._validate(topic, data, checkpoint),
                status=201,
                metadata=data,
            )
        if name == "products.health":
            _reject_unknown(
                data,
                {"product_id", "revision_id", "mode", "render_outputs"},
                name,
            )
            render_outputs = data.get("render_outputs", True)
            if not isinstance(render_outputs, bool):
                raise ValidationError("render_outputs must be a boolean")
            health = self.health.evaluate(
                topic,
                _required_string(data, "product_id"),
                revision_id=_optional_string(data, "revision_id"),
                mode=str(data.get("mode") or "production"),
                render_outputs=render_outputs,
            )
            return self._result(command, health.to_dict(), status=201)
        if name == "products.approve":
            _reject_unknown(data, {"product_id", "expected_revision_id"}, name)
            return self._result(
                command,
                self.products.approve_product(
                    topic,
                    _required_string(data, "product_id"),
                    expected_revision_id=_required_string(data, "expected_revision_id"),
                ),
            )
        if name == "products.preview":
            _reject_unknown(
                data,
                {"product_id", "revision_id", "profile", "page", "variant_id"},
                name,
            )
            return self._job_result(
                command,
                "repurpose.product.preview",
                lambda checkpoint: self._preview(topic, data, checkpoint),
                metadata=data,
            )
        if name == "products.render":
            _reject_unknown(data, {"product_id", "revision_id", "profiles", "variant_id"}, name)
            return self._job_result(
                command,
                "repurpose.product.render",
                lambda checkpoint: self._render(topic, data, checkpoint),
                status=201,
                metadata=data,
            )
        if name == "products.export":
            _reject_unknown(data, {"product_id", "expected_revision_id", "variant_id"}, name)
            return self._job_result(
                command,
                "repurpose.product.export",
                lambda checkpoint: self._export(topic, data, checkpoint),
                status=201,
                metadata=data,
            )
        if name == "products.exports":
            _reject_unknown(data, {"product_id"}, name)
            return self._result(
                command,
                {"exports": self.store.list_exports(topic, _required_string(data, "product_id"))},
            )
        if name == "collections.list":
            _reject_unknown(data, set(), name)
            return self._result(
                command,
                {"collections": [item.to_dict() for item in self.store.list_collections(topic)]},
            )
        if name == "collections.create":
            _reject_unknown(
                data,
                {"name", "design_template_id", "footer", "output_profiles", "listing_tone"},
                name,
            )
            collection = self.products.create_collection(
                topic,
                name=_required_string(data, "name"),
                design_template_id=_required_string(data, "design_template_id"),
                footer=str(data.get("footer") or ""),
                output_profiles=data.get("output_profiles", ("A4_PDF", "US_LETTER_PDF")),
                listing_tone=str(data.get("listing_tone") or "informative"),
            )
            return self._result(command, collection.to_dict(), status=201)
        if name == "bundles.create":
            _reject_unknown(data, {"title", "member_product_ids", "collection_id"}, name)
            value = self.products.create_bundle(
                    topic,
                    title=_required_string(data, "title"),
                    member_product_ids=_required_string_list(data, "member_product_ids"),
                    collection_id=_optional_string(data, "collection_id"),
                )
            self._engine_service().get_state(topic)
            return self._result(command, value, status=201)
        raise ValidationError(f"unsupported repurpose command: {name}")

    def _overview(self, topic: str) -> dict[str, Any]:
        context = self.extractor.current_context(topic)
        workspace = context["workspace"]
        approved = bool(workspace["final_script"]["summary"].get("approved_revision_id"))
        visuals = reusable_visuals(context["visual_workspace"])
        products = self.products.list_products(topic)
        try:
            catalog = self.store.load_current_catalog(topic)
        except FileNotFoundError:
            catalog = None
        summary = (
            knowledge_summary(
                catalog,
                reusable_visual_count=len(visuals),
                approved_script=approved,
                stale=self.knowledge.catalog_is_stale(topic, catalog),
            )
            if catalog
            else None
        )
        recommendations = (
            rank_recommendations(
                self.recommendations.recommend(
                    catalog,
                    approved_script=approved,
                    reusable_visual_count=len(visuals),
                    approved_products=sum(item["approved"] and not item["stale"] for item in products),
                )
            )
            if catalog
            else []
        )
        return {
            "schema_version": 1,
            "application_graph": REPURPOSE_APPLICATION_GRAPH,
            "knowledge": summary,
            "recommendations": recommendations,
            "products": products,
            "collections": [item.to_dict() for item in self.store.list_collections(topic)],
            "engine": self._engine_service().get_state(topic).to_dict(),
            "marketplace_profile": MARKETPLACE_PROFILES["etsy"].to_dict(),
            "marketplace_profiles": [
                item.to_dict() for item in MARKETPLACE_PROFILES.values()
            ],
            "local_first": True,
            "provider_required": False,
        }

    def _analyze(self, topic: str, checkpoint: Callable[[str, int], None]) -> dict[str, Any]:
        checkpoint("extracting_knowledge", 20)
        catalog = self.extractor.analyze(topic)
        self._engine_service().get_state(topic)
        checkpoint("publishing_catalog", 90)
        return catalog.to_dict()

    def _recommend(self, topic: str, checkpoint: Callable[[str, int], None]) -> dict[str, Any]:
        checkpoint("evaluating_recipes", 30)
        overview = self._overview(topic)
        checkpoint("ranking_recommendations", 90)
        return {"recommendations": overview["recommendations"]}

    def _validate(self, topic: str, data: dict[str, Any], checkpoint: Callable[[str, int], None]) -> dict[str, Any]:
        checkpoint("preflight", 10)
        report = self.validator.validate(
            topic,
            _required_string(data, "product_id"),
            revision_id=_optional_string(data, "revision_id"),
        )
        checkpoint("validation_complete", 95)
        return report.to_dict()

    def _preview(self, topic: str, data: dict[str, Any], checkpoint: Callable[[str, int], None]) -> dict[str, Any]:
        checkpoint("rendering_preview", 20)
        value = self.renderer.render_preview(
            topic,
            _required_string(data, "product_id"),
            revision_id=_optional_string(data, "revision_id"),
            profile=str(data.get("profile") or "A4_PDF"),
            page=_integer(data, "page", 1, 1, 999),
            variant_id=_optional_string(data, "variant_id"),
        )
        value.pop("cache_path", None)
        if value.get("variant_id") and value["variant_id"] != "default":
            value["content_url"] = (
                f"/api/topics/{topic}/repurpose/products/{value['product_id']}/"
                f"variants/{value['variant_id']}/previews/{value['revision_id']}/"
                f"{value['profile']}/{value['page']}/content"
            )
        else:
            value["content_url"] = (
                f"/api/topics/{topic}/repurpose/products/{value['product_id']}/"
                f"previews/{value['revision_id']}/{value['profile']}/"
                f"{value['page']}/content"
            )
        checkpoint("preview_ready", 95)
        return value

    def _render(self, topic: str, data: dict[str, Any], checkpoint: Callable[[str, int], None]) -> dict[str, Any]:
        checkpoint("rendering_print_files", 10)
        value = self.renderer.render_full(
            topic,
            _required_string(data, "product_id"),
            revision_id=_optional_string(data, "revision_id"),
            profiles=data.get("profiles"),
            variant_id=_optional_string(data, "variant_id"),
        )
        checkpoint("render_ready", 95)
        return value

    def _export(self, topic: str, data: dict[str, Any], checkpoint: Callable[[str, int], None]) -> dict[str, Any]:
        checkpoint("assembling_export", 15)
        value = self.exporter.export(
            topic,
            _required_string(data, "product_id"),
            expected_revision_id=_required_string(data, "expected_revision_id"),
            variant_id=_optional_string(data, "variant_id"),
        )
        checkpoint("export_ready", 95)
        return value

    def _job_result(
        self,
        command: RepurposeCommand,
        operation: str,
        callback: Callable[[Callable[[str, int], None]], dict[str, Any]],
        *,
        status: int = 200,
        metadata: Mapping[str, Any] | None = None,
    ) -> RepurposeCommandResult:
        job = self.jobs.job_service.create_job(
            command.topic_id,
            operation,
            ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            metadata={
                "repurpose_command_id": command.command_id,
                **{
                    key: value
                    for key, value in dict(metadata or {}).items()
                    if key in {"product_id", "revision_id", "profile"}
                    and isinstance(value, str)
                },
            },
        )
        self.jobs.job_service.start(job.job_id)
        result: dict[str, Any]
        try:
            def checkpoint(stage: str, progress: int) -> None:
                self.jobs.job_service.checkpoint(job.job_id, stage, progress)

            result = callback(checkpoint)
            revision_id = result.get("revision_id")
            revisions = (revision_id,) if isinstance(revision_id, str) else ()
            completed = self.jobs.job_service.succeed(job.job_id, revisions)
        except Exception as exc:
            self.jobs.job_service.fail(job.job_id, exc, retryable=False)
            raise
        return self._result(
            command,
            {"job": completed.to_dict(), "result": result},
            status=status,
        )

    def _engine_service(self) -> DigitalProductEngineService:
        service = getattr(self, "engine", None)
        if service is None:
            service = DigitalProductEngineService(store=self.store)
            self.engine = service
        return service

    @staticmethod
    def _result(
        command: RepurposeCommand,
        payload: Mapping[str, Any],
        *,
        status: int = 200,
    ) -> RepurposeCommandResult:
        return RepurposeCommandResult(command, _canonical(payload), status)


def _canonical(value: Any) -> Any:
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
        return json.loads(encoded)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"repurpose command payload must be JSON-compatible: {exc}") from exc


def _reject_unknown(data: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(f"unknown {label} fields: {', '.join(unknown)}")


def _required_string(data: Mapping[str, Any], field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_string(data: Mapping[str, Any], field: str) -> str | None:
    value = data.get(field)
    if value is None:
        return None
    return _required_string(data, field)


def _required_string_list(data: Mapping[str, Any], field: str) -> list[str]:
    value = data.get(field)
    if not isinstance(value, list) or not value or not all(
        isinstance(item, str) and item for item in value
    ):
        raise ValidationError(f"{field} must be a non-empty list of strings")
    return list(value)


def _optional_string_list(data: Mapping[str, Any], field: str) -> list[str] | None:
    if data.get(field) is None:
        return None
    return _required_string_list(data, field)


def _required_object(data: Mapping[str, Any], field: str) -> dict[str, Any]:
    value = data.get(field)
    if not isinstance(value, dict):
        raise ValidationError(f"{field} must be an object")
    return dict(value)


def _optional_object(data: Mapping[str, Any], field: str) -> dict[str, Any] | None:
    if data.get(field) is None:
        return None
    return _required_object(data, field)


def _integer(data: Mapping[str, Any], field: str, default: int, minimum: int, maximum: int) -> int:
    value = data.get(field, default)
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValidationError(f"{field} must be between {minimum} and {maximum}")
    return value
