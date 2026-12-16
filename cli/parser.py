"""Define the command tree, aliases, defaults and argument constraints."""

import argparse

from cli.workspace_parser import add_workspace_commands

from core.domain.statuses import ALLOWED_STATUSES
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

    add_workspace_commands(sub)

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

    prompt_parser = sub.add_parser(
        "prompt",
        help="Manage versioned prompt templates",
    )
    prompt_sub = prompt_parser.add_subparsers(
        dest="prompt_cmd",
        required=True,
    )
    prompt_sub.add_parser(
        "list-stages",
        help="List supported prompt stages as JSON",
    )

    prompt_list = prompt_sub.add_parser("list", help="List active text templates")
    prompt_list.add_argument("topic")
    validate = prompt_sub.add_parser("validate", help="Validate the selected template")
    validate.add_argument("topic")
    _add_prompt_stage(validate)
    prompt_get = prompt_sub.add_parser("get", help="Get active prompt")
    prompt_get.add_argument("topic")
    _add_prompt_stage(prompt_get)

    prompt_render = prompt_sub.add_parser(
        "render",
        help="Render an active prompt preview",
    )
    prompt_render.add_argument("topic")
    _add_prompt_stage(prompt_render)
    prompt_render.add_argument("--variables", "--vars-file")
    prompt_render.add_argument("--provider")
    prompt_render.add_argument("--model")

    prompt_save = prompt_sub.add_parser(
        "save", aliases=["set"],
        help="Create an immutable prompt revision",
    )
    prompt_save.add_argument("topic", nargs="?")
    _add_prompt_stage(prompt_save)
    _add_prompt_scope(prompt_save)
    prompt_save.add_argument("--file", required=True)
    prompt_save.add_argument(
        "--select",
        action=argparse.BooleanOptionalAction,
        default=True,
    )

    prompt_save.add_argument("--no-activate", dest="select", action="store_false")
    prompt_history = prompt_sub.add_parser(
        "history",
        help="List prompt revision history",
    )
    prompt_history.add_argument("topic", nargs="?")
    _add_prompt_stage(prompt_history)
    _add_prompt_scope(prompt_history)

    prompt_compare = prompt_sub.add_parser(
        "compare", aliases=["diff"],
        help="Compare two prompt revisions",
    )
    prompt_compare.add_argument("topic", nargs="?")
    _add_prompt_stage(prompt_compare)
    prompt_compare.add_argument("--left", "--from", required=True)
    prompt_compare.add_argument("--right", "--to", required=True)

    prompt_restore = prompt_sub.add_parser(
        "restore",
        help="Restore a revision as a new selected revision",
    )
    prompt_restore.add_argument("topic", nargs="?")
    _add_prompt_stage(prompt_restore)
    _add_prompt_scope(prompt_restore)
    prompt_restore.add_argument("--revision", required=True)

    prompt_select = prompt_sub.add_parser(
        "select", aliases=["activate"],
        help="Select an existing prompt revision",
    )
    prompt_select.add_argument("topic", nargs="?")
    _add_prompt_stage(prompt_select)
    _add_prompt_scope(prompt_select)
    prompt_select.add_argument("--revision", required=True)

    prompt_reset = prompt_sub.add_parser(
        "reset",
        help="Reset a topic override to global or default fallback",
    )
    prompt_reset.add_argument("topic")
    _add_prompt_stage(prompt_reset)

    for action in set(prompt_sub.choices.values()):
        action.add_argument("--json", action="store_true")

    regenerate_parser = sub.add_parser(
        "regenerate",
        help="Regenerate one versioned text artifact",
    )
    regenerate_sub = regenerate_parser.add_subparsers(
        dest="regenerate_kind",
        required=True,
    )
    downstream = regenerate_sub.add_parser("downstream", help="Preview dependencies without modifying them")
    downstream.add_argument("topic")
    downstream.add_argument("artifact_key", choices=("outline_path", "scenes_path", "scene_scripts_path", "script_path"))
    downstream.add_argument("--item-id")
    downstream.add_argument("--plan", action="store_true")
    downstream.add_argument("--json", action="store_true")
    final = regenerate_sub.add_parser("final-script")
    final.add_argument("topic")
    final.add_argument("--max-attempts", type=_positive_int, default=1)
    final.add_argument("--json", action="store_true")
    plan = regenerate_sub.add_parser("scene-plan")
    plan.add_argument("topic")
    _add_regeneration_options(plan)
    regenerate_outline = regenerate_sub.add_parser("outline")
    regenerate_outline.add_argument("topic")
    _add_regeneration_options(regenerate_outline)
    regenerate_scene = regenerate_sub.add_parser("scene")
    regenerate_scene.add_argument("topic")
    regenerate_scene.add_argument("--scene", "--scene-id", required=True)
    _add_regeneration_options(regenerate_scene)
    regenerate_script = regenerate_sub.add_parser("scene-script")
    regenerate_script.add_argument("topic")
    regenerate_script.add_argument("--scene", "--scene-id", required=True)
    _add_regeneration_options(regenerate_script)

    assemble_parser = sub.add_parser(
        "assemble",
        help="Assemble a new final-script revision",
    )
    assemble_parser.add_argument("topic")
    assemble_parser.add_argument(
        "--max-attempts",
        type=_positive_int,
        default=1,
    )

    validate_artifact_parser = sub.add_parser(
        "validate-artifact",
        help="Validate an exact artifact revision",
    )
    _add_quality_artifact_options(validate_artifact_parser)

    fact_check_artifact_parser = sub.add_parser(
        "fact-check-artifact",
        help="Fact-check an exact artifact revision",
    )
    _add_quality_artifact_options(fact_check_artifact_parser)

    jobs_parser = sub.add_parser(
        "jobs", aliases=["job"],
        help="Inspect or cancel persistent generation jobs",
    )
    jobs_sub = jobs_parser.add_subparsers(
        dest="jobs_cmd",
        required=True,
    )
    jobs_list = jobs_sub.add_parser("list")
    jobs_list.add_argument("--topic")
    jobs_list.add_argument("--limit", type=_positive_int)
    jobs_status = jobs_sub.add_parser("status")
    jobs_status.add_argument("job_id")
    jobs_cancel = jobs_sub.add_parser("cancel")
    jobs_cancel.add_argument("job_id")

    logs = jobs_sub.add_parser("logs")
    logs.add_argument("job_id")
    logs.add_argument("--stream", choices=("all", "stdout", "stderr"), default="all")
    logs.add_argument("--tail", type=_positive_int, default=100)
    retry = jobs_sub.add_parser("retry")
    retry.add_argument("job_id")
    retry.add_argument("--yes", action="store_true")
    for action in (jobs_list, jobs_status, jobs_cancel, logs, retry):
        action.add_argument("--json", action="store_true")

    production_parser = sub.add_parser(
        "production",
        help="Inspect or deliver through the canonical browser application graph",
    )
    production_sub = production_parser.add_subparsers(
        dest="production_cmd",
        required=True,
    )
    for command in ("inspect", "readiness"):
        action = production_sub.add_parser(command)
        action.add_argument("topic")
    render_plan = production_sub.add_parser("render-plan")
    render_plan.add_argument("topic")
    render_plan.add_argument("--request-json", default="{}")
    production_export = production_sub.add_parser("export")
    production_export.add_argument("topic")
    production_export.add_argument("--export-id")
    production_export.add_argument("--quality-override-json")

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
    run_parser.add_argument("--resume-from", "--from-step", dest="resume_from")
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


def _canonical_stage(value: str) -> str:
    return {"scenes": "scene_plan", "assembly": "final_script_rewrite"}.get(value, value)


def _add_prompt_stage(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--stage",
        required=True,
        type=_canonical_stage,
        choices=[
            "outline",
            "scene_plan",
            "scene_script",
            "final_script_rewrite",
            "validation",
            "fact_check",
            "image_prompt",
            "metadata",
            "thumbnail",
        ],
    )


def _add_prompt_scope(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--scope",
        choices=["topic", "global"],
        default="topic",
    )


def _add_regeneration_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--prompt-revision")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument(
        "--max-attempts",
        type=_positive_int,
        default=1,
    )


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def _add_quality_artifact_options(
    parser: argparse.ArgumentParser,
) -> None:
    parser.add_argument("topic")
    parser.add_argument(
        "--artifact-kind",
        required=True,
        type=_canonical_stage,
        choices=[
            "outline",
            "scene_plan",
            "scene",
            "scene_script",
            "final_script",
        ],
    )
    parser.add_argument("--artifact-id", required=True)
    parser.add_argument("--revision", required=True)
