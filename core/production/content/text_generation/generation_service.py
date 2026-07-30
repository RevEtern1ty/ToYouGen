from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from uuid import uuid4

from core.application.prompts import (
    PromptRenderService,
    PromptTemplateService,
)
from core.domain.prompts import PromptStage, RenderedPrompt
from core.infrastructure.storage.paths import DATA_DIR
from core.infrastructure.storage.prompt_store import PromptTemplateStore
import core.production.content.text_generation.artifact_store as artifact_store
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
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
)
from core.production.content.text_generation.prompt_builder import (
    build_outline_prompt_variables,
    build_scene_plan_prompt_variables,
    build_scene_script_prompt_variables,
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
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        generation_run_id: str | None = None,
        prompt_render_service: PromptRenderService | None = None,
        prompt_revision_ids: Mapping[
            PromptStage | str,
            str,
        ]
        | None = None,
    ) -> None:
        self.mock = mock
        self.config = config
        self.output_dir = (
            Path(output_dir)
            if output_dir is not None
            else artifact_store.OUTPUT_DIR
        )
        self.mock_engine = MockStructuredTextGenerationEngine()
        self.provider = provider or self._create_provider()
        self.generation_run_id = generation_run_id or f"run_{uuid4().hex}"
        self.provider_name = _provider_name(self.provider, config)
        self.model = _provider_model(self.provider, config)
        self.prompt_render_service = prompt_render_service or PromptRenderService(
            PromptTemplateService(
                PromptTemplateStore(
                    data_dir=data_dir or DATA_DIR,
                    output_dir=output_dir or artifact_store.OUTPUT_DIR,
                )
            )
        )
        self.prompt_revision_ids = {
            PromptStage(stage): revision_id
            for stage, revision_id in dict(
                prompt_revision_ids or {}
            ).items()
        }
        self.last_rendered_prompt: RenderedPrompt | None = None
        self.rendered_prompts: list[RenderedPrompt] = []

    def generate_outline(
        self,
        *,
        topic: str,
        context_text: str,
        facts_text: str,
        persist_selected: bool = True,
    ) -> dict:
        prompt = self._render_prompt(
            topic=topic,
            stage=PromptStage.OUTLINE,
            variables=build_outline_prompt_variables(
                topic=topic,
                context_text=context_text,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        save_prompt(topic, "outline", prompt, self.output_dir)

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
        save_outline_candidate(topic, data, self.output_dir)
        if persist_selected:
            save_selected_outline(topic, data, self.output_dir)
        return data

    def generate_scene_plan(
        self,
        *,
        topic: str,
        outline_json: dict,
        context_text: str,
        facts_text: str,
        persist_selected: bool = True,
    ) -> dict:
        prompt = self._render_prompt(
            topic=topic,
            stage=PromptStage.SCENE_PLAN,
            variables=build_scene_plan_prompt_variables(
                topic=topic,
                outline_json=outline_json,
                context_text=context_text,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        save_prompt(topic, "scene_plan", prompt, self.output_dir)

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
        save_scene_plan_candidate(topic, data, self.output_dir)
        if persist_selected:
            save_selected_scene_plan(topic, data, self.output_dir)
        return data

    def generate_scene_scripts(
        self,
        *,
        topic: str,
        outline_json: dict,
        scenes_json: dict,
        facts_text: str,
        persist_selected: bool = True,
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
            scene_script = self._generate_scene_script(
                topic=topic,
                outline_json=outline_json,
                scene=scene,
                facts_text=facts_text,
            )
            scene_scripts.append(scene_script)

        document = SceneScriptsDocument(topic=topic, scenes=scene_scripts)
        _validate_generated(
            "scene scripts",
            lambda: validate_scene_scripts_against_plan(document, scenes),
        )

        data = document.to_dict()
        if persist_selected:
            save_selected_scene_scripts(topic, data, self.output_dir)
        return data

    def generate_scene_script(
        self,
        *,
        topic: str,
        outline_json: dict,
        scene_json: dict,
        facts_text: str,
    ) -> dict:
        outline = _build_document_from_data(
            outline_json,
            "outline input",
            OutlineDocument.from_dict,
        )
        _validate_generated(
            "outline input",
            lambda: validate_outline(
                outline,
                expected_topic=topic,
            ),
        )
        scene = _build_document_from_data(
            scene_json,
            "scene input",
            ScenePlan.from_dict,
        )
        if scene.section_id not in {
            section.id for section in outline.sections
        }:
            raise GenerationError(
                "Generated scene script input references "
                f"unknown outline section: {scene.section_id}"
            )
        return self._generate_scene_script(
            topic=topic,
            outline_json=outline_json,
            scene=scene,
            facts_text=facts_text,
        ).to_dict()

    def _generate_scene_script(
        self,
        *,
        topic: str,
        outline_json: dict,
        scene: ScenePlan,
        facts_text: str,
    ) -> SceneScript:
        scene_json = scene.to_dict()
        prompt = self._render_prompt(
            topic=topic,
            stage=PromptStage.SCENE_SCRIPT,
            variables=build_scene_script_prompt_variables(
                topic=topic,
                scene=scene_json,
                outline_json=outline_json,
                facts_text=facts_text,
                config=self.config,
            ),
            metadata={"scene_id": scene.id},
        )
        save_prompt(
            topic,
            f"scene_script_{scene.id}",
            prompt,
            self.output_dir,
        )
        raw_response = self._generate(
            prompt,
            topic=topic,
            purpose="scene_script",
            raw_response_group="scene_scripts",
            raw_response_prefix=f"{scene.id}_",
            mock_response_factory=(
                lambda: self.mock_engine.generate_scene_script(
                    topic=topic,
                    scene=scene_json,
                    outline_json=outline_json,
                    facts_text=facts_text,
                    config=self.config,
                )
            ),
        )
        scene_script_data = _parse_object(
            raw_response,
            f"scene script {scene.id}",
        )
        narration = str(
            scene_script_data.get("narration") or ""
        ).strip()
        scene_script_data["word_count"] = len(narration.split())
        scene_script = _build_document_from_data(
            scene_script_data,
            f"scene script {scene.id}",
            SceneScript.from_dict,
        )
        _validate_generated(
            f"scene script {scene.id}",
            lambda: validate_scene_script_against_plan(
                scene_script,
                scene,
            ),
        )
        save_scene_script_candidate(
            topic,
            scene.id,
            scene_script.to_dict(),
            self.output_dir,
        )
        return scene_script

    def get_prompt_revision_id(
        self,
        stage: PromptStage | None = None,
    ) -> str | None:
        if stage is None:
            rendered = self.last_rendered_prompt
            return rendered.prompt_revision_id if rendered is not None else None
        stage = PromptStage(stage)
        for rendered in reversed(self.rendered_prompts):
            if rendered.stage == stage:
                return rendered.prompt_revision_id
        return None

    def _render_prompt(
        self,
        *,
        topic: str,
        stage: PromptStage,
        variables: dict,
        metadata: dict | None = None,
    ) -> str:
        prompt_revision_id = self.prompt_revision_ids.get(stage)
        if prompt_revision_id is None:
            rendered = self.prompt_render_service.render_for_generation(
                topic,
                stage,
                variables,
                generation_run_id=self.generation_run_id,
                provider=self.provider_name,
                model=self.model,
                metadata=metadata,
            )
        else:
            revision = (
                self.prompt_render_service.template_service
                .get_template_revision(
                    stage,
                    prompt_revision_id,
                    topic_id=topic,
                )
            )
            rendered = self.prompt_render_service.render_revision(
                revision,
                topic_id=topic,
                variables=variables,
                generation_run_id=self.generation_run_id,
                provider=self.provider_name,
                model=self.model,
                metadata=metadata,
            )
            self.prompt_render_service.persist_rendered_prompt(rendered)
        self.last_rendered_prompt = rendered
        self.rendered_prompts.append(rendered)
        return rendered.combined_text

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
                    output_dir=self.output_dir,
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
            output_dir=self.output_dir,
        )
        return response

    def _create_provider(self) -> TextGenerationProvider:
        try:
            return create_text_generation_provider(self.config, mock=self.mock)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc


def _provider_name(
    provider: TextGenerationProvider,
    config: object | None,
) -> str:
    if isinstance(provider, MockTextProvider):
        return "mock"
    name = getattr(provider, "name", None)
    if isinstance(name, str) and name.strip():
        return name.strip()
    configured = get_config_value(
        config,
        "script.generation.provider",
        None,
    )
    if isinstance(configured, str) and configured.strip():
        return configured.strip()
    return provider.__class__.__name__


def _provider_model(
    provider: TextGenerationProvider,
    config: object | None,
) -> str | None:
    model = getattr(provider, "model", None)
    if isinstance(model, str) and model.strip():
        return model.strip()
    configured = get_config_value(
        config,
        "script.generation.model",
        None,
    )
    if isinstance(configured, str) and configured.strip():
        return configured.strip()
    return None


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
