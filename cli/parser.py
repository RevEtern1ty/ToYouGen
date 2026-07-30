import argparse

from core.domain.statuses import ALLOWED_STATUSES
from core.infrastructure.logging.logger import log
from core.pipeline.registry.products import DEFAULT_PRODUCT, SUPPORTED_PRODUCTS
from core.service.editable_artifact_service import (
    DIFF_SOURCES,
    EDITABLE_ARTIFACT_KEYS,
    EDITABLE_STATES,
)
from core.service.prompt_template_service import SUPPORTED_PROMPT_PURPOSES
from core.service.export_package_service import EXPORT_PROFILES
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

    # ARTIFACTS
    artifact_parser = sub.add_parser("artifact", help="Inspect artifact contracts and topic outputs")
    artifact_sub = artifact_parser.add_subparsers(dest="artifact_cmd")

    artifact_tree = artifact_sub.add_parser("tree", help="Show product step/artifact tree")
    artifact_tree.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )
    artifact_tree.add_argument("--json", action="store_true")

    artifact_current = artifact_sub.add_parser("current", help="Show current topic artifacts")
    artifact_current.add_argument("topic")
    artifact_current.add_argument("--product", choices=SUPPORTED_PRODUCTS)
    artifact_current.add_argument("--json", action="store_true")

    artifact_stale = artifact_sub.add_parser("stale", help="Show stale or incomplete topic artifacts")
    artifact_stale.add_argument("topic")
    artifact_stale.add_argument("--product", choices=SUPPORTED_PRODUCTS)
    artifact_stale.add_argument("--json", action="store_true")

    artifact_thumbnail = artifact_sub.add_parser("thumbnail", help="Attach a thumbnail image artifact")
    artifact_thumbnail.add_argument("topic")
    artifact_thumbnail.add_argument("--file", required=True)
    artifact_thumbnail.add_argument("--json", action="store_true")

    artifact_editable = artifact_sub.add_parser("editable", help="Show editable artifact sources")
    artifact_editable.add_argument("topic")
    artifact_editable.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_editable.add_argument("--json", action="store_true")

    artifact_import = artifact_sub.add_parser("import", help="Import a draft or approved editable artifact")
    artifact_import.add_argument("topic")
    artifact_import.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_import.add_argument("--to", dest="state", required=True, choices=EDITABLE_STATES)
    artifact_import.add_argument("--file", required=True)
    artifact_import.add_argument("--json", action="store_true")

    artifact_approve = artifact_sub.add_parser("approve", help="Copy draft editable artifact to approved")
    artifact_approve.add_argument("topic")
    artifact_approve.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_approve.add_argument("--json", action="store_true")

    artifact_diff = artifact_sub.add_parser("diff", help="Diff legacy, draft, and approved artifact sources")
    artifact_diff.add_argument("topic")
    artifact_diff.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_diff.add_argument("--from", dest="from_source", required=True, choices=DIFF_SOURCES)
    artifact_diff.add_argument("--to", dest="to_source", required=True, choices=DIFF_SOURCES)
    artifact_diff.add_argument("--json", action="store_true")

    artifact_publish = artifact_sub.add_parser("publish", help="Publish approved/draft artifact to legacy output")
    artifact_publish.add_argument("topic")
    artifact_publish.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_publish.add_argument("--from", dest="source", default="approved", choices=EDITABLE_STATES)
    artifact_publish.add_argument("--product", default=DEFAULT_PRODUCT, choices=SUPPORTED_PRODUCTS)
    artifact_publish.add_argument("--json", action="store_true")

    artifact_history = artifact_sub.add_parser("history", help="Show editable artifact revisions")
    artifact_history.add_argument("topic")
    artifact_history.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_history.add_argument("--json", action="store_true")

    artifact_restore = artifact_sub.add_parser("restore", help="Restore an editable artifact revision")
    artifact_restore.add_argument("topic")
    artifact_restore.add_argument("key", choices=EDITABLE_ARTIFACT_KEYS)
    artifact_restore.add_argument("revision_id")
    artifact_restore.add_argument("--to", dest="state", required=True, choices=EDITABLE_STATES)
    artifact_restore.add_argument("--json", action="store_true")

    # PROMPTS
    prompt_parser = sub.add_parser("prompt", help="Manage topic prompt templates")
    prompt_sub = prompt_parser.add_subparsers(dest="prompt_cmd")

    prompt_validate = prompt_sub.add_parser("validate", help="Validate active prompt templates")
    prompt_validate.add_argument("topic")
    prompt_validate.add_argument("purpose", nargs="?", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_validate.add_argument("--json", action="store_true")

    prompt_diff = prompt_sub.add_parser("diff", help="Compare active template with built-in prompt")
    prompt_diff.add_argument("topic")
    prompt_diff.add_argument("purpose", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_diff.add_argument("--json", action="store_true")

    prompt_activate = prompt_sub.add_parser("activate", help="Import and activate a prompt template")
    prompt_activate.add_argument("topic")
    prompt_activate.add_argument("purpose", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_activate.add_argument("--file", required=True)
    prompt_activate.add_argument("--json", action="store_true")

    prompt_import = prompt_sub.add_parser("import", help="Import and activate a prompt template")
    prompt_import.add_argument("topic")
    prompt_import.add_argument("purpose", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_import.add_argument("--file", required=True)
    prompt_import.add_argument("--json", action="store_true")

    prompt_export = prompt_sub.add_parser("export", help="Export an active prompt template")
    prompt_export.add_argument("topic")
    prompt_export.add_argument("purpose", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_export.add_argument("--file", required=True)
    prompt_export.add_argument("--json", action="store_true")

    prompt_history = prompt_sub.add_parser("history", help="Show prompt template revisions")
    prompt_history.add_argument("topic")
    prompt_history.add_argument("purpose", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_history.add_argument("--json", action="store_true")

    prompt_restore = prompt_sub.add_parser("restore", help="Restore a prompt template revision")
    prompt_restore.add_argument("topic")
    prompt_restore.add_argument("purpose", choices=SUPPORTED_PROMPT_PURPOSES)
    prompt_restore.add_argument("revision_id")
    prompt_restore.add_argument("--json", action="store_true")

    # REGENERATE
    regenerate_parser = sub.add_parser("regenerate", help="Regenerate dependent outputs")
    regenerate_sub = regenerate_parser.add_subparsers(dest="regenerate_cmd")
    regenerate_downstream = regenerate_sub.add_parser(
        "downstream",
        help="Rebuild steps downstream of a changed artifact",
    )
    regenerate_downstream.add_argument("topic")
    regenerate_downstream.add_argument("artifact_key", choices=ALL_ARTIFACT_KEYS)
    regenerate_downstream.add_argument("--plan", action="store_true")
    regenerate_downstream.add_argument("--json", action="store_true")
    regenerate_downstream.add_argument("--mock", action="store_true")
    regenerate_downstream.add_argument(
        "--fail-fast",
        action=argparse.BooleanOptionalAction,
        default=None,
    )
    regenerate_downstream.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )

    # QUALITY
    quality_parser = sub.add_parser("quality", help="Inspect script quality reports")
    quality_sub = quality_parser.add_subparsers(dest="quality_cmd")
    quality_report = quality_sub.add_parser("report", help="Show script quality report")
    quality_report.add_argument("topic")
    quality_report.add_argument("--json", action="store_true")
    quality_report.add_argument(
        "--strict",
        action="store_true",
        help="Return failure for warning-level fact-check reports",
    )

    # EXPORT
    export_parser = sub.add_parser("export", help="Build publish/export packages")
    export_sub = export_parser.add_subparsers(dest="export_cmd")
    export_package = export_sub.add_parser("package", help="Build an export package directory")
    export_package.add_argument("topic")
    export_package.add_argument("--dir", required=True)
    export_package.add_argument("--profile", default="youtube", choices=EXPORT_PROFILES)
    export_package.add_argument("--yes", action="store_true")
    export_package.add_argument("--allow-missing", action="store_true")
    export_package.add_argument("--json", action="store_true")
    export_readiness = export_sub.add_parser("readiness", help="Check export package readiness without writing files")
    export_readiness.add_argument("topic")
    export_readiness.add_argument("--profile", default="youtube", choices=EXPORT_PROFILES)
    export_readiness.add_argument("--allow-missing", action="store_true")
    export_readiness.add_argument("--json", action="store_true")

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
