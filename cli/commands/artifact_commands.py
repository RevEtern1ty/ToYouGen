from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.artifacts.artifacts import (
    ARTIFACTS_BY_KEY,
    AUDIO_META_PATH,
    AUDIO_PATH,
    CLAIMS_PATH,
    FACTS_PATH,
    IMAGES_DIR,
    MARKDOWN_PATH,
    METADATA_PATH,
    OUTLINE_PATH,
    PDF_PATH,
    SCENE_SCRIPTS_PATH,
    SCENES_PATH,
    SCRIPT_FACT_REPORT_PATH,
    SCRIPT_PATH,
    SCRIPT_VALIDATION_PATH,
    SHORTS_DIR,
    VIDEO_PATH,
)
from exceptions.validation import ValidationError


def handle_artifact(args) -> int:
    if args.artifact_cmd == "tree":
        payload = _artifact_tree_payload(args.product)
        _print_json_or_human(payload, getattr(args, "json", False), _format_artifact_tree)
        return 0

    if args.artifact_cmd == "current":
        payload = _current_artifacts_payload(args.topic, args.product)
        _print_json_or_human(payload, getattr(args, "json", False), _format_current_artifacts)
        return 0

    if args.artifact_cmd == "stale":
        payload = _stale_artifacts_payload(args.topic, args.product)
        _print_json_or_human(payload, getattr(args, "json", False), _format_stale_artifacts)
        return 0

    from core.infrastructure.storage.approval_store import ApprovalStore
    from core.infrastructure.storage.draft_store import DraftStore
    from core.infrastructure.storage.revision_store import RevisionStore

    revision_store = RevisionStore(OUTPUT_DIR)
    draft_store = DraftStore(OUTPUT_DIR)
    approval_store = ApprovalStore(OUTPUT_DIR)
    artifact_ref = _artifact_ref(args)

    if args.artifact_cmd == "revisions":
        revisions = revision_store.list_revisions(args.topic, artifact_ref)
        _print_json({"revisions": [revision.to_dict() for revision in revisions]})
        return 0

    if args.artifact_cmd == "compare":
        from core.application.artifacts.compare_service import ArtifactCompareService

        result = ArtifactCompareService(revision_store).compare_revisions(
            args.topic,
            artifact_ref,
            args.left,
            args.right,
        )
        _print_json(result.to_dict())
        return 0

    if args.artifact_cmd == "draft":
        if args.draft_cmd == "get":
            draft = draft_store.load_current_draft(args.topic, artifact_ref)
            _print_json(draft.to_dict())
            return 0
        if args.draft_cmd == "save":
            payload = _read_artifact_payload(args.kind, args.file)
            base_revision_id = args.base_revision or payload.get("base_revision_id")
            base_sha256 = args.base_sha or payload.get("base_sha256")
            if not base_revision_id or not base_sha256:
                raise ValidationError(
                    "artifact draft save requires base_revision_id and base_sha256"
                )
            content = payload["content"] if "content" in payload else payload
            editor_state = payload.get("editor_state") if isinstance(payload, dict) else None
            from core.application.artifacts.draft_service import ArtifactDraftService

            draft = ArtifactDraftService(draft_store, revision_store).save_current_draft(
                args.topic,
                artifact_ref,
                base_revision_id=str(base_revision_id),
                base_sha256=str(base_sha256),
                content=content,
                editor_state=_optional_mapping(editor_state),
            )
            _print_json(draft.to_dict())
            return 0

    if args.artifact_cmd == "approve":
        from core.application.artifacts.approval_service import ApprovalService
        from core.domain.artifacts.approval import ApprovalTargetKind
        from core.domain.artifacts.draft import DRAFT_CURRENT_ID

        service = ApprovalService(approval_store, revision_store, draft_store)
        target_kind = ApprovalTargetKind(args.target)
        if target_kind == ApprovalTargetKind.REVISION:
            if not args.id:
                raise ValidationError("artifact approve --target revision requires --id")
            approval = service.approve_revision(
                args.topic,
                artifact_ref,
                args.id,
                comment=args.comment,
            )
        else:
            if args.id and args.id != DRAFT_CURRENT_ID:
                raise ValidationError(f"draft target id must be {DRAFT_CURRENT_ID}")
            approval = service.approve_current_draft(
                args.topic,
                artifact_ref,
                comment=args.comment,
            )
        _print_json(approval.to_dict())
        return 0

    if args.artifact_cmd == "restore":
        from core.application.artifacts.restore_service import ArtifactRestoreService

        revision, approval = ArtifactRestoreService(
            revision_store,
            approval_store,
            draft_store,
        ).restore_revision(
            args.topic,
            artifact_ref,
            args.revision,
            approve=not args.no_approve,
            comment=args.comment,
        )
        _print_json(
            {
                "revision": revision.to_dict(),
                "approval": approval.to_dict() if approval else None,
            }
        )
        return 0

    return 2


def _artifact_ref(args) -> ArtifactRef:
    return ArtifactRef(ArtifactKind(args.kind), item_id=getattr(args, "item_id", None))


def _read_artifact_payload(kind: str, path_value: str) -> Any:
    path = Path(path_value)
    if ArtifactKind(kind) == ArtifactKind.FINAL_SCRIPT and path.suffix.lower() != ".json":
        return {"content": path.read_text(encoding="utf-8")}

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValidationError(f"Artifact JSON file must contain an object: {path}")
    return data


def _optional_mapping(value: object) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValidationError("editor_state must be an object")
    return value


def _print_json(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _print_json_or_human(data: dict, as_json: bool, formatter) -> None:
    if as_json:
        _print_json(data)
        return
    print(formatter(data))


def _artifact_tree_payload(product: str) -> dict:
    return {"product": product, "steps": _pipeline_step_payloads(product)}


def _current_artifacts_payload(topic: str, product: str) -> dict:
    from core.service.topic_workspace_service import TopicWorkspaceService

    workspace = TopicWorkspaceService(OUTPUT_DIR).load_workspace(topic).to_dict()
    return {
        "topic": workspace["topic"],
        "product": product,
        "workspace": workspace,
        "legacy_artifacts": _legacy_artifact_statuses(topic, product),
    }


def _stale_artifacts_payload(topic: str, product: str) -> dict:
    current = _current_artifacts_payload(topic, product)
    editable = [
        artifact
        for artifact in current["workspace"]["artifacts"]
        if artifact.get("is_stale")
    ]
    legacy = [
        artifact
        for artifact in current["legacy_artifacts"]
        if artifact["status"] != "current"
    ]
    return {
        "topic": current["topic"],
        "product": product,
        "editable_stale": editable,
        "legacy_not_current": legacy,
        "has_stale": bool(editable or legacy),
    }


def _artifact_spec_payload(key: str) -> dict:
    spec = ARTIFACTS_BY_KEY[key]
    return {
        "key": spec.key,
        "path": spec.path,
        "kind": spec.kind,
        "producer": spec.producer,
    }


def _legacy_artifact_statuses(topic: str, product: str) -> list[dict]:
    topic_dir = OUTPUT_DIR / topic
    statuses = []
    for key in _product_artifact_keys(product):
        spec = ARTIFACTS_BY_KEY[key]
        path = topic_dir / spec.path
        status = _basic_artifact_status(path, spec.kind, spec.patterns)
        statuses.append(
            {
                **_artifact_spec_payload(key),
                "status": status,
                "exists": path.exists(),
                "path": str(path),
            }
        )
    return statuses


def _product_artifact_keys(product: str) -> list[str]:
    keys: list[str] = []
    seen = set()
    for step in _pipeline_step_payloads(product):
        for artifact in step["produces"]:
            key = artifact["key"]
            if key in ARTIFACTS_BY_KEY and key not in seen:
                keys.append(key)
                seen.add(key)
    return keys


def _pipeline_step_payloads(product: str) -> list[dict]:
    try:
        from core.pipeline.registry.step_registry import build_pipeline_steps
    except ModuleNotFoundError as exc:
        if exc.name != "yaml":
            raise
        return _lightweight_step_payloads(product)

    return [
        _step_payload(
            name=step.name,
            requires=step.requires,
            produces=step.produces,
            depends_on=step.depends_on,
        )
        for step in build_pipeline_steps(product)
    ]


def _step_payload(
    *,
    name: str,
    requires: list[str],
    produces: list[str],
    depends_on: list[str],
) -> dict:
    return {
        "name": name,
        "requires": list(requires),
        "produces": [
            _artifact_spec_payload(key)
            for key in produces
            if key in ARTIFACTS_BY_KEY
        ],
        "depends_on": list(depends_on),
    }


def _lightweight_step_payloads(product: str) -> list[dict]:
    groups = {
        "text": [_TEXT_STEPS],
        "video": [_TEXT_STEPS, _ASSET_STEPS, _VIDEO_STEPS],
        "etsy": [_TEXT_STEPS, _ETSY_STEPS],
        "all": [_TEXT_STEPS, _ASSET_STEPS, _VIDEO_STEPS, _ETSY_STEPS],
    }[product]
    steps = [step for group in groups for step in group]
    deduped = []
    seen = set()
    for step in steps:
        if step["name"] in seen:
            continue
        deduped.append(step)
        seen.add(step["name"])
    return deduped


def _basic_artifact_status(
    path: Path,
    kind: str,
    patterns: tuple[str, ...],
) -> str:
    if not path.exists():
        return "missing"
    if kind == "file":
        return "current" if path.is_file() and path.stat().st_size > 0 else "incomplete"
    if kind == "directory":
        if not path.is_dir():
            return "incomplete"
        if any(
            file_path.is_file() and file_path.stat().st_size > 0
            for pattern in patterns
            for file_path in path.glob(pattern)
        ):
            return "current"
        return "incomplete"
    return "unknown"


def _format_artifact_tree(data: dict) -> str:
    lines = [f"Artifact tree for product: {data['product']}"]
    for step in data["steps"]:
        produced = ", ".join(artifact["key"] for artifact in step["produces"]) or "-"
        requires = ", ".join(step["requires"]) or "-"
        lines.append(f"- {step['name']}: produces {produced}; requires {requires}")
    return "\n".join(lines)


def _format_current_artifacts(data: dict) -> str:
    lines = [f"Artifacts for topic '{data['topic']}' ({data['product']})"]
    lines.append("Editable artifacts:")
    for artifact in data["workspace"]["artifacts"]:
        ref = artifact["artifact_ref"]
        label = ref["kind"] if not ref.get("item_id") else f"{ref['kind']}/{ref['item_id']}"
        state = "stale" if artifact["is_stale"] else "current"
        lines.append(f"- {label}: {state}, revisions={artifact['revision_count']}")
    lines.append("Legacy artifacts:")
    for artifact in data["legacy_artifacts"]:
        lines.append(f"- {artifact['key']}: {artifact['status']} ({artifact['path']})")
    return "\n".join(lines)


def _format_stale_artifacts(data: dict) -> str:
    lines = [f"Stale artifacts for topic '{data['topic']}' ({data['product']})"]
    if not data["has_stale"]:
        return "\n".join([*lines, "- none"])
    for artifact in data["editable_stale"]:
        ref = artifact["artifact_ref"]
        label = ref["kind"] if not ref.get("item_id") else f"{ref['kind']}/{ref['item_id']}"
        lines.append(f"- editable {label}: stale")
    for artifact in data["legacy_not_current"]:
        lines.append(f"- legacy {artifact['key']}: {artifact['status']}")
    return "\n".join(lines)


_TEXT_STEPS = [
    _step_payload(name="validate_topic", requires=[], produces=[], depends_on=[]),
    _step_payload(name="fact_check", requires=[], produces=[FACTS_PATH], depends_on=[]),
    _step_payload(
        name="generate_outline",
        requires=[FACTS_PATH],
        produces=[OUTLINE_PATH],
        depends_on=["fact_check"],
    ),
    _step_payload(
        name="generate_scenes",
        requires=[OUTLINE_PATH, FACTS_PATH],
        produces=[SCENES_PATH],
        depends_on=["generate_outline"],
    ),
    _step_payload(
        name="generate_scene_scripts",
        requires=[OUTLINE_PATH, SCENES_PATH, FACTS_PATH],
        produces=[SCENE_SCRIPTS_PATH],
        depends_on=["generate_scenes"],
    ),
    _step_payload(
        name="assemble_script",
        requires=[OUTLINE_PATH, SCENE_SCRIPTS_PATH],
        produces=[SCRIPT_PATH],
        depends_on=["generate_scene_scripts"],
    ),
    _step_payload(
        name="validate_script",
        requires=[SCRIPT_PATH],
        produces=[SCRIPT_VALIDATION_PATH],
        depends_on=["assemble_script"],
    ),
    _step_payload(
        name="fact_check_script",
        requires=[SCRIPT_PATH, SCRIPT_VALIDATION_PATH, FACTS_PATH],
        produces=[CLAIMS_PATH, SCRIPT_FACT_REPORT_PATH],
        depends_on=["validate_script"],
    ),
]

_ASSET_STEPS = [
    _step_payload(
        name="tts_generate",
        requires=[SCRIPT_PATH, SCRIPT_VALIDATION_PATH],
        produces=[AUDIO_PATH, AUDIO_META_PATH],
        depends_on=["validate_script"],
    ),
    _step_payload(
        name="generate_images",
        requires=[SCRIPT_PATH, SCRIPT_VALIDATION_PATH],
        produces=[IMAGES_DIR],
        depends_on=["validate_script"],
    ),
]

_VIDEO_STEPS = [
    _step_payload(
        name="generate_video",
        requires=[AUDIO_PATH, AUDIO_META_PATH, IMAGES_DIR],
        produces=[VIDEO_PATH],
        depends_on=["tts_generate", "generate_images"],
    ),
    _step_payload(
        name="generate_shorts",
        requires=[VIDEO_PATH],
        produces=[SHORTS_DIR],
        depends_on=["generate_video"],
    ),
    _step_payload(
        name="generate_metadata",
        requires=[SCRIPT_PATH, VIDEO_PATH],
        produces=[METADATA_PATH],
        depends_on=["generate_video"],
    ),
]

_ETSY_STEPS = [
    _step_payload(
        name="generate_markdown",
        requires=[SCRIPT_PATH, SCRIPT_VALIDATION_PATH],
        produces=[MARKDOWN_PATH],
        depends_on=["validate_script"],
    ),
    _step_payload(
        name="generate_pdf",
        requires=[SCRIPT_PATH, SCRIPT_VALIDATION_PATH, MARKDOWN_PATH],
        produces=[PDF_PATH],
        depends_on=["generate_markdown"],
    ),
]
