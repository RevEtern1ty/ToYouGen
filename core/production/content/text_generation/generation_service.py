from __future__ import annotations

import hashlib
import math
import time

from core.domain.provider_diagnostics import redact_metadata
from core.production.content.text_generation.artifact_store import (
    save_outline_candidate,
    save_provider_diagnostic,
    save_prompt,
    save_raw_response,
    save_scene_plan_candidate,
    save_scene_script_candidate,
    save_selected_outline,
    save_selected_scene_plan,
    save_selected_scene_scripts,
)
from core.production.content.text_generation.providers import (
    MockTextProvider,
    TextGenerationProvider,
    create_text_generation_provider,
)
from core.production.content.text_generation.json_parser import parse_json_response
from core.production.content.text_generation.mock_engine import (
    MockStructuredTextGenerationEngine,
)
from core.production.content.text_generation.models import (
    OutlineDocument,
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.prompt_builder import (
    build_outline_prompt,
    build_scene_plan_prompt,
    build_scene_regeneration_prompt,
    build_scene_script_prompt,
    get_config_value,
)
from core.production.content.text_generation.validators import (
    validate_outline,
    validate_scene_script_against_plan,
    validate_scene_count_contract,
    validate_scene_scripts_against_plan,
    validate_scenes_against_outline,
)
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError


class StructuredTextGenerationService:
    """
    Generates outline, scene plans, and scene scripts with candidate persistence.
    """

    def __init__(
        self,
        *,
        mock: bool = False,
        config: object | None = None,
        provider: TextGenerationProvider | None = None,
    ) -> None:
        self.mock = mock
        self.config = config
        self.mock_engine = MockStructuredTextGenerationEngine()
        self.provider = provider or self._create_provider()

    def generate_outline(
        self,
        *,
        topic: str,
        context_text: str,
        facts_text: str,
    ) -> dict:
        prompt = build_outline_prompt(
            topic=topic,
            context_text=context_text,
            facts_text=facts_text,
            config=self.config,
        )
        prompt_path = save_prompt(topic, "outline", prompt)

        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="outline",
            raw_response_group="outline",
            prompt_path=prompt_path,
            mock_response_factory=lambda: self.mock_engine.generate_outline(
                topic=topic,
                context_text=context_text,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        outline = _build_document(
            raw_response,
            "outline",
            OutlineDocument.from_dict,
        )
        _validate_generated(
            "outline",
            lambda: validate_outline(outline, expected_topic=topic),
        )

        data = outline.to_dict()
        save_outline_candidate(topic, data)
        save_selected_outline(topic, data)
        return data

    def generate_scene_plan(
        self,
        *,
        topic: str,
        outline_json: dict,
        context_text: str,
        facts_text: str,
    ) -> dict:
        prompt = build_scene_plan_prompt(
            topic=topic,
            outline_json=outline_json,
            context_text=context_text,
            facts_text=facts_text,
            config=self.config,
        )
        prompt_path = save_prompt(topic, "scene_plan", prompt)

        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="scene_plan",
            raw_response_group="scene_plan",
            prompt_path=prompt_path,
            mock_response_factory=lambda: self.mock_engine.generate_scene_plan(
                topic=topic,
                outline_json=outline_json,
                context_text=context_text,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        outline = _build_document_from_data(
            outline_json,
            "outline input",
            OutlineDocument.from_dict,
        )
        scenes = _build_document(
            raw_response,
            "scene plan",
            ScenesDocument.from_dict,
        )
        _validate_generated(
            "scene plan",
            lambda: _validate_scene_plan_contract(
                scenes,
                outline,
                expected_topic=topic,
            ),
        )
        _validate_generated(
            "scene plan",
            lambda: validate_scene_count_contract(
                scenes,
                scene_mode=get_config_value(
                    self.config,
                    "script.scene_mode",
                    "auto",
                ),
                fixed_scene_count=get_config_value(
                    self.config,
                    "script.fixed_scene_count",
                    None,
                ),
                max_scenes=get_config_value(
                    self.config,
                    "script.max_scenes",
                    50,
                ),
            ),
        )

        data = scenes.to_dict()
        save_scene_plan_candidate(topic, data)
        save_selected_scene_plan(topic, data)
        return data

    def generate_scene(
        self,
        *,
        topic: str,
        outline_json: dict,
        scenes_json: dict,
        scene_json: dict,
        facts_text: str,
    ) -> ScenePlan:
        outline = _build_document_from_data(
            outline_json,
            "outline input",
            OutlineDocument.from_dict,
        )
        scenes = _build_document_from_data(
            scenes_json,
            "scene plan input",
            ScenesDocument.from_dict,
        )
        original_scene = _build_document_from_data(
            scene_json,
            f"scene {scene_json.get('id') or ''}",
            ScenePlan.from_dict,
        )
        _validate_generated(
            "scene plan input",
            lambda: _validate_scene_plan_contract(
                scenes,
                outline,
                expected_topic=topic,
            ),
        )

        prompt = build_scene_regeneration_prompt(
            topic=topic,
            outline_json=outline_json,
            scenes_json=scenes_json,
            scene=original_scene.to_dict(),
            facts_text=facts_text,
            config=self.config,
        )
        prompt_path = save_prompt(topic, f"scene_plan_{original_scene.id}", prompt)

        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="scene",
            raw_response_group="scene_plan",
            raw_response_prefix=f"{original_scene.id}_",
            prompt_path=prompt_path,
            mock_response_factory=lambda: self.mock_engine.generate_scene(
                topic=topic,
                outline_json=outline_json,
                scenes_json=scenes_json,
                scene=original_scene.to_dict(),
                facts_text=facts_text,
                config=self.config,
            ),
        )
        scene = _build_document(
            raw_response,
            f"scene {original_scene.id}",
            ScenePlan.from_dict,
        )
        _validate_generated(
            f"scene {original_scene.id}",
            lambda: _validate_scene_replacement(
                scene,
                original_scene,
                scenes,
                outline,
                expected_topic=topic,
            ),
        )
        return scene

    def generate_scene_scripts(
        self,
        *,
        topic: str,
        outline_json: dict,
        scenes_json: dict,
        facts_text: str,
    ) -> dict:
        outline = _build_document_from_data(
            outline_json,
            "outline input",
            OutlineDocument.from_dict,
        )
        scenes = _build_document_from_data(
            scenes_json,
            "scene plan input",
            ScenesDocument.from_dict,
        )
        _validate_generated(
            "scene plan input",
            lambda: _validate_scene_plan_contract(
                scenes,
                outline,
                expected_topic=topic,
            ),
        )

        scene_scripts = []
        for scene in scenes.scenes:
            scene_scripts.append(
                self.generate_scene_script(
                    topic=topic,
                    outline_json=outline_json,
                    scene_json=scene.to_dict(),
                    facts_text=facts_text,
                )
            )

        document = SceneScriptsDocument(topic=topic, scenes=scene_scripts)
        _validate_generated(
            "scene scripts",
            lambda: validate_scene_scripts_against_plan(document, scenes),
        )

        data = document.to_dict()
        save_selected_scene_scripts(topic, data)
        return data

    def generate_scene_script(
        self,
        *,
        topic: str,
        outline_json: dict,
        scene_json: dict,
        facts_text: str,
    ) -> SceneScript:
        outline = _build_document_from_data(
            outline_json,
            "outline input",
            OutlineDocument.from_dict,
        )
        scene = _build_document_from_data(
            scene_json,
            f"scene {scene_json.get('id') or ''}",
            ScenePlan.from_dict,
        )
        _validate_generated(
            f"scene {scene.id}",
            lambda: validate_outline(outline, expected_topic=topic),
        )

        prompt = build_scene_script_prompt(
            topic=topic,
            scene=scene.to_dict(),
            outline_json=outline_json,
            facts_text=facts_text,
            config=self.config,
        )
        prompt_path = save_prompt(topic, f"scene_script_{scene.id}", prompt)

        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="scene_script",
            raw_response_group="scene_scripts",
            raw_response_prefix=f"{scene.id}_",
            prompt_path=prompt_path,
            mock_response_factory=lambda: self.mock_engine.generate_scene_script(
                topic=topic,
                scene=scene.to_dict(),
                outline_json=outline_json,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        scene_script_data = _parse_object(
            raw_response,
            f"scene script {scene.id}",
        )
        narration = str(scene_script_data.get("narration") or "").strip()
        scene_script_data["word_count"] = len(narration.split())
        scene_script = _build_document_from_data(
            scene_script_data,
            f"scene script {scene.id}",
            SceneScript.from_dict,
        )
        _validate_generated(
            f"scene script {scene.id}",
            lambda: validate_scene_script_against_plan(scene_script, scene),
        )
        save_scene_script_candidate(topic, scene.id, scene_script.to_dict())
        return scene_script

    def _generate(
        self,
        prompt: str,
        *,
        topic: str,
        purpose: str,
        raw_response_group: str,
        raw_response_prefix: str | None = None,
        prompt_path,
        mock_response_factory,
    ) -> str:
        provider = self.provider
        if isinstance(provider, MockTextProvider):
            provider = provider.with_response_factory(purpose, mock_response_factory)

        started_at = time.perf_counter()
        raw_response_path = None
        try:
            response = provider.generate_text(
                prompt,
                purpose=purpose,
                config=self.config,
            )
        except Exception as exc:
            provider_raw_response = getattr(provider, "last_raw_response", None)
            if isinstance(provider_raw_response, str):
                raw_response_path = save_raw_response(
                    topic,
                    raw_response_group,
                    provider_raw_response,
                    prefix=raw_response_prefix,
                )
            self._save_provider_diagnostic(
                topic=topic,
                purpose=purpose,
                prompt=prompt,
                prompt_path=prompt_path,
                raw_response=provider_raw_response
                if isinstance(provider_raw_response, str)
                else None,
                raw_response_path=raw_response_path,
                provider=provider,
                status="failed",
                duration_ms=_elapsed_ms(started_at),
                error=str(exc),
                prefix=raw_response_prefix,
            )
            raise GenerationError(f"Structured text provider failed: {exc}") from exc

        provider_raw_response = getattr(provider, "last_raw_response", None)
        persisted_response = (
            provider_raw_response
            if isinstance(provider_raw_response, str)
            else response
        )
        raw_response_path = save_raw_response(
            topic,
            raw_response_group,
            persisted_response,
            prefix=raw_response_prefix,
        )
        self._save_provider_diagnostic(
            topic=topic,
            purpose=purpose,
            prompt=prompt,
            prompt_path=prompt_path,
            raw_response=persisted_response,
            raw_response_path=raw_response_path,
            provider=provider,
            status="succeeded",
            duration_ms=_elapsed_ms(started_at),
            error=None,
            prefix=raw_response_prefix,
        )
        return response

    def _save_provider_diagnostic(
        self,
        *,
        topic: str,
        purpose: str,
        prompt: str,
        prompt_path,
        raw_response: str | None,
        raw_response_path,
        provider,
        status: str,
        duration_ms: int,
        error: str | None,
        prefix: str | None,
    ) -> None:
        prompt_sha256 = _sha256_text(prompt)
        raw_response_sha256 = _sha256_text(raw_response) if raw_response else None
        request_id = _short_hash(prompt_sha256)
        response_id = _short_hash(raw_response_sha256)
        usage = _usage_metadata(prompt, raw_response, provider)
        cost = _cost_metadata(usage, provider, self.config)
        diagnostic = {
            "schema_version": 2,
            "interaction_id": _interaction_id(
                purpose=purpose,
                prompt_sha256=prompt_sha256,
                raw_response_sha256=raw_response_sha256,
                status=status,
            ),
            "request_id": request_id,
            "response_id": response_id,
            "purpose": purpose,
            "provider": _provider_name(provider),
            "model": getattr(provider, "model", None),
            "status": status,
            "duration_ms": duration_ms,
            "prompt_path": str(prompt_path),
            "prompt_sha256": prompt_sha256,
            "raw_response_path": str(raw_response_path) if raw_response_path else None,
            "raw_response_sha256": raw_response_sha256,
            "error": error,
            "request": {
                "provider": _provider_name(provider),
                "model": getattr(provider, "model", None),
                "purpose": purpose,
                "request_id": request_id,
                "prompt_path": str(prompt_path),
                "prompt_sha256": prompt_sha256,
                "prompt_chars": len(prompt),
                "prompt_bytes": len(prompt.encode("utf-8")),
                "content_redacted": True,
                "metadata": redact_metadata(
                    getattr(provider, "last_request_metadata", {}) or {}
                ),
            },
            "response": {
                "response_id": response_id,
                "raw_response_path": str(raw_response_path)
                if raw_response_path
                else None,
                "raw_response_sha256": raw_response_sha256,
                "raw_response_chars": len(raw_response) if raw_response else 0,
                "raw_response_bytes": len(raw_response.encode("utf-8"))
                if raw_response
                else 0,
                "content_redacted": True,
                "metadata": redact_metadata(
                    getattr(provider, "last_response_metadata", {}) or {}
                ),
            },
            "timing": {
                "duration_ms": duration_ms,
            },
            "usage": usage,
            "cost": cost,
        }
        save_provider_diagnostic(
            topic,
            purpose,
            diagnostic,
            prefix=prefix,
        )

    def _create_provider(self) -> TextGenerationProvider:
        try:
            return create_text_generation_provider(self.config, mock=self.mock)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


def _parse_object(raw_response: str, label: str) -> dict:
    try:
        data = parse_json_response(raw_response)
    except ValueError as exc:
        raise GenerationError(f"Could not parse generated {label}: {exc}") from exc

    if not isinstance(data, dict):
        raise GenerationError(f"Generated {label} must be a JSON object")

    return data


def _build_document(raw_response: str, label: str, factory):
    return _build_document_from_data(_parse_object(raw_response, label), label, factory)


def _build_document_from_data(data: dict, label: str, factory):
    try:
        return factory(data)
    except (TypeError, ValueError) as exc:
        raise GenerationError(f"Generated {label} has invalid fields: {exc}") from exc


def _validate_generated(label: str, validation) -> None:
    try:
        validation()
    except ValidationError as exc:
        raise GenerationError(f"Generated {label} failed validation: {exc}") from exc


def _validate_scene_plan_contract(
    scenes: ScenesDocument,
    outline: OutlineDocument,
    *,
    expected_topic: str,
) -> None:
    validate_outline(outline, expected_topic=expected_topic)
    validate_scenes_against_outline(scenes, outline)


def _validate_scene_replacement(
    scene: ScenePlan,
    original_scene: ScenePlan,
    scenes: ScenesDocument,
    outline: OutlineDocument,
    *,
    expected_topic: str,
) -> None:
    if not any(existing.id == original_scene.id for existing in scenes.scenes):
        raise ValidationError(f"scene is not present in scene plan: {original_scene.id}")
    if scene.id != original_scene.id:
        raise ValidationError(
            f"regenerated scene id '{scene.id}' does not match '{original_scene.id}'"
        )
    if scene.section_id != original_scene.section_id:
        raise ValidationError(
            "regenerated scene section_id does not match original scene: "
            f"{original_scene.id}"
        )
    if scene.order != original_scene.order:
        raise ValidationError(
            "regenerated scene order does not match original scene: "
            f"{original_scene.id}"
        )

    replaced = ScenesDocument(
        topic=scenes.topic,
        scenes=[
            scene if existing.id == scene.id else existing
            for existing in scenes.scenes
        ],
    )
    _validate_scene_plan_contract(replaced, outline, expected_topic=expected_topic)


def _elapsed_ms(started_at: float) -> int:
    return max(0, round((time.perf_counter() - started_at) * 1000))


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _interaction_id(
    *,
    purpose: str,
    prompt_sha256: str,
    raw_response_sha256: str | None,
    status: str,
) -> str:
    payload = "|".join(
        [
            purpose,
            prompt_sha256,
            raw_response_sha256 or "",
            status,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _short_hash(value: str | None) -> str | None:
    if not value:
        return None
    return value[:24]


def _usage_metadata(prompt: str, raw_response: str | None, provider) -> dict:
    response_text = raw_response or ""
    usage = {
        "estimated_prompt_tokens": _estimate_tokens(prompt),
        "estimated_response_tokens": _estimate_tokens(response_text),
        "estimated_total_tokens": _estimate_tokens(prompt) + _estimate_tokens(response_text),
        "source": "character_estimate",
    }
    provider_usage = getattr(provider, "last_usage_metadata", None)
    if isinstance(provider_usage, dict) and provider_usage:
        usage["provider"] = redact_metadata(provider_usage)
    return usage


def _cost_metadata(usage: dict, provider, config: object | None) -> dict:
    provider_cost = getattr(provider, "last_cost_metadata", None)
    if isinstance(provider_cost, dict) and provider_cost:
        cost = dict(redact_metadata(provider_cost))
        cost.setdefault("currency", "USD")
        cost.setdefault("source", "provider")
        return cost

    prompt_rate = _optional_float(
        get_config_value(
            config,
            "script.generation.cost.prompt_per_1k_usd",
            get_config_value(config, "script.generation.cost.input_per_1k_usd", None),
        )
    )
    completion_rate = _optional_float(
        get_config_value(
            config,
            "script.generation.cost.completion_per_1k_usd",
            get_config_value(config, "script.generation.cost.output_per_1k_usd", None),
        )
    )
    if prompt_rate is None or completion_rate is None:
        return {
            "estimated_usd": None,
            "currency": "USD",
            "source": "not_configured",
        }

    prompt_tokens = int(usage.get("estimated_prompt_tokens") or 0)
    response_tokens = int(usage.get("estimated_response_tokens") or 0)
    estimated = (prompt_tokens / 1000 * prompt_rate) + (
        response_tokens / 1000 * completion_rate
    )
    return {
        "estimated_usd": round(estimated, 8),
        "currency": "USD",
        "source": "configured_estimate",
        "prompt_per_1k_usd": prompt_rate,
        "completion_per_1k_usd": completion_rate,
    }


def _optional_float(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _estimate_tokens(value: str) -> int:
    if not value:
        return 0
    return max(1, math.ceil(len(value) / 4))


def _provider_name(provider) -> str:
    name = provider.__class__.__name__
    if name.endswith("TextProvider"):
        name = name[: -len("TextProvider")]
    return name.lower()
