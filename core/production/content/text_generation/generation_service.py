from __future__ import annotations

import hashlib
import json

from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.text_generation.artifact_store import (
    save_outline_candidate,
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
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.prompt_builder import (
    build_outline_prompt,
    build_scene_plan_prompt,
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
        output_dir=None,
    ) -> None:
        self.mock = mock
        self.config = config
        self.mock_engine = MockStructuredTextGenerationEngine()
        self.provider = provider or self._create_provider()
        self.output_dir = output_dir or OUTPUT_DIR
        from core.infrastructure.storage.prompt_store import PromptTemplateStore

        self.prompt_store = PromptTemplateStore(self.output_dir)
        self.last_prompt_traces: dict[str, dict] = {}

    def generate_outline(
        self,
        *,
        topic: str,
        context_text: str,
        facts_text: str,
    ) -> dict:
        default_prompt = build_outline_prompt(
            topic=topic,
            context_text=context_text,
            facts_text=facts_text,
            config=self.config,
        )
        prompt = self._resolve_prompt(
            topic,
            PromptStage.OUTLINE,
            {
                "topic": topic,
                "context_text": context_text,
                "facts_text": facts_text,
                "config": _config_mapping(self.config),
            },
            default_prompt,
            trace_key="outline",
        )
        save_prompt(topic, "outline", prompt)

        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="outline",
            raw_response_group="outline",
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
        default_prompt = build_scene_plan_prompt(
            topic=topic,
            outline_json=outline_json,
            context_text=context_text,
            facts_text=facts_text,
            config=self.config,
        )
        prompt = self._resolve_prompt(
            topic,
            PromptStage.SCENES,
            {
                "topic": topic,
                "outline": outline_json,
                "context_text": context_text,
                "facts_text": facts_text,
                "config": _config_mapping(self.config),
            },
            default_prompt,
            trace_key="scene_plan",
        )
        save_prompt(topic, "scene_plan", prompt)

        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="scene_plan",
            raw_response_group="scene_plan",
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
            scene_json = scene.to_dict()
            default_prompt = build_scene_script_prompt(
                topic=topic,
                scene=scene_json,
                outline_json=outline_json,
                facts_text=facts_text,
                config=self.config,
            )
            trace_key = f"scene_script:{scene.id}"
            prompt = self._resolve_prompt(
                topic,
                PromptStage.SCENE_SCRIPT,
                {
                    "topic": topic,
                    "outline": outline_json,
                    "scene": scene_json,
                    "facts_text": facts_text,
                    "config": _config_mapping(self.config),
                },
                default_prompt,
                trace_key=trace_key,
            )
            save_prompt(topic, f"scene_script_{scene.id}", prompt)

            raw_response = self._generate(
                prompt,
                topic=topic,
                purpose="scene_script",
                raw_response_group="scene_scripts",
                raw_response_prefix=f"{scene.id}_",
                mock_response_factory=lambda scene_json=scene_json: self.mock_engine.generate_scene_script(
                    topic=topic,
                    scene=scene_json,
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
            scene_scripts.append(scene_script)

        document = SceneScriptsDocument(topic=topic, scenes=scene_scripts)
        _validate_generated(
            "scene scripts",
            lambda: validate_scene_scripts_against_plan(document, scenes),
        )

        data = document.to_dict()
        save_selected_scene_scripts(topic, data)
        return data

    def prompt_trace(self, key: str) -> dict:
        return dict(self.last_prompt_traces.get(key, {}))

    def _resolve_prompt(
        self,
        topic: str,
        stage: PromptStage,
        variables: dict,
        default_prompt: str,
        *,
        trace_key: str,
    ) -> str:
        pointer = self.prompt_store.current_pointer_path(topic, stage)
        if pointer.is_file():
            from core.application.prompts.prompt_render_service import PromptRenderService

            rendered = PromptRenderService(self.prompt_store).render(
                topic,
                stage,
                variables,
            )
            prompt = rendered.combined_text
            trace = {
                "prompt_revision_id": rendered.template_revision_id,
                "render_id": rendered.render_id,
                "prompt_source": "active_template",
            }
        else:
            prompt = default_prompt
            trace = {
                "prompt_revision_id": None,
                "render_id": None,
                "prompt_source": "built_in_default",
            }
        trace.update(
            {
                "provider": _provider_name(self.provider),
                "model": getattr(self.provider, "model", None),
                "configuration_sha256": _configuration_sha256(self.config),
            }
        )
        self.last_prompt_traces[trace_key] = trace
        return prompt

    def _generate(
        self,
        prompt: str,
        *,
        topic: str,
        purpose: str,
        raw_response_group: str,
        raw_response_prefix: str | None = None,
        mock_response_factory,
    ) -> str:
        provider = self.provider
        if isinstance(provider, MockTextProvider):
            provider = provider.with_response_factory(purpose, mock_response_factory)

        try:
            response = provider.generate_text(
                prompt,
                purpose=purpose,
                config=self.config,
            )
        except Exception as exc:
            provider_raw_response = getattr(provider, "last_raw_response", None)
            if isinstance(provider_raw_response, str):
                save_raw_response(
                    topic,
                    raw_response_group,
                    provider_raw_response,
                    prefix=raw_response_prefix,
                )
            raise GenerationError(f"Structured text provider failed: {exc}") from exc

        provider_raw_response = getattr(provider, "last_raw_response", None)
        persisted_response = (
            provider_raw_response
            if isinstance(provider_raw_response, str)
            else response
        )
        save_raw_response(
            topic,
            raw_response_group,
            persisted_response,
            prefix=raw_response_prefix,
        )
        return response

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


def _provider_name(provider: TextGenerationProvider) -> str:
    name = provider.__class__.__name__
    return {
        "MockTextProvider": "mock",
        "LocalHttpTextProvider": "local_http",
    }.get(name, name)


def _configuration_sha256(config: object | None) -> str:
    payload = json.dumps(
        _config_mapping(config),
        ensure_ascii=False,
        sort_keys=True,
        default=str,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _config_mapping(config: object | None):
    if config is None:
        return {}
    if isinstance(config, dict):
        return config
    if hasattr(config, "model_dump"):
        return config.model_dump(mode="json")
    if hasattr(config, "dict"):
        return config.dict()
    if hasattr(config, "__dict__"):
        return {
            key: value
            for key, value in vars(config).items()
            if not key.startswith("_")
        }
    return {"value": str(config)}
