import argparse

from core.domain.statuses import ALLOWED_STATUSES
from core.domain.artifacts.revision import ArtifactKind
from core.domain.prompts.template import PromptStage
from core.infrastructure.logging.logger import log
from core.pipeline.registry.products import DEFAULT_PRODUCT, SUPPORTED_PRODUCTS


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

    # HEALTH
    health_parser = sub.add_parser("health", help="Check topic health")
    health_parser.add_argument("topic")
    health_parser.add_argument("--product", choices=SUPPORTED_PRODUCTS)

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
    config_parser = sub.add_parser("config", help="Show effective config for topic")
    config_parser.add_argument("topic")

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

    # PROMPT
    prompt_parser = sub.add_parser("prompt", help="Manage prompt templates")
    prompt_sub = prompt_parser.add_subparsers(dest="prompt_cmd", required=True)
    prompt_stages = [stage.value for stage in PromptStage]

    prompt_get = prompt_sub.add_parser("get", help="Get current prompt template")
    prompt_get.add_argument("topic")
    prompt_get.add_argument("--stage", required=True, choices=prompt_stages)

    prompt_render = prompt_sub.add_parser("render", help="Render current prompt")
    prompt_render.add_argument("topic")
    prompt_render.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_render.add_argument("--vars-file")

    prompt_set = prompt_sub.add_parser("set", help="Save prompt template revision")
    prompt_set.add_argument("topic")
    prompt_set.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_set.add_argument("--file", required=True)

    prompt_history = prompt_sub.add_parser("history", help="List prompt revisions")
    prompt_history.add_argument("topic")
    prompt_history.add_argument("--stage", required=True, choices=prompt_stages)

    prompt_restore = prompt_sub.add_parser("restore", help="Restore prompt revision")
    prompt_restore.add_argument("topic")
    prompt_restore.add_argument("--stage", required=True, choices=prompt_stages)
    prompt_restore.add_argument("--revision", required=True)

    # ARTIFACT
    artifact_parser = sub.add_parser("artifact", help="Manage editable artifacts")
    artifact_sub = artifact_parser.add_subparsers(dest="artifact_cmd", required=True)
    artifact_kinds = [kind.value for kind in ArtifactKind]

    artifact_tree = artifact_sub.add_parser("tree", help="Show product step/artifact tree")
    artifact_tree.add_argument(
        "--product",
        default=DEFAULT_PRODUCT,
        choices=SUPPORTED_PRODUCTS,
    )
    artifact_tree.add_argument("--json", action="store_true")

    artifact_current = artifact_sub.add_parser("current", help="Show current topic artifacts")
    artifact_current.add_argument("topic")
    artifact_current.add_argument("--product", default=DEFAULT_PRODUCT, choices=SUPPORTED_PRODUCTS)
    artifact_current.add_argument("--json", action="store_true")

    artifact_stale = artifact_sub.add_parser("stale", help="Show stale or incomplete topic artifacts")
    artifact_stale.add_argument("topic")
    artifact_stale.add_argument("--product", default=DEFAULT_PRODUCT, choices=SUPPORTED_PRODUCTS)
    artifact_stale.add_argument("--json", action="store_true")

    artifact_revisions = artifact_sub.add_parser("revisions", help="List artifact revisions")
    artifact_revisions.add_argument("topic")
    artifact_revisions.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_revisions.add_argument("--item-id")

    artifact_compare = artifact_sub.add_parser("compare", help="Compare artifact revisions")
    artifact_compare.add_argument("topic")
    artifact_compare.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_compare.add_argument("--item-id")
    artifact_compare.add_argument("--left", required=True)
    artifact_compare.add_argument("--right", required=True)

    artifact_draft = artifact_sub.add_parser("draft", help="Manage artifact draft")
    artifact_draft_sub = artifact_draft.add_subparsers(dest="draft_cmd", required=True)
    artifact_draft_get = artifact_draft_sub.add_parser("get", help="Get current draft")
    artifact_draft_get.add_argument("topic")
    artifact_draft_get.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_draft_get.add_argument("--item-id")
    artifact_draft_save = artifact_draft_sub.add_parser("save", help="Save current draft")
    artifact_draft_save.add_argument("topic")
    artifact_draft_save.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_draft_save.add_argument("--item-id")
    artifact_draft_save.add_argument("--file", required=True)
    artifact_draft_save.add_argument("--base-revision")
    artifact_draft_save.add_argument("--base-sha")

    artifact_approve = artifact_sub.add_parser("approve", help="Approve revision or draft")
    artifact_approve.add_argument("topic")
    artifact_approve.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_approve.add_argument("--item-id")
    artifact_approve.add_argument("--target", required=True, choices=["revision", "draft"])
    artifact_approve.add_argument("--id")
    artifact_approve.add_argument("--comment")

    artifact_restore = artifact_sub.add_parser("restore", help="Restore artifact revision")
    artifact_restore.add_argument("topic")
    artifact_restore.add_argument("--kind", required=True, choices=artifact_kinds)
    artifact_restore.add_argument("--item-id")
    artifact_restore.add_argument("--revision", required=True)
    artifact_restore.add_argument("--comment")
    artifact_restore.add_argument("--no-approve", action="store_true")

    # REGENERATE
    regenerate_parser = sub.add_parser(
        "regenerate",
        help="Regenerate a selected editable artifact",
    )
    regenerate_sub = regenerate_parser.add_subparsers(
        dest="regenerate_cmd",
        required=True,
    )
    regenerate_scene = regenerate_sub.add_parser(
        "scene",
        help="Regenerate one scene plan item as a new revision",
    )
    regenerate_scene.add_argument("topic")
    regenerate_scene.add_argument("--scene-id", required=True)
    regenerate_scene.add_argument("--mock", action="store_true")

    regenerate_scene_script = regenerate_sub.add_parser(
        "scene-script",
        help="Regenerate one scene script as a new revision",
    )
    regenerate_scene_script.add_argument("topic")
    regenerate_scene_script.add_argument("--scene-id", required=True)
    regenerate_scene_script.add_argument("--mock", action="store_true")

    # EXPORT
    export_parser = sub.add_parser("export", help="Export editable artifacts")
    export_sub = export_parser.add_subparsers(dest="export_cmd", required=True)
    export_final_script = export_sub.add_parser(
        "final-script",
        help="Export final script as txt, md, or json",
    )
    export_final_script.add_argument("topic")
    export_final_script.add_argument("--format", required=True, choices=["txt", "md", "json"])
    export_final_script.add_argument(
        "--target",
        default="approved",
        choices=["approved", "draft", "latest", "revision"],
    )
    export_final_script.add_argument("--revision")

    # QUALITY
    quality_parser = sub.add_parser("quality", help="Inspect script quality reports")
    quality_sub = quality_parser.add_subparsers(dest="quality_cmd", required=True)
    quality_report = quality_sub.add_parser("report", help="Show script quality report")
    quality_report.add_argument("topic")
    quality_report.add_argument("--target", choices=["auto", "approved", "draft", "latest", "revision", "script_file"])
    quality_report.add_argument("--revision")
    quality_report.add_argument("--json", action="store_true")
    quality_report.add_argument(
        "--strict",
        action="store_true",
        help="Return failure for warning-level fact-check reports",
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
    run_parser.add_argument("--resume-from")
    run_parser.add_argument("--cluster")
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
