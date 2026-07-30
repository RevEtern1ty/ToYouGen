from __future__ import annotations

import sys

from core.pipeline.registry.products import DEFAULT_PRODUCT
from ui.backend.validation import (
    ARTIFACT_ACTIONS,
    CONFIG_ACTIONS,
    DELETE_TARGETS,
    QUALITY_ACTIONS,
    RUN_MODE_FLAGS,
    TOPIC_ACTIONS,
    ValidationError,
    validate_action,
    validate_artifact_action,
    validate_artifact_key,
    validate_artifact_path,
    validate_config_action,
    validate_config_key,
    validate_config_value,
    validate_delete_step,
    validate_delete_target,
    validate_diff_source,
    validate_diagnostic_action,
    validate_editable_artifact_key,
    validate_editable_state,
    validate_export_package_profile,
    validate_job_action,
    validate_job_id,
    validate_job_limit,
    validate_job_stream,
    validate_job_tail,
    validate_maintenance_action,
    validate_mode,
    validate_pipeline_step,
    validate_product,
    validate_prompt_action,
    validate_prompt_purpose,
    validate_queue_action,
    validate_quality_action,
    validate_regenerate_action,
    validate_revision_id,
    validate_run_step_range,
    validate_optional_topic_name,
    validate_topic_package_action,
    validate_topic_name,
    validate_workspace_relative_path,
)


def base_command() -> list[str]:
    return [sys.executable, "-m", "cli.main"]


def build_topic_command(action: str, topic: str | None = None, overwrite: bool = False) -> list[str]:
    action = validate_action(action, TOPIC_ACTIONS)
    command = [*base_command(), action]

    if action != "list":
        command.append(validate_topic_name(topic or ""))

    if action == "init" and overwrite:
        command.append("--overwrite")

    return command


def build_topic_package_command(
    package_action: str,
    *,
    topic: str | None = None,
    file_path: str | None = None,
    directory: str | None = None,
    include_output: bool = False,
    yes: bool = False,
    json_output: bool = False,
) -> list[str]:
    package_action = validate_topic_package_action(package_action)
    command = [*base_command(), "topic", package_action]

    if package_action in {"export", "backup"}:
        command.append(validate_topic_name(topic or ""))
        if package_action == "export":
            command.extend(["--file", validate_workspace_relative_path(file_path or "")])
        else:
            command.extend(["--dir", validate_workspace_relative_path(directory or "backups")])
        if include_output:
            command.append("--include-output")
    elif package_action in {"import", "restore"}:
        command.extend(["--file", validate_workspace_relative_path(file_path or "")])
        target_topic = validate_optional_topic_name(topic)
        if target_topic:
            command.extend(["--topic", target_topic])
        if yes:
            command.append("--yes")
    else:
        raise ValidationError(f"Unsupported topic package action: {package_action}")

    if json_output:
        command.append("--json")

    return command


def build_export_package_command(
    topic: str,
    *,
    package_action: str = "package",
    directory: str = "",
    profile: str,
    allow_missing: bool = False,
    yes: bool = False,
    json_output: bool = False,
) -> list[str]:
    action = str(package_action or "").strip()
    if action == "build":
        action = "package"
    if action not in {"package", "readiness"}:
        raise ValidationError(f"Unsupported export package action: {package_action}")

    command = [
        *base_command(),
        "export",
        action,
        validate_topic_name(topic),
    ]

    if action == "package":
        command.extend(["--dir", validate_workspace_relative_path(directory)])

    command.extend(["--profile", validate_export_package_profile(profile)])

    if allow_missing:
        command.append("--allow-missing")
    if yes:
        command.append("--yes")
    if json_output:
        command.append("--json")

    return command


def build_job_command(
    job_action: str,
    *,
    job_id: str | None = None,
    limit: int | str | None = None,
    stream: str | None = None,
    tail: int | str | None = None,
    yes: bool = False,
    json_output: bool = False,
) -> list[str]:
    job_action = validate_job_action(job_action)
    command = [*base_command(), "job", job_action]

    if job_action == "list":
        command.extend(["--limit", str(validate_job_limit(limit))])
    elif job_action == "status":
        command.append(validate_job_id(job_id or ""))
    elif job_action == "logs":
        command.append(validate_job_id(job_id or ""))
        command.extend(["--stream", validate_job_stream(stream or "all")])
        tail_value = validate_job_tail(tail)
        if tail_value is not None:
            command.extend(["--tail", str(tail_value)])
    elif job_action == "cancel":
        command.append(validate_job_id(job_id or ""))
    elif job_action == "retry":
        command.append(validate_job_id(job_id or ""))
        if yes:
            command.append("--yes")
    else:
        raise ValidationError(f"Unsupported job action: {job_action}")

    if json_output:
        command.append("--json")

    return command


def build_maintenance_command(
    maintenance_action: str,
    topic: str,
    *,
    product: str | None = None,
    step: str | None = None,
    artifact_key: str | None = None,
    mock: bool = True,
) -> list[str]:
    maintenance_action = validate_maintenance_action(maintenance_action)
    topic = validate_topic_name(topic)

    if maintenance_action == "clean_step":
        return [*base_command(), "clean", topic, "--step", validate_delete_step(step or "")]

    if maintenance_action == "clean_all":
        return [*base_command(), "clean", topic, "--all"]

    if maintenance_action == "update_step":
        command = [
            *base_command(),
            "update",
            topic,
            "--step",
            validate_delete_step(step or ""),
            "--product",
            validate_product(product),
        ]
        if mock:
            command.append("--mock")
        return command

    if maintenance_action == "update_file":
        command = [
            *base_command(),
            "update-file",
            topic,
            "--file",
            validate_artifact_key(artifact_key or ""),
            "--product",
            validate_product(product),
        ]
        if mock:
            command.append("--mock")
        return command

    if maintenance_action in {"lock_step", "unlock_step"}:
        command_name = "lock" if maintenance_action == "lock_step" else "unlock"
        return [
            *base_command(),
            command_name,
            topic,
            "--step",
            validate_pipeline_step(step or ""),
        ]

    if maintenance_action in {"lock_artifact", "unlock_artifact"}:
        command_name = "lock" if maintenance_action == "lock_artifact" else "unlock"
        return [
            *base_command(),
            command_name,
            topic,
            "--artifact",
            validate_artifact_key(artifact_key or ""),
        ]

    if maintenance_action == "locks":
        return [*base_command(), "locks", topic]

    raise ValidationError(f"Unsupported maintenance action: {maintenance_action}")


def build_queue_command(
    queue_action: str,
    *,
    topic: str | None = None,
    product: str | None = None,
    mock: bool = True,
) -> list[str]:
    queue_action = validate_queue_action(queue_action)
    command = [*base_command(), "queue", queue_action]

    if queue_action == "add":
        command.append(validate_topic_name(topic or ""))
    elif queue_action == "run":
        command.extend(["--product", validate_product(product)])
        if mock:
            command.append("--mock")
    elif queue_action not in {"list", "clear"}:
        raise ValidationError(f"Unsupported queue action: {queue_action}")

    return command


def build_diagnostic_command(
    diagnostic_action: str,
    *,
    topic: str | None = None,
    product: str | None = None,
    strict: bool = False,
    json_output: bool = False,
) -> list[str]:
    diagnostic_action = validate_diagnostic_action(diagnostic_action)

    if diagnostic_action == "doctor":
        command = [*base_command(), "doctor"]
        if json_output:
            command.append("--json")
        if strict:
            command.append("--strict")
        return command

    if diagnostic_action == "inspect":
        return [
            *base_command(),
            "inspect",
            validate_topic_name(topic or ""),
            "--product",
            validate_product(product),
        ]

    raise ValidationError(f"Unsupported diagnostic action: {diagnostic_action}")


def build_run_command(
    topic: str,
    mode: str,
    product: str | None,
    *,
    from_step: str | None = None,
    until_step: str | None = None,
) -> list[str]:
    mode = validate_mode(mode)
    command = [*base_command(), "run", validate_topic_name(topic), *RUN_MODE_FLAGS[mode]]
    product = validate_product(product)
    command.extend(["--product", product])
    from_step, until_step = validate_run_step_range(from_step, until_step)
    if from_step:
        command.extend(["--from-step", from_step])
    if until_step:
        command.extend(["--until-step", until_step])
    return command


def build_artifact_command(
    artifact_action: str,
    topic: str | None = None,
    *,
    product: str | None = None,
    artifact_key: str | None = None,
    file_path: str | None = None,
    from_source: str | None = None,
    revision_id: str | None = None,
    state: str | None = None,
    to_source: str | None = None,
    json_output: bool = False,
) -> list[str]:
    artifact_action = validate_artifact_action(artifact_action)
    command = [*base_command(), "artifact", artifact_action]

    if artifact_action == "tree":
        command.extend(["--product", validate_product(product)])
    elif artifact_action in {"current", "stale"}:
        command.append(validate_topic_name(topic or ""))
        command.extend(["--product", validate_product(product)])
    elif artifact_action == "thumbnail":
        command.append(validate_topic_name(topic or ""))
        command.extend(["--file", validate_workspace_relative_path(file_path or "")])
    elif artifact_action == "import":
        command.append(validate_topic_name(topic or ""))
        command.append(validate_editable_artifact_key(artifact_key or ""))
        command.extend(["--to", validate_editable_state(state or "")])
        command.extend(["--file", validate_workspace_relative_path(file_path or "")])
    elif artifact_action == "approve":
        command.append(validate_topic_name(topic or ""))
        command.append(validate_editable_artifact_key(artifact_key or ""))
    elif artifact_action == "diff":
        command.append(validate_topic_name(topic or ""))
        command.append(validate_editable_artifact_key(artifact_key or ""))
        command.extend(["--from", validate_diff_source(from_source or "")])
        command.extend(["--to", validate_diff_source(to_source or "")])
    elif artifact_action == "publish":
        command.append(validate_topic_name(topic or ""))
        command.append(validate_editable_artifact_key(artifact_key or ""))
        command.extend(["--from", validate_editable_state(state or "")])
        command.extend(["--product", validate_product(product or DEFAULT_PRODUCT)])
    elif artifact_action == "history":
        command.append(validate_topic_name(topic or ""))
        command.append(validate_editable_artifact_key(artifact_key or ""))
    elif artifact_action == "restore":
        command.append(validate_topic_name(topic or ""))
        command.append(validate_editable_artifact_key(artifact_key or ""))
        command.append(validate_revision_id(revision_id or ""))
        command.extend(["--to", validate_editable_state(state or "")])
    else:
        raise ValidationError(f"Unsupported artifact action: {artifact_action}")

    if json_output:
        command.append("--json")

    return command


def build_quality_command(
    quality_action: str,
    topic: str,
    *,
    json_output: bool = False,
    strict: bool = False,
) -> list[str]:
    quality_action = validate_quality_action(quality_action)
    command = [*base_command(), "quality", quality_action, validate_topic_name(topic)]

    if json_output:
        command.append("--json")
    if strict:
        command.append("--strict")

    return command


def build_config_command(
    config_action: str,
    topic: str,
    *,
    key: str | None = None,
    value: str | None = None,
    json_output: bool = False,
) -> list[str]:
    config_action = validate_config_action(config_action)
    command = [*base_command(), "config", config_action, validate_topic_name(topic)]

    if config_action == "set":
        command.append(validate_config_key(key or ""))
        command.append(validate_config_value(value or ""))
    elif key or value:
        raise ValidationError("Config key/value are only supported for config set.")

    if json_output:
        command.append("--json")

    return command


def build_prompt_command(
    prompt_action: str,
    topic: str,
    purpose: str,
    *,
    file_path: str | None = None,
    revision_id: str | None = None,
    json_output: bool = False,
) -> list[str]:
    prompt_action = validate_prompt_action(prompt_action)
    command = [
        *base_command(),
        "prompt",
        prompt_action,
        validate_topic_name(topic),
        validate_prompt_purpose(purpose),
    ]

    if prompt_action in {"import", "export"}:
        command.extend(["--file", validate_workspace_relative_path(file_path or "")])
    elif prompt_action == "restore":
        command.append(validate_revision_id(revision_id or ""))
    elif prompt_action not in {"history", "validate", "diff"}:
        raise ValidationError(f"Unsupported prompt action: {prompt_action}")

    if json_output:
        command.append("--json")

    return command


def build_regenerate_command(
    regenerate_action: str,
    topic: str,
    artifact_key: str,
    *,
    product: str | None,
    plan: bool = False,
    json_output: bool = False,
    mock: bool = True,
    fail_fast: bool | None = None,
) -> list[str]:
    regenerate_action = validate_regenerate_action(regenerate_action)
    command = [
        *base_command(),
        "regenerate",
        regenerate_action,
        validate_topic_name(topic),
        validate_artifact_key(artifact_key),
        "--product",
        validate_product(product),
    ]

    if plan:
        command.append("--plan")
    if json_output:
        command.append("--json")
    if mock:
        command.append("--mock")
    if fail_fast is True:
        command.append("--fail-fast")
    elif fail_fast is False:
        command.append("--no-fail-fast")

    return command


def build_delete_command(
    target: str,
    topic: str,
    *,
    artifact_path: str | None = None,
    step: str | None = None,
    yes: bool = False,
    force: bool = False,
    dry_run: bool = False,
) -> list[str]:
    target = validate_delete_target(target)
    topic = validate_topic_name(topic)
    command = [*base_command(), "delete", target, topic]

    if target in {"topic", "data", "output"}:
        if not yes and not dry_run:
            raise ValidationError(f"Delete {target} requires confirmation.")
        if yes:
            command.append("--yes")

    if target == "artifact":
        command.extend(["--path", validate_artifact_path(artifact_path or "")])

    if target == "step":
        command.extend(["--step", validate_delete_step(step or "")])

    if force:
        if target not in {"artifact", "step"}:
            raise ValidationError("--force is only supported for artifact and step deletes.")
        command.append("--force")

    if dry_run:
        if target not in DELETE_TARGETS:
            raise ValidationError("Unsupported dry-run delete target.")
        command.append("--dry-run")

    return command
