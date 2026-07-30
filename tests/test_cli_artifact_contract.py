import json

import cli.commands.artifact_commands as artifact_commands
import cli.commands.export_commands as export_commands
from cli.commands.artifact_commands import handle_artifact
from cli.commands.export_commands import handle_export
from cli.parser import build_parser
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_artifact_cli_tree_outputs_product_steps(capsys):
    args = build_parser().parse_args(["artifact", "tree", "--product", "text", "--json"])

    assert handle_artifact(args) == 0
    payload = _last_json(capsys)

    assert payload["product"] == "text"
    assert any(step["name"] == "generate_outline" for step in payload["steps"])
    assert any(
        artifact["key"] == "script_path"
        for step in payload["steps"]
        for artifact in step["produces"]
    )


def test_artifact_cli_current_reports_workspace_and_legacy_files(
    tmp_path,
    monkeypatch,
    capsys,
):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_commands, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(
        artifact_commands,
        "TopicWorkspaceService",
        _fake_workspace_service(is_stale=False),
    )
    topic_dir = output_dir / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "script.txt").write_text("Generated script", encoding="utf-8")

    _run(["artifact", "current", "demo", "--product", "text", "--json"])
    payload = _last_json(capsys)

    assert payload["topic"] == "demo"
    assert payload["workspace"]["artifacts"][0]["is_stale"] is False
    script_artifact = _legacy_artifact(payload, "script_path")
    assert script_artifact["status"] == "current"


def test_artifact_cli_stale_reports_editable_and_missing_legacy(
    tmp_path,
    monkeypatch,
    capsys,
):
    monkeypatch.setattr(artifact_commands, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(
        artifact_commands,
        "TopicWorkspaceService",
        _fake_workspace_service(is_stale=True),
    )

    _run(["artifact", "stale", "demo", "--product", "text", "--json"])
    payload = _last_json(capsys)

    assert payload["has_stale"] is True
    assert payload["editable_stale"][0]["artifact_ref"]["kind"] == "outline"
    assert _legacy_artifact(payload, "script_path")["status"] == "missing"


def test_artifact_cli_revision_draft_approve_and_restore_flow(
    tmp_path,
    monkeypatch,
    capsys,
):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_commands, "OUTPUT_DIR", output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        RevisionStore(output_dir),
        id_factory=lambda: "rev_001",
    ).create_revision("demo", ref, {"title": "Generated"})
    draft_file = tmp_path / "draft.json"
    _write_json(
        draft_file,
        {
            "base_revision_id": revision.revision_id,
            "base_sha256": revision.content_sha256,
            "content": {"title": "Manual"},
            "editor_state": {"cursor": 5},
        },
    )

    _run(["artifact", "revisions", "demo", "--kind", "outline"])
    revisions = _last_json(capsys)
    _run(["artifact", "draft", "save", "demo", "--kind", "outline", "--file", str(draft_file)])
    draft = _last_json(capsys)
    _run(["artifact", "approve", "demo", "--kind", "outline", "--target", "draft"])
    draft_approval = _last_json(capsys)
    _run(["artifact", "restore", "demo", "--kind", "outline", "--revision", "rev_001"])
    restored = _last_json(capsys)

    assert revisions["revisions"][0]["revision_id"] == "rev_001"
    assert draft["content"] == {"title": "Manual"}
    assert draft_approval["approved_target_kind"] == "draft"
    assert restored["revision"]["source"] == "restored"
    assert restored["revision"]["parent_revision_id"] == "rev_001"
    assert restored["approval"]["approved_target_id"] == restored["revision"]["revision_id"]


def test_artifact_cli_compares_revisions(tmp_path, monkeypatch, capsys):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(artifact_commands, "OUTPUT_DIR", output_dir)
    ids = iter(["rev_left", "rev_right"])
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    ArtifactRevisionService(
        RevisionStore(output_dir),
        id_factory=lambda: next(ids),
    ).create_revision("demo", ref, {"title": "Left"})
    ArtifactRevisionService(
        RevisionStore(output_dir),
        id_factory=lambda: next(ids),
    ).create_revision("demo", ref, {"title": "Right"})

    _run(
        [
            "artifact",
            "compare",
            "demo",
            "--kind",
            "outline",
            "--left",
            "rev_left",
            "--right",
            "rev_right",
        ]
    )
    result = _last_json(capsys)

    assert result["changed"] is True
    assert result["left"]["revision_id"] == "rev_left"
    assert result["right"]["revision_id"] == "rev_right"
    assert "--- rev_left" in result["diff"]


def test_export_cli_writes_approved_final_script(tmp_path, monkeypatch, capsys):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(export_commands, "OUTPUT_DIR", output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision_store = RevisionStore(output_dir)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_final",
    ).create_revision("demo", ref, "Export me.")
    ApprovalService(
        ApprovalStore(output_dir),
        revision_store,
    ).approve_revision("demo", ref, revision.revision_id)

    args = build_parser().parse_args(
        ["export", "final-script", "demo", "--format", "txt"]
    )
    assert handle_export(args) == 0
    result = _last_json(capsys)

    assert result["target_id"] == "rev_final"
    assert result["format"] == "txt"
    assert (output_dir / "demo" / "exports" / "final_script_revision_rev_final.txt").is_file()


def _run(command: list[str]) -> int:
    args = build_parser().parse_args(command)
    return handle_artifact(args)


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _last_json(capsys):
    return json.loads(capsys.readouterr().out)


def _legacy_artifact(payload, key):
    artifacts = payload.get("legacy_artifacts") or payload.get("legacy_not_current")
    for artifact in artifacts:
        if artifact["key"] == key:
            return artifact
    raise AssertionError(f"legacy artifact not found: {key}")


def _fake_workspace_service(*, is_stale: bool):
    class FakeWorkspaceDTO:
        def __init__(self, topic):
            self.topic = topic

        def to_dict(self):
            return {
                "topic": self.topic,
                "status": "ready",
                "artifacts": [
                    {
                        "artifact_ref": {"kind": "outline", "item_id": None},
                        "revision_count": 1,
                        "current_revision_id": "rev_outline",
                        "current_draft": None,
                        "approval": None,
                        "is_stale": is_stale,
                    }
                ],
                "prompts": [],
            }

    class FakeTopicWorkspaceService:
        def __init__(self, output_dir):
            self.output_dir = output_dir

        def load_workspace(self, topic):
            return FakeWorkspaceDTO(topic)

    return FakeTopicWorkspaceService
