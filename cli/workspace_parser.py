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
    package = commands.add_parser("topic", help="Move projects using verified backups")
    packages = package.add_subparsers(dest="topic_cmd", required=True)
    for name in ("export", "backup"):
        parser = _action(packages, name)
        if name == "export":
            parser.add_argument("--file", required=True)
        else:
            parser.add_argument("--dir", help="Override the runtime backup directory")
        parser.add_argument("--include-output", action="store_true")
    for name in ("import", "restore"):
        parser = _action(packages, name, topic=False)
        parser.add_argument("--file", required=True)
        parser.add_argument("--topic", help="Copy inputs to a new ID and reset generated state")
        parser.add_argument("--yes", action="store_true", required=True)

    project = commands.add_parser("project", help="Manage projects with stable identifiers")
    projects = project.add_subparsers(dest="project_cmd", required=True)
    legacy = _action(projects, "import-legacy")
    legacy.add_argument("--source", required=True, help="Old root containing data, output and topics.yaml")
    legacy.add_argument("--destination", required=True, help="New, unused managed runtime directory")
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

    quality = commands.add_parser("quality", help="Inspect or check an exact final script")
    checks = quality.add_subparsers(dest="quality_cmd", required=True)
    for action in ("report", "validate", "fact-check"):
        check = _action(checks, action)
        _script_target(check)
        check.add_argument("--strict", action="store_true", help="Fail if evidence is missing, stale or unsuccessful")

    export = commands.add_parser("export", help="Export text or a validated video package")
    exports = export.add_subparsers(dest="export_cmd", required=True)
    text = _action(exports, "final-script")
    _script_target(text)
    text.add_argument("--format", choices=("txt", "md", "json"), default="txt")
    video = _action(exports, "video-package")
    video.add_argument("--dir")
    video.add_argument("--allow-incomplete", action="store_true", help="Report missing requirements without publishing incomplete video")


def _script_target(parser: ArgumentParser) -> None:
    parser.add_argument("--target", choices=("approved", "draft", "latest", "revision"), default="approved")
    parser.add_argument("--revision")
