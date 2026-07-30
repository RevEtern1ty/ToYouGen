import shlex

import pytest

from cli.parser import build_parser


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (
            'init demo_topic --title "Demo Topic" --status approved',
            {"command": "init", "topic": "demo_topic", "status": "approved"},
        ),
        ("list", {"command": "list"}),
        ("doctor", {"command": "doctor"}),
        (
            "doctor --json --strict",
            {"command": "doctor", "json": True, "strict": True},
        ),
        (
            "config get demo_topic --json",
            {"command": "config", "config_target": "get", "topic": "demo_topic", "json": True},
        ),
        (
            "config validate demo_topic --json",
            {"command": "config", "config_target": "validate", "topic": "demo_topic", "json": True},
        ),
        (
            "config set demo_topic pipeline.fail_fast false --json",
            {
                "command": "config",
                "config_target": "set",
                "topic": "demo_topic",
                "key": "pipeline.fail_fast",
                "value": "false",
                "json": True,
            },
        ),
        (
            "set-status demo_topic approved",
            {"command": "set-status", "topic": "demo_topic", "status": "approved"},
        ),
        (
            "run napoleon --mock",
            {"command": "run", "topic": "napoleon", "mock": True, "product": "text"},
        ),
        (
            "run chernobyl --mock --product etsy",
            {"command": "run", "topic": "chernobyl", "mock": True, "product": "etsy"},
        ),
        (
            "run real_topic --product text --dry-run",
            {"command": "run", "topic": "real_topic", "dry_run": True},
        ),
        (
            "run demo_topic --mock --plan",
            {"command": "run", "topic": "demo_topic", "mock": True, "plan": True},
        ),
        (
            "run demo_topic --mock --from-step generate_outline --until-step assemble_script",
            {
                "command": "run",
                "topic": "demo_topic",
                "mock": True,
                "resume_from": "generate_outline",
                "until_step": "assemble_script",
            },
        ),
        (
            "run demo_topic --plan --resume-from auto --until-step validate_script",
            {
                "command": "run",
                "topic": "demo_topic",
                "plan": True,
                "resume_from": "auto",
                "until_step": "validate_script",
            },
        ),
        (
            "artifact tree --product all --json",
            {"command": "artifact", "artifact_cmd": "tree", "product": "all", "json": True},
        ),
        (
            "artifact current demo_topic --json",
            {"command": "artifact", "artifact_cmd": "current", "topic": "demo_topic", "json": True},
        ),
        (
            "artifact stale demo_topic --json",
            {"command": "artifact", "artifact_cmd": "stale", "topic": "demo_topic", "json": True},
        ),
        (
            "artifact thumbnail demo_topic --file inputs/thumb.png --json",
            {
                "command": "artifact",
                "artifact_cmd": "thumbnail",
                "topic": "demo_topic",
                "file": "inputs/thumb.png",
                "json": True,
            },
        ),
        (
            "artifact editable demo_topic script_path --json",
            {"command": "artifact", "artifact_cmd": "editable", "topic": "demo_topic", "key": "script_path", "json": True},
        ),
        (
            "artifact import demo_topic script_path --to draft --file drafts/script.txt --json",
            {"command": "artifact", "artifact_cmd": "import", "topic": "demo_topic", "key": "script_path", "state": "draft", "file": "drafts/script.txt", "json": True},
        ),
        (
            "artifact approve demo_topic script_path --json",
            {"command": "artifact", "artifact_cmd": "approve", "topic": "demo_topic", "key": "script_path", "json": True},
        ),
        (
            "artifact diff demo_topic script_path --from approved --to draft --json",
            {"command": "artifact", "artifact_cmd": "diff", "topic": "demo_topic", "key": "script_path", "from_source": "approved", "to_source": "draft", "json": True},
        ),
        (
            "artifact publish demo_topic script_path --from approved --json",
            {"command": "artifact", "artifact_cmd": "publish", "topic": "demo_topic", "key": "script_path", "source": "approved", "product": "text", "json": True},
        ),
        (
            "artifact publish demo_topic outline_path --from approved --product video --json",
            {"command": "artifact", "artifact_cmd": "publish", "topic": "demo_topic", "key": "outline_path", "source": "approved", "product": "video", "json": True},
        ),
        (
            "artifact history demo_topic script_path --json",
            {"command": "artifact", "artifact_cmd": "history", "topic": "demo_topic", "key": "script_path", "json": True},
        ),
        (
            "artifact restore demo_topic script_path 20260705T101010000000Z_import_draft_abcd1234 --to approved --json",
            {
                "command": "artifact",
                "artifact_cmd": "restore",
                "topic": "demo_topic",
                "key": "script_path",
                "revision_id": "20260705T101010000000Z_import_draft_abcd1234",
                "state": "approved",
                "json": True,
            },
        ),
        (
            "prompt validate demo_topic outline --json",
            {"command": "prompt", "prompt_cmd": "validate", "topic": "demo_topic", "purpose": "outline", "json": True},
        ),
        (
            "prompt diff demo_topic scene_script --json",
            {"command": "prompt", "prompt_cmd": "diff", "topic": "demo_topic", "purpose": "scene_script", "json": True},
        ),
        (
            "prompt activate demo_topic outline --file templates/outline.txt",
            {"command": "prompt", "prompt_cmd": "activate", "topic": "demo_topic", "purpose": "outline", "file": "templates/outline.txt"},
        ),
        (
            "prompt history demo_topic outline --json",
            {
                "command": "prompt",
                "prompt_cmd": "history",
                "topic": "demo_topic",
                "purpose": "outline",
                "json": True,
            },
        ),
        (
            "prompt export demo_topic outline --file output/prompts/demo_outline.txt --json",
            {
                "command": "prompt",
                "prompt_cmd": "export",
                "topic": "demo_topic",
                "purpose": "outline",
                "file": "output/prompts/demo_outline.txt",
                "json": True,
            },
        ),
        (
            "prompt restore demo_topic outline 20260705T101010000000Z_import_abcd1234 --json",
            {
                "command": "prompt",
                "prompt_cmd": "restore",
                "topic": "demo_topic",
                "purpose": "outline",
                "revision_id": "20260705T101010000000Z_import_abcd1234",
                "json": True,
            },
        ),
        (
            "regenerate downstream demo_topic script_path --mock --product text --plan --json",
            {
                "command": "regenerate",
                "regenerate_cmd": "downstream",
                "topic": "demo_topic",
                "artifact_key": "script_path",
                "mock": True,
                "product": "text",
                "plan": True,
                "json": True,
            },
        ),
        (
            "quality report demo_topic --json --strict",
            {"command": "quality", "quality_cmd": "report", "topic": "demo_topic", "json": True, "strict": True},
        ),
        (
            "export package demo_topic --dir output/exports/demo --profile youtube --allow-missing --json",
            {
                "command": "export",
                "export_cmd": "package",
                "topic": "demo_topic",
                "dir": "output/exports/demo",
                "profile": "youtube",
                "allow_missing": True,
                "json": True,
            },
        ),
        (
            "export readiness demo_topic --profile youtube --allow-missing --json",
            {
                "command": "export",
                "export_cmd": "readiness",
                "topic": "demo_topic",
                "profile": "youtube",
                "allow_missing": True,
                "json": True,
            },
        ),
        (
            "job list --json --limit 5",
            {"command": "job", "job_cmd": "list", "json": True, "limit": 5},
        ),
        (
            "job status job-20260705101010-abcdef123456 --json",
            {
                "command": "job",
                "job_cmd": "status",
                "job_id": "job-20260705101010-abcdef123456",
                "json": True,
            },
        ),
        (
            "job logs job-20260705101010-abcdef123456 --stream stderr --tail 20",
            {
                "command": "job",
                "job_cmd": "logs",
                "job_id": "job-20260705101010-abcdef123456",
                "stream": "stderr",
                "tail": 20,
            },
        ),
        (
            "job cancel job-20260705101010-abcdef123456 --json",
            {
                "command": "job",
                "job_cmd": "cancel",
                "job_id": "job-20260705101010-abcdef123456",
                "json": True,
            },
        ),
        (
            "job retry job-20260705101010-abcdef123456 --yes --json",
            {
                "command": "job",
                "job_cmd": "retry",
                "job_id": "job-20260705101010-abcdef123456",
                "yes": True,
                "json": True,
            },
        ),
        (
            "topic export demo_topic --file exports/demo_topic.zip --include-output --json",
            {
                "command": "topic",
                "topic_cmd": "export",
                "topic": "demo_topic",
                "file": "exports/demo_topic.zip",
                "include_output": True,
                "json": True,
            },
        ),
        (
            "topic backup demo_topic --dir backups --include-output --json",
            {
                "command": "topic",
                "topic_cmd": "backup",
                "topic": "demo_topic",
                "dir": "backups",
                "include_output": True,
                "json": True,
            },
        ),
        (
            "topic import --file exports/demo_topic.zip --topic demo_copy --yes --json",
            {
                "command": "topic",
                "topic_cmd": "import",
                "file": "exports/demo_topic.zip",
                "topic": "demo_copy",
                "yes": True,
                "json": True,
            },
        ),
        (
            "topic restore --file backups/demo_topic.zip --topic demo_topic --yes --json",
            {
                "command": "topic",
                "topic_cmd": "restore",
                "file": "backups/demo_topic.zip",
                "topic": "demo_topic",
                "yes": True,
                "json": True,
            },
        ),
    ],
)
def test_documented_cli_commands_match_parser_contract(command, expected):
    args = build_parser().parse_args(shlex.split(command))

    for name, value in expected.items():
        assert getattr(args, name) == value


@pytest.mark.parametrize("legacy_args", [["--list"], ["demo_topic", "--mock"]])
def test_removed_legacy_cli_forms_are_rejected(legacy_args):
    with pytest.raises(SystemExit):
        build_parser().parse_args(legacy_args)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("run demo", None),
        ("run demo --fail-fast", True),
        ("run demo --no-fail-fast", False),
        ("update demo --step fact_check", None),
        ("update demo --step fact_check --fail-fast", True),
        ("update demo --step fact_check --no-fail-fast", False),
    ],
)
def test_fail_fast_cli_override_is_tristate(command, expected):
    args = build_parser().parse_args(shlex.split(command))

    assert args.fail_fast is expected
