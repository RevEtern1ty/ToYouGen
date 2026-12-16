"""Register the project and revision commands shared with the browser workspace."""

from argparse import ArgumentParser

from core.domain.artifacts.revision import ArtifactKind


def _action(group, name: str, *, topic: bool = True) -> ArgumentParser:
    parser = group.add_parser(name)
    if topic:
        parser.add_argument("topic")
    parser.add_argument("--json", action="store_true", help="Write only JSON to stdout")
    return parser


def add_workspace_commands(commands) -> None:
    project = commands.add_parser("project", help="Manage projects with stable identifiers")
    projects = project.add_subparsers(dest="project_cmd", required=True)
    create = _action(projects, "create")
    create.add_argument("--title")
    create.add_argument("--niche")
    create.add_argument("--cluster")
    create.add_argument("--episode", type=int)
    _action(projects, "list", topic=False)
    for name in ("inspect", "archive", "restore"):
        _action(projects, name)
    rename = _action(projects, "rename")
    rename.add_argument("new_title", nargs="?", help="New display title. Project IDs stay fixed.")
    rename.add_argument("--title")
    confirm = _action(projects, "delete").add_mutually_exclusive_group(required=True)
    confirm.add_argument("--dry-run", action="store_true")
    confirm.add_argument("--yes", action="store_true")

    artifact = commands.add_parser("artifact", help="Inspect, approve and restore text revisions")
    artifacts = artifact.add_subparsers(dest="artifact_cmd", required=True)
    _action(artifacts, "tree", topic=False)
    _action(artifacts, "stale")
    for action in ("history", "current", "diff", "approve", "restore", "materialize"):
        parser = _action(artifacts, action)
        parser.add_argument("--kind", required=True, choices=[k.value for k in ArtifactKind] + ["scenes"])
        parser.add_argument("--item-id")
        if action == "diff":
            parser.add_argument("--left", required=True)
            parser.add_argument("--right", required=True)
        if action == "approve":
            parser.add_argument("--target", required=True, choices=["draft", "revision"])
            parser.add_argument("--id")
            parser.add_argument("--comment")
        if action == "restore":
            parser.add_argument("--revision", required=True)
            parser.add_argument("--no-approve", action="store_true")
            parser.add_argument("--comment")
            parser.add_argument("--expected-draft-sha", help="Required when replacing an existing draft")
