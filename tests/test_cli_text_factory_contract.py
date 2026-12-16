"""Preserve the public Text Factory command forms across integration."""

import shlex

import pytest

from cli.parser import build_parser


@pytest.mark.parametrize(
    "command",
    [
        "project create demo --json",
        "project list --json",
        "project inspect demo --json",
        "project archive demo",
        "project restore demo",
        "project rename demo renamed",
        "project delete demo --dry-run",
        "artifact tree --json",
        "artifact current demo --kind outline",
        "artifact stale demo",
        "artifact diff demo --kind final_script --left rev_1 --right rev_2",
        "artifact history demo --kind scene_script --item-id scene_001",
        "artifact approve demo --kind outline --target revision --id rev_1",
        "artifact restore demo --kind outline --revision rev_1",
        "artifact materialize demo --kind final_script",
        "prompt list demo",
        "prompt get demo --stage outline",
        "prompt render demo --stage scenes",
        "prompt save demo --stage outline --file prompt.json",
        "prompt activate demo --stage outline --revision pr_1",
        "prompt validate demo --stage outline",
        "prompt diff demo --stage outline --from pr_1 --to pr_2",
        "prompt history demo --stage outline",
        "prompt restore demo --stage outline --revision pr_1",
        "prompt reset demo --stage outline",
        "regenerate scene demo --scene-id scene_001 --mock",
        "regenerate scene-script demo --scene-id scene_001 --mock",
        "regenerate outline demo --mock",
        "regenerate downstream demo script_path --plan",
        "regenerate final-script demo",
        "quality report demo --target approved",
        "quality validate demo --target revision --revision rev_1",
        "quality fact-check demo",
        "job list --json",
        "config get demo --json",
        "export final-script demo --format md",
        "export video-package demo --allow-incomplete",
    ],
)
def test_text_factory_cli_command_parses(command):
    args = build_parser().parse_args(shlex.split(command))

    assert args.command
