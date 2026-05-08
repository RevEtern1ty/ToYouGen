from __future__ import annotations

from core.production.content.text_generation.artifact_store import (
    save_outline_candidate,
    save_prompt,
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
)
from core.production.content.text_generation.validators import (
    validate_outline,
    validate_scene_scripts,
    validate_scenes,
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
        save_prompt(topic, "outline", prompt)

        raw_response = self._generate(
            prompt,
            purpose="outline",
            mock_response_factory=lambda: self.mock_engine.generate_outline(
                topic=topic,
                context_text=context_text,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        outline = OutlineDocument.from_dict(_parse_object(raw_response, "outline"))
        validate_outline(outline)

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
        save_prompt(topic, "scene_plan", prompt)

        raw_response = self._generate(
            prompt,
            purpose="scene_plan",
            mock_response_factory=lambda: self.mock_engine.generate_scene_plan(
                topic=topic,
                outline_json=outline_json,
                context_text=context_text,
                facts_text=facts_text,
                config=self.config,
            ),
        )
        scenes = ScenesDocument.from_dict(_parse_object(raw_response, "scene plan"))
        validate_scenes(scenes)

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
        scenes = ScenesDocument.from_dict(scenes_json)
        validate_scenes(scenes)

        scene_scripts = []
        for scene in scenes.scenes:
            scene_json = scene.to_dict()
            prompt = build_scene_script_prompt(
                topic=topic,
                scene=scene_json,
                outline_json=outline_json,
                facts_text=facts_text,
                config=self.config,
            )
            save_prompt(topic, f"scene_script_{scene.id}", prompt)

            raw_response = self._generate(
                prompt,
                purpose="scene_script",
                mock_response_factory=lambda scene_json=scene_json: self.mock_engine.generate_scene_script(
                    topic=topic,
                    scene=scene_json,
                    outline_json=outline_json,
                    facts_text=facts_text,
                    config=self.config,
                ),
            )
            scene_script = SceneScript.from_dict(
                _parse_object(raw_response, f"scene script {scene.id}")
            )
            save_scene_script_candidate(topic, scene.id, scene_script.to_dict())
            scene_scripts.append(scene_script)

        document = SceneScriptsDocument(topic=topic, scenes=scene_scripts)
        validate_scene_scripts(document)

        data = document.to_dict()
        save_selected_scene_scripts(topic, data)
        return data

    def _generate(
        self,
        prompt: str,
        *,
        purpose: str,
        mock_response_factory,
    ) -> str:
        provider = self.provider
        if isinstance(provider, MockTextProvider):
            provider = provider.with_response_factory(purpose, mock_response_factory)

        try:
            return provider.generate_text(
                prompt,
                purpose=purpose,
                config=self.config,
            )
        except Exception as exc:
            raise GenerationError(f"Structured text provider failed: {exc}") from exc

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
