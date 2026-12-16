"""Load bundled prompt defaults and persist project template versions."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from core.application.topic.validation import validate_topic_id
from core.domain.prompts import (
    PROMPT_SCHEMA_VERSION,
    PromptIntegrityError,
    PromptScope,
    PromptStage,
    PromptTemplateRevision,
    PromptTemplateSelection,
    RenderedPrompt,
    UnsupportedPromptSchemaError,
    calculate_template_sha256,
)
from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_write_json,
)
from core.infrastructure.storage.paths import (
    BASE_DIR,
    DATA_DIR,
    OUTPUT_DIR,
    ensure_within_root,
)
DEFAULT_PROMPTS_DIR = BASE_DIR / "core" / "config" / "prompts" / "defaults"
GLOBAL_PROMPTS_DIR_NAME = ".prompt_templates"


class PromptTemplateStore:
    def __init__(
        self,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        defaults_dir: Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.defaults_dir = (
            Path(defaults_dir)
            if defaults_dir is not None
            else DEFAULT_PROMPTS_DIR
        )

    def load_default_template(
        self,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        stage = PromptStage(stage)
        definition_path = ensure_within_root(
            self.defaults_dir / f"{stage.value}.json",
            self.defaults_dir,
        )
        definition = _read_json(definition_path)
        _reject_unknown_fields(
            definition,
            {
                "schema_version",
                "prompt_revision_id",
                "stage",
                "created_at",
                "name",
                "description",
                "system_template",
                "system_template_file",
                "user_template",
                "user_template_file",
                "variable_schema",
                "metadata",
            },
            "default prompt",
        )
        _require_prompt_schema(definition.get("schema_version"))
        definition_stage = PromptStage(_require_string(definition, "stage"))
        if definition_stage != stage:
            raise PromptIntegrityError(
                f"default prompt stage does not match file: {definition_path}"
            )
        system_template = _load_default_template_text(
            definition,
            "system_template",
            "system_template_file",
            definition_path.parent,
            self.defaults_dir,
        )
        user_template = _load_default_template_text(
            definition,
            "user_template",
            "user_template_file",
            definition_path.parent,
            self.defaults_dir,
        )
        variable_schema = definition.get("variable_schema")
        if not isinstance(variable_schema, dict):
            raise PromptIntegrityError(
                f"default variable_schema must be an object: {definition_path}"
            )
        name = _require_string(definition, "name")
        description = _require_string(definition, "description")
        revision = PromptTemplateRevision(
            schema_version=PROMPT_SCHEMA_VERSION,
            prompt_revision_id=_require_string(
                definition,
                "prompt_revision_id",
            ),
            stage=stage,
            scope=PromptScope.DEFAULT,
            topic_id=None,
            parent_revision_id=None,
            created_at=_require_string(definition, "created_at"),
            name=name,
            description=description,
            system_template=system_template,
            user_template=user_template,
            variable_schema=variable_schema,
            content_sha256=calculate_template_sha256(
                stage=stage,
                scope=PromptScope.DEFAULT,
                topic_id=None,
                name=name,
                description=description,
                system_template=system_template,
                user_template=user_template,
                variable_schema=variable_schema,
            ),
            metadata=dict(definition.get("metadata") or {}),
        )
        return revision

    def save_revision(self, revision: PromptTemplateRevision) -> Path:
        if revision.scope == PromptScope.DEFAULT:
            raise PromptIntegrityError("built-in default prompts are read-only")
        revisions_root = self.revisions_root(
            revision.scope,
            revision.stage,
            topic_id=revision.topic_id,
        )
        revisions_root.mkdir(parents=True, exist_ok=True)
        revision_dir = ensure_within_root(
            revisions_root / revision.prompt_revision_id,
            self.data_dir,
        )
        try:
            revision_dir.mkdir()
        except FileExistsError as exc:
            raise FileExistsError(
                "Prompt template revision already exists: "
                f"{revision.prompt_revision_id}"
            ) from exc
        path = revision_dir / "revision.json"
        try:
            return atomic_write_json(path, revision.to_dict())
        except Exception:
            if path.exists():
                path.unlink()
            try:
                revision_dir.rmdir()
            except OSError:
                pass
            raise

    def load_revision(
        self,
        scope: PromptScope,
        stage: PromptStage,
        prompt_revision_id: str,
        *,
        topic_id: str | None = None,
    ) -> PromptTemplateRevision:
        scope = PromptScope(scope)
        if scope == PromptScope.DEFAULT:
            revision = self.load_default_template(stage)
            if revision.prompt_revision_id != prompt_revision_id:
                raise PromptIntegrityError(
                    f"default prompt revision not found: {prompt_revision_id}"
                )
            return revision
        path = self.revision_path(
            scope,
            stage,
            prompt_revision_id,
            topic_id=topic_id,
        )
        revision = PromptTemplateRevision.from_dict(_read_json(path))
        if (
            revision.scope != scope
            or revision.stage != PromptStage(stage)
            or revision.topic_id != topic_id
            or revision.prompt_revision_id != prompt_revision_id
        ):
            raise PromptIntegrityError(
                f"prompt revision identity does not match storage path: {path}"
            )
        return revision

    def list_revisions(
        self,
        scope: PromptScope,
        stage: PromptStage,
        *,
        topic_id: str | None = None,
    ) -> list[PromptTemplateRevision]:
        scope = PromptScope(scope)
        if scope == PromptScope.DEFAULT:
            return [self.load_default_template(stage)]
        root = self.revisions_root(scope, stage, topic_id=topic_id)
        if not root.exists():
            return []
        if not root.is_dir():
            raise PromptIntegrityError(
                f"prompt revision root is not a directory: {root}"
            )
        revisions: list[PromptTemplateRevision] = []
        for revision_dir in sorted(root.iterdir()):
            if not revision_dir.is_dir() or revision_dir.name.startswith("."):
                continue
            path = ensure_within_root(
                revision_dir / "revision.json",
                self.data_dir,
            )
            if not path.is_file():
                raise PromptIntegrityError(
                    f"prompt revision is missing revision.json: {revision_dir}"
                )
            revisions.append(
                self.load_revision(
                    scope,
                    stage,
                    revision_dir.name,
                    topic_id=topic_id,
                )
            )
        return sorted(revisions, key=_revision_sort_key)

    def save_selection(
        self,
        selection: PromptTemplateSelection,
    ) -> Path:
        path = self.selection_path(
            selection.scope,
            topic_id=selection.topic_id,
        )
        payload = self._load_selection_payload(path)
        payload["selections"][selection.stage.value] = selection.to_dict()
        return atomic_write_json(path, payload)

    def load_selection(
        self,
        scope: PromptScope,
        stage: PromptStage,
        *,
        topic_id: str | None = None,
    ) -> PromptTemplateSelection | None:
        path = self.selection_path(scope, topic_id=topic_id)
        if not path.exists():
            return None
        payload = self._load_selection_payload(path)
        selection_data = payload["selections"].get(PromptStage(stage).value)
        if selection_data is None:
            return None
        selection = PromptTemplateSelection.from_dict(selection_data)
        if (
            selection.scope != PromptScope(scope)
            or selection.stage != PromptStage(stage)
            or selection.topic_id != topic_id
        ):
            raise PromptIntegrityError(
                f"prompt selection identity does not match storage path: {path}"
            )
        return selection

    def reset_selection(
        self,
        scope: PromptScope,
        stage: PromptStage,
        *,
        topic_id: str | None = None,
    ) -> Path:
        path = self.selection_path(scope, topic_id=topic_id)
        payload = self._load_selection_payload(path)
        payload["selections"].pop(PromptStage(stage).value, None)
        return atomic_write_json(path, payload)

    def persist_rendered_prompt(
        self,
        rendered: RenderedPrompt,
    ) -> tuple[Path, Path, Path, Path]:
        render_dir = self.rendered_prompt_root(rendered)
        metadata_path = render_dir / "rendered_prompt.json"
        system_path = render_dir / "system.txt"
        user_path = render_dir / "user.txt"
        combined_path = render_dir / "combined.txt"
        atomic_publish_directory(
            render_dir,
            lambda staging: _write_rendered_prompt_files(
                staging,
                rendered,
            ),
            replace_existing=False,
        )
        return metadata_path, system_path, user_path, combined_path

    def load_rendered_prompt(
        self,
        topic_id: str,
        generation_run_id: str,
        stage: PromptStage,
        rendered_prompt_id: str,
    ) -> RenderedPrompt:
        root = self.rendered_stage_root(
            topic_id,
            generation_run_id,
            stage,
        )
        path = ensure_within_root(
            root / rendered_prompt_id / "rendered_prompt.json",
            self.output_dir,
        )
        rendered = RenderedPrompt.from_dict(_read_json(path))
        if (
            rendered.topic_id != topic_id
            or rendered.generation_run_id != generation_run_id
            or rendered.stage != PromptStage(stage)
            or rendered.rendered_prompt_id != rendered_prompt_id
        ):
            raise PromptIntegrityError(
                f"rendered prompt identity does not match storage path: {path}"
            )
        render_dir = path.parent
        expected_files = {
            "system.txt": rendered.system_text,
            "user.txt": rendered.user_text,
            "combined.txt": rendered.combined_text,
        }
        for filename, expected_text in expected_files.items():
            text_path = ensure_within_root(
                render_dir / filename,
                self.output_dir,
            )
            if not text_path.is_file():
                raise PromptIntegrityError(
                    f"rendered prompt file is missing: {text_path}"
                )
            if text_path.read_text(encoding="utf-8") != expected_text:
                raise PromptIntegrityError(
                    f"rendered prompt file does not match metadata: {text_path}"
                )
        return rendered

    def revision_path(
        self,
        scope: PromptScope,
        stage: PromptStage,
        prompt_revision_id: str,
        *,
        topic_id: str | None = None,
    ) -> Path:
        _validate_path_id(prompt_revision_id, "prompt_revision_id")
        path = (
            self.revisions_root(scope, stage, topic_id=topic_id)
            / prompt_revision_id
            / "revision.json"
        )
        return ensure_within_root(path, self.data_dir)

    def revisions_root(
        self,
        scope: PromptScope,
        stage: PromptStage,
        *,
        topic_id: str | None = None,
    ) -> Path:
        scope = PromptScope(scope)
        stage = PromptStage(stage)
        if scope == PromptScope.DEFAULT:
            raise PromptIntegrityError(
                "built-in defaults do not use a revision directory"
            )
        if scope == PromptScope.GLOBAL:
            if topic_id is not None:
                raise PromptIntegrityError(
                    "global prompt scope must not define topic_id"
                )
            root = self._global_root() / "stages" / stage.value / "revisions"
        else:
            topic_root = self._topic_prompt_root(_require_topic_id(topic_id))
            root = topic_root / "overrides" / stage.value / "revisions"
        return ensure_within_root(root, self.data_dir)

    def selection_path(
        self,
        scope: PromptScope,
        *,
        topic_id: str | None = None,
    ) -> Path:
        scope = PromptScope(scope)
        if scope == PromptScope.GLOBAL:
            if topic_id is not None:
                raise PromptIntegrityError(
                    "global prompt scope must not define topic_id"
                )
            path = self._global_root() / "selections.json"
        elif scope == PromptScope.TOPIC:
            path = (
                self._topic_prompt_root(_require_topic_id(topic_id))
                / "selections.json"
            )
        else:
            raise PromptIntegrityError(
                "built-in defaults do not use selections"
            )
        return ensure_within_root(path, self.data_dir)

    def rendered_prompt_root(self, rendered: RenderedPrompt) -> Path:
        root = self.rendered_stage_root(
            rendered.topic_id,
            rendered.generation_run_id,
            rendered.stage,
        )
        return ensure_within_root(
            root / rendered.rendered_prompt_id,
            self.output_dir,
        )

    def rendered_stage_root(
        self,
        topic_id: str,
        generation_run_id: str,
        stage: PromptStage,
    ) -> Path:
        topic_id = validate_topic_id(topic_id)
        _validate_path_id(generation_run_id, "generation_run_id")
        stage = PromptStage(stage)
        topic_root = ensure_within_root(
            self.output_dir / topic_id,
            self.output_dir,
        )
        root = (
            topic_root
            / "text_factory"
            / "prompts"
            / "rendered"
            / generation_run_id
            / stage.value
        )
        return ensure_within_root(root, self.output_dir)

    def _global_root(self) -> Path:
        return ensure_within_root(
            self.data_dir / GLOBAL_PROMPTS_DIR_NAME / "global",
            self.data_dir,
        )

    def _topic_prompt_root(self, topic_id: str) -> Path:
        topic_id = validate_topic_id(topic_id)
        return ensure_within_root(
            self.data_dir / topic_id / "prompts",
            self.data_dir,
        )

    @staticmethod
    def _load_selection_payload(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {
                "schema_version": PROMPT_SCHEMA_VERSION,
                "selections": {},
            }
        payload = _read_json(path)
        _require_prompt_schema(payload.get("schema_version"))
        selections = payload.get("selections")
        if not isinstance(selections, dict):
            raise PromptIntegrityError(
                f"prompt selections must be an object: {path}"
            )
        unknown = sorted(
            key for key in payload if key not in {"schema_version", "selections"}
        )
        if unknown:
            raise PromptIntegrityError(
                f"unknown prompt selection fields: {', '.join(unknown)}"
            )
        return {
            "schema_version": PROMPT_SCHEMA_VERSION,
            "selections": dict(selections),
        }


def _load_default_template_text(
    definition: dict[str, Any],
    inline_field: str,
    file_field: str,
    definition_dir: Path,
    defaults_root: Path,
) -> str:
    inline = definition.get(inline_field)
    filename = definition.get(file_field)
    if isinstance(inline, str) and filename is None:
        return inline
    if inline is None and isinstance(filename, str) and filename:
        path = ensure_within_root(definition_dir / filename, defaults_root)
        if not path.is_file():
            raise PromptIntegrityError(
                f"default prompt template file not found: {path}"
            )
        return path.read_text(encoding="utf-8")
    raise PromptIntegrityError(
        f"default prompt must define exactly one of "
        f"{inline_field} or {file_field}"
    )


def _revision_sort_key(
    revision: PromptTemplateRevision,
) -> tuple[datetime, str]:
    created_at = datetime.fromisoformat(
        revision.created_at.replace("Z", "+00:00")
    )
    return created_at, revision.prompt_revision_id


def _require_prompt_schema(value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnsupportedPromptSchemaError(
            "schema_version must be an integer"
        )
    if value != PROMPT_SCHEMA_VERSION:
        raise UnsupportedPromptSchemaError(
            f"unsupported prompt schema_version: {value}"
        )


def _require_string(data: dict[str, Any], field_name: str) -> str:
    value = data.get(field_name)
    if not isinstance(value, str):
        raise PromptIntegrityError(f"{field_name} must be a string")
    return value


def _reject_unknown_fields(
    data: dict[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    if not isinstance(data, dict):
        raise PromptIntegrityError(f"{label} must be an object")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise PromptIntegrityError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )


def _require_topic_id(value: str | None) -> str:
    if value is None:
        raise PromptIntegrityError("topic prompt scope requires topic_id")
    return validate_topic_id(value)


def _validate_path_id(value: str, field_name: str) -> str:
    from core.infrastructure.storage.artifact_paths import validate_storage_id

    try:
        return validate_storage_id(value, field_name)
    except (TypeError, ValueError) as exc:
        raise PromptIntegrityError(str(exc)) from exc


def _write_rendered_prompt_files(
    staging_dir: Path,
    rendered: RenderedPrompt,
) -> None:
    (staging_dir / "rendered_prompt.json").write_text(
        json.dumps(
            rendered.to_dict(),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (staging_dir / "system.txt").write_text(
        rendered.system_text,
        encoding="utf-8",
    )
    (staging_dir / "user.txt").write_text(
        rendered.user_text,
        encoding="utf-8",
    )
    (staging_dir / "combined.txt").write_text(
        rendered.combined_text,
        encoding="utf-8",
    )


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Prompt JSON file not found: {path}")
    if not path.is_file():
        raise PromptIntegrityError(f"Prompt JSON path is not a file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PromptIntegrityError(
            f"Invalid prompt JSON {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise PromptIntegrityError(
            f"Prompt JSON must contain an object: {path}"
        )
    return value
