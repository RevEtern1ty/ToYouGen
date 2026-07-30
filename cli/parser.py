import argparse

from core.domain.statuses import ALLOWED_STATUSES
from core.domain.artifacts.revision import ArtifactKind
from core.domain.prompts.template import PromptStage
from core.infrastructure.logging.logger import log
from core.pipeline.registry.products import DEFAULT_PRODUCT, SUPPORTED_PRODUCTS
from core.pipeline.artifacts.artifacts import ALL_ARTIFACT_KEYS


class DeleteArgsError(Exception):
    pass


class DeleteArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        log(f"{self.prog}: {message}")
        raise DeleteArgsError


def build_delete_action_parser(prog: str) -> argparse.ArgumentParser:
    return DeleteArgumentParser(
        prog=f"python -m cli.main {prog}",
        add_help=True,
    )


def add_yes_dry_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--dry-run", action="store_true")


def parse_delete_args(
    parser: argparse.ArgumentParser,
    args: list[str],
) -> argparse.Namespace | None:
    try:
        return parser.parse_args(args)
    except DeleteArgsError:
        return None
    except SystemExit:
        return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ToYouGen CLI")

    sub = parser.add_subparsers(dest="command")

    # LOCK
    lock_parser = sub.add_parser("lock", help="Lock step or artifact")
    lock_parser.add_argument("topic")
    lock_parser.add_argument("--step")
    lock_parser.add_argument("--artifact")

    # UNLOCK
    unlock_parser = sub.add_parser("unlock", help="Unlock step or artifact")
    unlock_parser.add_argument("topic")
    unlock_parser.add_argument("--step")
    unlock_parser.add_argument("--artifact")

    # LOCKS LIST
    locks_parser = sub.add_parser("locks", help="Show locks for topic")
    locks_parser.add_argument("topic")

    # UPDATE
    update_parser = sub.add_parser(
        "update",
        help="Rebuild specific step and dependent outputs")

    update_parser.add_argument("topic")
    update_parser.add_argument("--step", required=True)

    update_parser.add_argument("--mock", action="store_true")
    update_parser.add_argument(
        "--fail-fast",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    update_parser.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )

    update_file_parser = sub.add_parser(
        "update-file",
        help="Update a single artifact and rebuild dependent steps")

    update_file_parser.add_argument("topic", type=str)
    update_file_parser.add_argument("--file", required=True, help="Artifact name (e.g. script.txt)")
    update_file_parser.add_argument("--mock", action="store_true")
    update_file_parser.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )

    # CLEAN
    clean_parser = sub.add_parser("clean", help="Clean topic output or step artifacts")
    clean_parser.add_argument("topic", help="Topic id")

    clean_group = clean_parser.add_mutually_exclusive_group(required=True)
    clean_group.add_argument(
        "--step",
        help="Clean only artifacts produced by a specific step",)
    clean_group.add_argument(
        "--all",
        action="store_true",
        help="Clean full output directory for topic",)

    # INSPECT
    inspect_parser = sub.add_parser("inspect", help="Inspect topic before run")
    inspect_parser.add_argument("topic")
    inspect_parser.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )

    # QUEUE
    queue_parser = sub.add_parser("queue", help="Manage queue")
    queue_sub = queue_parser.add_subparsers(dest="queue_cmd")

    queue_add = queue_sub.add_parser("add")
    queue_add.add_argument("topic")

    queue_sub.add_parser("list")
    queue_run = queue_sub.add_parser("run")
    queue_run.add_argument("--mock", action="store_true")
    queue_run.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )
    queue_sub.add_parser("clear")

    # JOBS
    job_parser = sub.add_parser("job", help="Inspect UI/background job records")
    job_sub = job_parser.add_subparsers(dest="job_cmd")

    job_list = job_sub.add_parser("list", help="List recent jobs")
    job_list.add_argument("--json", action="store_true")
    job_list.add_argument("--limit", type=int, default=20)

    job_status = job_sub.add_parser("status", help="Show a job status")
    job_status.add_argument("job_id")
    job_status.add_argument("--json", action="store_true")

    job_logs = job_sub.add_parser("logs", help="Show job logs")
    job_logs.add_argument("job_id")
    job_logs.add_argument("--json", action="store_true")
    job_logs.add_argument("--stream", default="all", choices=("all", "stdout", "stderr"))
    job_logs.add_argument("--tail", type=int)

    job_cancel = job_sub.add_parser("cancel", help="Request cancellation for a job")
    job_cancel.add_argument("job_id")
    job_cancel.add_argument("--json", action="store_true")

    job_retry = job_sub.add_parser("retry", help="Retry a terminal job command")
    job_retry.add_argument("job_id")
    job_retry.add_argument("--yes", action="store_true")
    job_retry.add_argument("--json", action="store_true")

    # TOPIC PACKAGES
    topic_parser = sub.add_parser("topic", help="Import, export, and back up topic packages")
    topic_sub = topic_parser.add_subparsers(dest="topic_cmd")

    topic_export = topic_sub.add_parser("export", help="Export a topic data package")
    topic_export.add_argument("topic")
    topic_export.add_argument("--file", required=True)
    topic_export.add_argument("--include-output", action="store_true")
    topic_export.add_argument("--json", action="store_true")

    topic_backup = topic_sub.add_parser("backup", help="Create a timestamped topic backup")
    topic_backup.add_argument("topic")
    topic_backup.add_argument("--dir", default="backups")
    topic_backup.add_argument("--include-output", action="store_true")
    topic_backup.add_argument("--json", action="store_true")

    topic_import = topic_sub.add_parser("import", help="Import a topic package")
    topic_import.add_argument("--file", required=True)
    topic_import.add_argument("--topic")
    topic_import.add_argument("--yes", action="store_true")
    topic_import.add_argument("--json", action="store_true")

    topic_restore = topic_sub.add_parser("restore", help="Restore a topic backup")
    topic_restore.add_argument("--file", required=True)
    topic_restore.add_argument("--topic")
    topic_restore.add_argument("--yes", action="store_true")
    topic_restore.add_argument("--json", action="store_true")

    # HEALTH
    health_parser = sub.add_parser("health", help="Check topic health")
    health_parser.add_argument("topic")
    health_parser.add_argument("--product", choices=SUPPORTED_PRODUCTS)

    # PROJECTS
    project_parser = sub.add_parser("project", help="Manage text projects")
    project_sub = project_parser.add_subparsers(dest="project_cmd", required=True)
    project_create = project_sub.add_parser("create", help="Create a project")
    project_create.add_argument("topic")
    project_create.add_argument("--title")
    project_create.add_argument("--niche")
    project_create.add_argument("--cluster")
    project_create.add_argument("--episode", type=int)
    project_create.add_argument("--json", action="store_true")
    project_sub.add_parser("list", help="List projects").add_argument("--json", action="store_true")
    for action in ("inspect", "archive", "restore"):
        action_parser = project_sub.add_parser(action, help=f"{action.title()} a project")
        action_parser.add_argument("topic")
        action_parser.add_argument("--json", action="store_true")
    project_rename = project_sub.add_parser("rename", help="Rename a project")
    project_rename.add_argument("topic")
    project_rename.add_argument("new_topic")
    project_rename.add_argument("--title")
    project_rename.add_argument("--json", action="store_true")
    project_delete = project_sub.add_parser("delete", help="Delete a project and its files")
    project_delete.add_argument("topic")
    project_delete.add_argument("--yes", action="store_true")
    project_delete.add_argument("--dry-run", action="store_true")
    project_delete.add_argument("--json", action="store_true")

    # ARTIFACTS
    artifact_parser = sub.add_parser("artifact", help="Manage canonical artifacts")
    artifact_sub = artifact_parser.add_subparsers(dest="artifact_cmd", required=True)
    artifact_kinds = [kind.value for kind in ArtifactKind]

    artifact_tree = artifact_sub.add_parser("tree", help="Show the artifact dependency tree")
    artifact_tree.add_argument("--json", action="store_true")
    for action, help_text in (
        ("current", "Resolve the current approved artifact"),
        ("history", "List immutable artifact revisions"),
    ):
        action_parser = artifact_sub.add_parser(action, help=help_text)
        action_parser.add_argument("topic")
        action_parser.add_argument("--kind", required=True, choices=artifact_kinds)
        action_parser.add_argument("--item-id")
        action_parser.add_argument("--json", action="store_true")
    artifact_stale = artifact_sub.add_parser("stale", help="Show stale approvals")
    artifact_stale.add_argument("topic")
    artifact_stale.add_argument("--json", action="store_true")
    artifact_diff = artifact_sub.add_parser("diff", help="Compare two revisions")
    artifact_diff.add_argument("topic")
    artifact_diff.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_diff.add_argument("--item-id")
    artifact_diff.add_argument("--left", required=True)
    artifact_diff.add_argument("--right", required=True)
    artifact_diff.add_argument("--json", action="store_true")
    artifact_approve = artifact_sub.add_parser("approve", help="Approve a revision or current draft")
    artifact_approve.add_argument("topic")
    artifact_approve.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_approve.add_argument("--item-id")
    artifact_approve.add_argument("--target", required=True, choices=["revision", "draft"])
    artifact_approve.add_argument("--id")
    artifact_approve.add_argument("--comment")
    artifact_approve.add_argument("--json", action="store_true")
    artifact_restore = artifact_sub.add_parser("restore", help="Restore an immutable revision")
    artifact_restore.add_argument("topic")
    artifact_restore.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_restore.add_argument("--item-id")
    artifact_restore.add_argument("--revision", required=True)
    artifact_restore.add_argument("--no-approve", action="store_true")
    artifact_restore.add_argument("--comment")
    artifact_restore.add_argument("--json", action="store_true")
    artifact_materialize = artifact_sub.add_parser("materialize", help="Publish an approved revision to legacy output")
    artifact_materialize.add_argument("topic")
    artifact_materialize.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_materialize.add_argument("--item-id")
    artifact_materialize.add_argument("--json", action="store_true")

    # PROMPTS
    prompt_parser = sub.add_parser("prompt", help="Manage versioned prompt templates")
    prompt_sub = prompt_parser.add_subparsers(dest="prompt_cmd", required=True)
    prompt_stages = [stage.value for stage in PromptStage]
    prompt_list = prompt_sub.add_parser("list", help="List active prompt templates")
    prompt_list.add_argument("topic")
    prompt_list.add_argument("--json", action="store_true")
    for action in ("get", "validate", "history", "reset"):
        action_parser = prompt_sub.add_parser(action, help=f"{action.title()} a prompt template")
        action_parser.add_argument("topic")
        action_parser.add_argument("--stage", required=True, choices=prompt_stages)
        action_parser.add_argument("--json", action="store_true")
    prompt_render = prompt_sub.add_parser("render", help="Render the active prompt")
    prompt_render.add_argument("topic")
    prompt_render.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_render.add_argument("--vars-file")
    prompt_render.add_argument("--json", action="store_true")
    prompt_save = prompt_sub.add_parser("save", aliases=["set"], help="Save a prompt revision")
    prompt_save.add_argument("topic")
    prompt_save.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_save.add_argument("--file", required=True)
    prompt_save.add_argument("--no-activate", action="store_true")
    prompt_save.add_argument("--json", action="store_true")
    prompt_activate = prompt_sub.add_parser("activate", help="Activate a prompt revision")
    prompt_activate.add_argument("topic")
    prompt_activate.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_activate.add_argument("--revision", required=True)
    prompt_activate.add_argument("--json", action="store_true")
    prompt_diff = prompt_sub.add_parser("diff", help="Compare prompt revisions")
    prompt_diff.add_argument("topic")
    prompt_diff.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_diff.add_argument("--from", dest="from_revision", required=True)
    prompt_diff.add_argument("--to", dest="to_revision", required=True)
    prompt_diff.add_argument("--json", action="store_true")
    prompt_restore = prompt_sub.add_parser("restore", help="Restore a prompt revision")
    prompt_restore.add_argument("topic")
    prompt_restore.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_restore.add_argument("--revision", required=True)
    prompt_restore.add_argument("--json", action="store_true")

    # REGENERATION
    regenerate_parser = sub.add_parser("regenerate", help="Regenerate selected content")
    regenerate_sub = regenerate_parser.add_subparsers(dest="regenerate_cmd", required=True)
    regenerate_outline = regenerate_sub.add_parser("outline", help="Regenerate the outline")
    regenerate_outline.add_argument("topic")
    regenerate_outline.add_argument("--mock", action="store_true")
    regenerate_outline.add_argument("--json", action="store_true")
    for action in ("scene", "scene-script"):
        action_parser = regenerate_sub.add_parser(action, help=f"Regenerate one {action}")
        action_parser.add_argument("topic")
        action_parser.add_argument("--scene-id", required=True)
        action_parser.add_argument("--mock", action="store_true")
        action_parser.add_argument("--json", action="store_true")
    regenerate_downstream = regenerate_sub.add_parser("downstream", help="Plan downstream regeneration")
    regenerate_downstream.add_argument("topic")
    regenerate_downstream.add_argument("artifact_key", choices=ALL_ARTIFACT_KEYS)
    regenerate_downstream.add_argument("--plan", action="store_true")
    regenerate_downstream.add_argument("--json", action="store_true")
    regenerate_final = regenerate_sub.add_parser("final-script", help="Reassemble from approved scene scripts")
    regenerate_final.add_argument("topic")
    regenerate_final.add_argument("--json", action="store_true")

    # QUALITY
    quality_parser = sub.add_parser("quality", help="Validate canonical final scripts")
    quality_sub = quality_parser.add_subparsers(dest="quality_cmd", required=True)
    for action in ("report", "validate", "fact-check"):
        action_parser = quality_sub.add_parser(action, help=f"{action.title()} the final script")
        action_parser.add_argument("topic")
        action_parser.add_argument("--target", default="approved", choices=["approved", "draft", "latest", "revision"])
        action_parser.add_argument("--revision")
        action_parser.add_argument("--json", action="store_true")
        action_parser.add_argument("--strict", action="store_true")

    # EXPORT
    export_parser = sub.add_parser("export", help="Export approved production assets")
    export_sub = export_parser.add_subparsers(dest="export_cmd", required=True)
    export_final_script = export_sub.add_parser("final-script", help="Export a final script")
    export_final_script.add_argument("topic")
    export_final_script.add_argument("--format", default="txt", choices=["txt", "md", "json"])
    export_final_script.add_argument("--target", default="approved", choices=["approved", "draft", "latest", "revision"])
    export_final_script.add_argument("--revision")
    export_final_script.add_argument("--json", action="store_true")
    export_video = export_sub.add_parser("video-package", help="Build a traceable video production package")
    export_video.add_argument("topic")
    export_video.add_argument("--dir")
    export_video.add_argument("--allow-incomplete", action="store_true")
    export_video.add_argument("--json", action="store_true")

    # DELETE
    delete_parser = sub.add_parser("delete", help="Delete topic data, output, or artifacts")
    delete_parser.add_argument("delete_args", nargs=argparse.REMAINDER)

    # STATUS
    status_parser = sub.add_parser("status", help="Show topic status")
    status_parser.add_argument("topic")

    set_status_parser = sub.add_parser(
        "set-status",
        help="Set topic lifecycle status",
    )
    set_status_parser.add_argument("topic")
    set_status_parser.add_argument("status", choices=sorted(ALLOWED_STATUSES))

    # CONFIG
    config_parser = sub.add_parser("config", help="Show, validate, or update effective config")
    config_parser.add_argument("config_target", help="Topic id, or get/validate/set")
    config_parser.add_argument("topic", nargs="?")
    config_parser.add_argument("key", nargs="?")
    config_parser.add_argument("value", nargs="?")
    config_parser.add_argument("--json", action="store_true")

    # LIST
    sub.add_parser("list", help="List available topics")

    # DOCTOR
    doctor_parser = sub.add_parser("doctor", help="Check Python environment and dependencies")
    doctor_parser.add_argument(
        "--json",
        action="store_true",
        help="Print the environment report as JSON without timestamped log lines",
    )
    doctor_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures for CI/fresh-install gates",
    )

    # INIT
    init_parser = sub.add_parser("init", help="Create new topic")
    init_parser.add_argument("topic")
    init_parser.add_argument("--title")
    init_parser.add_argument("--status", default="draft")
    init_parser.add_argument("--niche")
    init_parser.add_argument("--cluster")
    init_parser.add_argument("--episode", type=int)
    init_parser.add_argument("--overwrite", action="store_true")

    # RUN
    run_parser = sub.add_parser("run", help="Run pipeline")
    run_parser.add_argument("topic", nargs="?")
    run_parser.add_argument("--resume-from", dest="resume_from")
    run_parser.add_argument("--from-step", dest="resume_from")
    run_parser.add_argument("--until-step")
    run_parser.add_argument("--cluster")
    run_parser.add_argument(
        "--plan",
        action="store_true",
        help="Print a non-mutating execution plan instead of running steps",
    )
    run_parser.add_argument("--dry-run", action="store_true")
    run_parser.add_argument("--mock", action="store_true")
    run_parser.add_argument(
        "--fail-fast",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    run_parser.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )

    return parser
