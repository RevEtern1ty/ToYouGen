"""Exercise draft editing, approval and scene identity in the workspace."""

from __future__ import annotations

import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from core.application.artifacts.migration_service import (
    ArtifactMigrationService,
)
from core.application.workspace.compare_service import ArtifactCompareService
from core.application.workspace.dtos import (
    ApprovalRequest,
    DraftSaveRequest,
)
from core.application.workspace.scene_script_editor import SceneScriptEditorService
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.topic_registry import TopicEntry
from exceptions.validation import ValidationError
from ui.backend.routes import UIHandler
from ui.backend.workspace_api import MAX_JSON_BODY_BYTES, WorkspaceApi


TOPIC_ID = "demo"


@pytest.fixture
def workspace_runtime(tmp_path: Path) -> dict:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topic_input = data_dir / TOPIC_ID
    topic_output = output_dir / TOPIC_ID
    selected = topic_output / "text_generation"
    topic_input.mkdir(parents=True)
    selected.mkdir(parents=True)

    (topic_input / "topic.yaml").write_text(
        "id: demo\ntitle: Demo Topic\nstatus: approved\n",
        encoding="utf-8",
    )
    (topic_input / "context.txt").write_text(
        "A stable local context for the editable text workspace.",
        encoding="utf-8",
    )
    (topic_input / "config.yaml").write_text("{}\n", encoding="utf-8")
    (topic_input / "facts.yaml").write_text(
        "- id: fact_001\n  text: A verified local fact.\n",
        encoding="utf-8",
    )

    outline = _outline()
    scenes = _scenes()
    scripts = _scene_scripts()
    _write_json(topic_output / "outline.json", outline)
    _write_json(selected / "outline_selected.json", outline)
    _write_json(topic_output / "scenes.json", scenes)
    _write_json(selected / "scenes_selected.json", scenes)
    _write_json(topic_output / "scene_scripts.json", scripts)
    _write_json(selected / "scene_scripts_selected.json", scripts)
    (topic_output / "script.txt").write_text(
        _final_script(),
        encoding="utf-8",
    )
    _write_json(
        topic_output / "script_validation.json",
        {
            "valid": True,
            "script_sha256": "1" * 64,
            "char_count": 120,
            "word_count": 20,
            "line_count": 6,
            "timestamp": "2026-01-01T00:00:00Z",
            "warnings": [],
            "errors": [],
            "script_path": str(topic_output / "script.txt"),
        },
    )
    _write_json(
        topic_output / "script_fact_report.json",
        {
            "status": "passed",
            "script_sha256": "1" * 64,
            "claims_checked": 1,
            "supported": 1,
            "uncertain": 0,
            "contradicted": 0,
            "not_checkable": 0,
            "warnings": [],
            "errors": [],
            "limitations": ["Local sources only."],
            "results": [{"path": str(topic_input / "context.txt")}],
        },
    )
    _write_json(
        topic_output / "pipeline_result.json",
        {
            "success": True,
            "mode": "MOCK",
            "product": "text",
            "text_provider": "mock",
            "steps": [
                {
                    "name": "assemble_script",
                    "status": "done",
                    "message": "done",
                    "path": str(topic_output / "script.txt"),
                }
            ],
            "artifacts": {"script_path": str(topic_output / "script.txt")},
        },
    )

    ArtifactMigrationService(output_dir).migrate_topic(TOPIC_ID)
    topic = TopicEntry(
        title="Demo Topic",
        status="approved",
        niche="education",
    )
    service = TopicWorkspaceService(
        data_dir=data_dir,
        output_dir=output_dir,
        topic_loader=lambda topic_id: (
            topic
            if topic_id == TOPIC_ID
            else _raise_unknown_topic(topic_id)
        ),
    )
    return {
        "data_dir": data_dir,
        "output_dir": output_dir,
        "service": service,
    }


def test_workspace_loads_safe_complete_summary(
    workspace_runtime: dict,
) -> None:
    workspace = workspace_runtime["service"].get_workspace(TOPIC_ID)
    payload = workspace.to_dict()

    assert payload["topic_metadata"]["title"] == "Demo Topic"
    assert payload["context_summary"]["facts_count"] == 1
    assert len(payload["prompt_stages"]) == 3
    assert [scene["scene_id"] for scene in payload["scenes"]["scenes"]] == [
        "scene_001",
        "scene_002",
    ]
    assert payload["validation_summary"]["valid"] is True
    assert payload["fact_check_summary"]["supported"] == 1
    assert payload["generation_status"]["steps"] == [
        {
            "name": "assemble_script",
            "status": "done",
            "message": "done",
        }
    ]
    assert str(workspace_runtime["data_dir"]) not in json.dumps(payload)
    assert str(workspace_runtime["output_dir"]) not in json.dumps(payload)


def test_workspace_does_not_relist_scenes_for_each_script(
    workspace_runtime: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = workspace_runtime["service"]
    original = service.scene_editor.list_scenes
    calls = 0

    def counted(topic_id: str):
        nonlocal calls
        calls += 1
        return original(topic_id)

    monkeypatch.setattr(service.scene_editor, "list_scenes", counted)

    workspace = service.get_workspace(TOPIC_ID)

    assert len(workspace.scene_scripts) == 2
    assert calls == 1


def test_workspace_rejects_unknown_topic(
    workspace_runtime: dict,
) -> None:
    with pytest.raises(ValidationError, match="Unknown topic"):
        workspace_runtime["service"].get_workspace("missing")


def test_outline_edit_conflict_approval_history_restore_and_compare(
    workspace_runtime: dict,
) -> None:
    service = workspace_runtime["service"]
    outline_editor = service.outline_editor
    original = outline_editor.get_outline(TOPIC_ID)
    content = dict(original.outline or {})
    content["title"] = "Edited title"
    request = DraftSaveRequest(
        content=content,
        expected_content_sha256=original.summary.content_sha256 or "",
    )

    saved = outline_editor.save_outline_draft(TOPIC_ID, request)
    with pytest.raises(ArtifactConflictError):
        outline_editor.save_outline_draft(TOPIC_ID, request)

    approved = outline_editor.approve_outline(
        TOPIC_ID,
        ApprovalRequest(
            expected_current_content_sha256=(
                saved.current_content_sha256
            ),
        ),
    )
    revisions = outline_editor.list_outline_revisions(TOPIC_ID)
    assert len(revisions) == 2
    assert approved.approved_revision_id == revisions[-1].revision_id

    compare = ArtifactCompareService(
        editor=service.editor
    ).compare(
        TOPIC_ID,
        ArtifactRef(ArtifactKind.OUTLINE),
        revisions[0].revision_id,
        revisions[-1].revision_id,
    )
    assert compare.changed is True
    assert "Edited title" in compare.diff

    restored = outline_editor.restore_outline_revision(
        TOPIC_ID,
        revisions[0].revision_id,
        expected_current_content_sha256=saved.current_content_sha256,
    )
    assert restored.artifact.draft_exists is True
    assert outline_editor.get_outline(TOPIC_ID).outline["title"] == (
        "Demo Workspace"
    )


def test_scene_create_edit_reorder_and_soft_delete_are_stable(
    workspace_runtime: dict,
) -> None:
    scenes = workspace_runtime["service"].scene_editor
    initial = scenes.list_scenes(TOPIC_ID)
    added = scenes.add_scene(
        TOPIC_ID,
        _scene("temporary", 3, "Temporary"),
        expected_scene_plan_content_sha256=(
            initial.scene_plan_content_sha256 or ""
        ),
    )
    assert added.scene_id == "temporary"
    assert added.soft_deleted is False

    after_add = scenes.list_scenes(TOPIC_ID)
    reversed_ids = [
        scene.scene_id for scene in reversed(after_add.scenes)
    ]
    reordered = scenes.reorder_scenes(
        TOPIC_ID,
        reversed_ids,
        expected_scene_plan_content_sha256=(
            after_add.scene_plan_content_sha256 or ""
        ),
    )
    assert [scene.scene_id for scene in reordered.scenes] == reversed_ids

    target = scenes.get_scene(TOPIC_ID, "scene_001")
    edited_content = dict(target.scene or {})
    edited_content["visual_summary"] = "A revised visual direction."
    scenes.save_scene_draft(
        TOPIC_ID,
        "scene_001",
        DraftSaveRequest(
            content=edited_content,
            expected_content_sha256=target.summary.content_sha256 or "",
        ),
    )
    assert scenes.get_scene(TOPIC_ID, "scene_001").scene_id == "scene_001"

    before_delete = scenes.list_scenes(TOPIC_ID)
    deleted_target = scenes.get_scene(TOPIC_ID, "temporary")
    deleted = scenes.delete_scene(
        TOPIC_ID,
        "temporary",
        expected_scene_plan_content_sha256=(
            before_delete.scene_plan_content_sha256 or ""
        ),
        expected_scene_content_sha256=(
            deleted_target.summary.content_sha256 or ""
        ),
        confirm=True,
    )
    assert deleted.soft_deleted is True
    assert "temporary" not in {
        scene.scene_id
        for scene in scenes.list_scenes(TOPIC_ID).scenes
    }
    assert len(
        service_revisions(
            workspace_runtime["service"],
            ArtifactRef(ArtifactKind.SCENE, "temporary"),
        )
    ) >= 1


def test_legacy_scene_arrays_receive_deterministic_stable_ids(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "out"
    topic_output = output_dir / TOPIC_ID
    topic_output.mkdir(parents=True)
    outline = _outline()
    scenes = _scenes()
    scripts = _scene_scripts()
    for scene in scenes["scenes"]:
        scene.pop("id")
    for script in scripts["scenes"]:
        script.pop("id")
    _write_json(topic_output / "outline.json", outline)
    _write_json(topic_output / "scenes.json", scenes)
    _write_json(topic_output / "scene_scripts.json", scripts)
    service = TopicWorkspaceService(
        data_dir=tmp_path / "data",
        output_dir=output_dir,
        topic_loader=lambda _: TopicEntry(
            title="Demo",
            status="approved",
        ),
    )

    first = service.scene_editor.list_scenes(TOPIC_ID)
    second = service.scene_editor.list_scenes(TOPIC_ID)
    first_ids = [scene.scene_id for scene in first.scenes]

    assert first_ids == [scene.scene_id for scene in second.scenes]
    assert len(first_ids) == len(set(first_ids)) == 2
    assert all(scene_id.startswith("scene_") for scene_id in first_ids)
    assert (
        service.scene_script_editor.get_scene_script(
            TOPIC_ID,
            first_ids[0],
        ).scene_script["id"]
        == first_ids[0]
    )


def test_scene_approval_succeeds_while_other_scripts_are_missing(tmp_path: Path) -> None:
    topic_output = tmp_path / TOPIC_ID
    topic_output.mkdir()
    _write_json(topic_output / "scenes.json", _scenes())
    editor = SceneScriptEditorService(tmp_path)
    mirror = topic_output / "scene_scripts.json"
    scene_scripts = _scene_scripts()["scenes"]

    for index, content in enumerate(scene_scripts):
        scene_id = content["id"]
        saved = editor.save_scene_script_draft(
            TOPIC_ID,
            scene_id,
            DraftSaveRequest(content=content, expected_content_sha256="0" * 64),
        )
        result = editor.approve_scene_script(
            TOPIC_ID,
            scene_id,
            ApprovalRequest(expected_current_content_sha256=saved.current_content_sha256),
        )
        assert result.approved_revision_id
        assert mirror.exists() is (index == len(scene_scripts) - 1)

    assert [scene["id"] for scene in json.loads(mirror.read_text(encoding="utf-8"))["scenes"]] == [
        script["id"] for script in scene_scripts
    ]


def test_scene_script_and_final_script_drafts_are_independent(
    workspace_runtime: dict,
) -> None:
    service = workspace_runtime["service"]
    scripts = service.scene_script_editor
    current = scripts.get_scene_script(TOPIC_ID, "scene_001")
    content = dict(current.scene_script or {})
    content["narration"] = "A manually edited scene narration."
    saved = scripts.save_scene_script_draft(
        TOPIC_ID,
        "scene_001",
        DraftSaveRequest(
            content=content,
            expected_content_sha256=current.summary.content_sha256 or "",
        ),
    )
    scripts.approve_scene_script(
        TOPIC_ID,
        "scene_001",
        ApprovalRequest(
            expected_current_content_sha256=(
                saved.current_content_sha256
            ),
        ),
    )

    final_editor = service.final_script_editor
    current_final = final_editor.get_final_script(TOPIC_ID)
    manual_text = _final_script() + "\nManual ending.\n"
    final_draft = final_editor.save_final_script_draft(
        TOPIC_ID,
        DraftSaveRequest(
            content=manual_text,
            expected_content_sha256=(
                current_final.summary.content_sha256 or ""
            ),
        ),
    )
    assembled = final_editor.assemble_from_approved_scene_scripts(
        TOPIC_ID
    )
    assert assembled["draft_preserved"] is True
    final_after_assembly = final_editor.get_final_script(TOPIC_ID)
    assert final_after_assembly.final_script == manual_text
    assert final_after_assembly.summary.approval_stale is True

    approved = final_editor.approve_final_script(
        TOPIC_ID,
        ApprovalRequest(
            expected_current_content_sha256=(
                final_draft.current_content_sha256
            ),
        ),
    )
    assert approved.artifact.approved_revision_id is not None


def test_backend_workspace_e2e_persists_editor_state(
    workspace_runtime: dict,
) -> None:
    service = workspace_runtime["service"]
    outline = service.outline_editor.get_outline(TOPIC_ID)
    edited_outline = dict(outline.outline or {})
    edited_outline["style"] = "documentary"
    outline_draft = service.outline_editor.save_outline_draft(
        TOPIC_ID,
        DraftSaveRequest(
            content=edited_outline,
            expected_content_sha256=outline.summary.content_sha256 or "",
        ),
    )
    service.outline_editor.approve_outline(
        TOPIC_ID,
        ApprovalRequest(
            expected_current_content_sha256=(
                outline_draft.current_content_sha256
            ),
        ),
    )

    scene = service.scene_editor.get_scene(TOPIC_ID, "scene_001")
    scene_content = dict(scene.scene or {})
    scene_content["visual_summary"] = "Persistent edited visual."
    service.scene_editor.save_scene_draft(
        TOPIC_ID,
        "scene_001",
        DraftSaveRequest(
            content=scene_content,
            expected_content_sha256=scene.summary.content_sha256 or "",
        ),
    )
    scene_list = service.scene_editor.list_scenes(TOPIC_ID)
    service.scene_editor.reorder_scenes(
        TOPIC_ID,
        ["scene_002", "scene_001"],
        expected_scene_plan_content_sha256=(
            scene_list.scene_plan_content_sha256 or ""
        ),
    )

    for scene_id in ("scene_001", "scene_002"):
        script = service.scene_script_editor.get_scene_script(
            TOPIC_ID,
            scene_id,
        )
        if scene_id == "scene_001":
            script_content = dict(script.scene_script or {})
            script_content["narration"] = (
                "Persisted narration for the first stable scene."
            )
            saved = service.scene_script_editor.save_scene_script_draft(
                TOPIC_ID,
                scene_id,
                DraftSaveRequest(
                    content=script_content,
                    expected_content_sha256=(
                        script.summary.content_sha256 or ""
                    ),
                ),
            )
            approval = ApprovalRequest(
                expected_current_content_sha256=(
                    saved.current_content_sha256
                ),
            )
        else:
            approval = ApprovalRequest(
                revision_id=script.summary.approved_revision_id,
            )
        service.scene_script_editor.approve_scene_script(
            TOPIC_ID,
            scene_id,
            approval,
        )

    service.final_script_editor.assemble_from_approved_scene_scripts(
        TOPIC_ID
    )
    final = service.final_script_editor.get_final_script(TOPIC_ID)
    edited_final = (final.final_script or "") + "\nEditor note removed.\n"
    service.final_script_editor.save_final_script_draft(
        TOPIC_ID,
        DraftSaveRequest(
            content=edited_final,
            expected_content_sha256=final.summary.content_sha256 or "",
        ),
    )

    reloaded = service.get_workspace(TOPIC_ID)
    assert reloaded.outline.outline["style"] == "documentary"
    assert [scene.scene_id for scene in reloaded.scenes.scenes] == [
        "scene_002",
        "scene_001",
    ]
    assert reloaded.scenes.scenes[1].scene["visual_summary"] == (
        "Persistent edited visual."
    )
    assert reloaded.final_script.final_script == edited_final


@pytest.fixture
def workspace_server(
    workspace_runtime: dict,
) -> tuple[str, WorkspaceApi]:
    router = WorkspaceApi(workspace_runtime["service"])

    class TestWorkspaceHandler(UIHandler):
        workspace_api_factory = staticmethod(lambda: router)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        TestWorkspaceHandler,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}", router
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_workspace_http_api_load_save_conflict_and_methods(
    workspace_server: tuple[str, WorkspaceApi],
) -> None:
    base_url, _ = workspace_server
    status, workspace = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/workspace",
    )
    assert status == 200
    outline = workspace["outline"]
    edited = dict(outline["outline"])
    edited["title"] = "Edited through HTTP"
    request = {
        "content": edited,
        "expected_content_sha256": outline["summary"]["content_sha256"],
    }

    status, saved = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        request,
    )
    assert status == 200
    assert saved["artifact"]["draft_exists"] is True

    status, conflict = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        request,
    )
    assert status == 409
    assert conflict["error"]["code"] == "ARTIFACT_CONFLICT"

    status, method_error = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        {},
    )
    assert status == 405
    assert method_error["error"]["details"]["allowed_methods"] == ["PUT"]


def test_workspace_http_api_rejects_malformed_and_unsafe_requests(
    workspace_server: tuple[str, WorkspaceApi],
) -> None:
    base_url, _ = workspace_server
    status, malformed = _http_raw(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        b'{"content":',
        "application/json; charset=utf-8",
    )
    assert status == 400
    assert malformed["error"]["code"] == "MALFORMED_JSON"
    assert "Traceback" not in json.dumps(malformed)

    status, media_error = _http_raw(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        b"{}",
        "text/plain",
    )
    assert status == 415
    assert media_error["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"

    status, invalid_path = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/artifacts/scene/../compare"
        "?left_revision_id=one&right_revision_id=two",
    )
    assert status in {400, 404}
    assert "Traceback" not in json.dumps(invalid_path)


def test_workspace_http_api_rejects_oversized_payload_before_reading(
    workspace_server: tuple[str, WorkspaceApi],
) -> None:
    base_url, _ = workspace_server
    host_port = base_url.removeprefix("http://")
    host, raw_port = host_port.rsplit(":", 1)
    connection = HTTPConnection(host, int(raw_port), timeout=5)
    connection.putrequest(
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
    )
    connection.putheader("Content-Type", "application/json")
    connection.putheader(
        "Content-Length",
        str(MAX_JSON_BODY_BYTES + 1),
    )
    connection.endheaders()
    response = connection.getresponse()
    payload = json.loads(response.read().decode("utf-8"))
    connection.close()

    assert response.status == 413
    assert payload["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_workspace_http_history_compare_and_restore(
    workspace_server: tuple[str, WorkspaceApi],
) -> None:
    base_url, _ = workspace_server
    _, outline = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/outline",
    )
    edited = dict(outline["outline"])
    edited["title"] = "History over HTTP"
    _, saved = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        {
            "content": edited,
            "expected_content_sha256": (
                outline["summary"]["content_sha256"]
            ),
        },
    )
    status, _ = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/outline/approve",
        {
            "expected_current_content_sha256": (
                saved["current_content_sha256"]
            )
        },
    )
    assert status == 200
    _, history = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/outline/revisions",
    )
    assert len(history["revisions"]) == 2
    left, right = history["revisions"]

    status, comparison = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/artifacts/outline/outline/compare"
        f"?left_revision_id={left['revision_id']}"
        f"&right_revision_id={right['revision_id']}",
    )
    assert status == 200
    assert comparison["changed"] is True

    status, restored = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/outline/restore",
        {
            "revision_id": left["revision_id"],
            "expected_current_content_sha256": (
                saved["current_content_sha256"]
            ),
        },
    )
    assert status == 200
    assert restored["artifact"]["draft_exists"] is True


def test_workspace_http_scene_crud_preserves_history(
    workspace_server: tuple[str, WorkspaceApi],
) -> None:
    base_url, _ = workspace_server
    _, initial = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/scenes",
    )
    status, added = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/scenes",
        {
            "scene": _scene("api_scene", 3, "API Scene"),
            "expected_scene_plan_content_sha256": (
                initial["scene_plan_content_sha256"]
            ),
        },
    )
    assert status == 201
    assert added["scene_id"] == "api_scene"

    _, after_add = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/scenes",
    )
    order = [
        "api_scene",
        "scene_001",
        "scene_002",
    ]
    status, reordered = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/scenes/reorder",
        {
            "scene_ids": order,
            "expected_scene_plan_content_sha256": (
                after_add["scene_plan_content_sha256"]
            ),
        },
    )
    assert status == 200
    assert [
        scene["scene_id"] for scene in reordered["scenes"]
    ] == order

    _, current = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/scenes/api_scene",
    )
    _, before_delete = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/scenes",
    )
    status, deleted = _http_json(
        base_url,
        "DELETE",
        f"/api/topics/{TOPIC_ID}/scenes/api_scene",
        {
            "expected_scene_plan_content_sha256": (
                before_delete["scene_plan_content_sha256"]
            ),
            "expected_scene_content_sha256": (
                current["summary"]["content_sha256"]
            ),
            "confirm": True,
        },
    )
    assert status == 200
    assert deleted["soft_deleted"] is True


def service_revisions(
    service: TopicWorkspaceService,
    artifact_ref: ArtifactRef,
) -> list:
    return service.editor.revision_store.list_revisions(
        TOPIC_ID,
        artifact_ref,
    )


def _http_json(
    base_url: str,
    method: str,
    path: str,
    payload: dict | None = None,
) -> tuple[int, dict]:
    body = (
        json.dumps(payload).encode("utf-8")
        if payload is not None
        else None
    )
    headers = (
        {"Content-Type": "application/json; charset=utf-8"}
        if body is not None
        else {}
    )
    return _send_request(base_url, method, path, body, headers)


def _http_raw(
    base_url: str,
    method: str,
    path: str,
    body: bytes,
    content_type: str,
) -> tuple[int, dict]:
    return _send_request(
        base_url,
        method,
        path,
        body,
        {"Content-Type": content_type},
    )


def _send_request(
    base_url: str,
    method: str,
    path: str,
    body: bytes | None,
    headers: dict[str, str],
) -> tuple[int, dict]:
    request = Request(
        f"{base_url}{path}",
        data=body,
        method=method,
        headers=headers,
    )
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        return (
            response.status,
            json.loads(response.read().decode("utf-8")),
        )


def _raise_unknown_topic(topic_id: str):
    raise ValidationError(f"Unknown topic: {topic_id}")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _outline() -> dict:
    return {
        "topic": TOPIC_ID,
        "title": "Demo Workspace",
        "language": "en",
        "target_duration_sec": 120,
        "style": "educational",
        "sections": [
            {
                "id": "section_001",
                "title": "Introduction",
                "purpose": "Introduce the topic.",
                "key_points": ["First point."],
                "estimated_duration_sec": 120,
            }
        ],
    }


def _scene(scene_id: str, order: int, title: str) -> dict:
    return {
        "id": scene_id,
        "section_id": "section_001",
        "order": order,
        "title": title,
        "narration_goal": f"Explain {title.lower()}.",
        "narration": "",
        "duration_sec_estimate": 60,
        "visual_summary": f"Visuals for {title.lower()}.",
        "mood": "clear",
        "image_count": 2,
        "fact_claim_ids": [],
        "status": "planned",
    }


def _scenes() -> dict:
    return {
        "topic": TOPIC_ID,
        "scenes": [
            _scene("scene_001", 1, "Opening"),
            _scene("scene_002", 2, "Details"),
        ],
    }


def _scene_scripts() -> dict:
    return {
        "topic": TOPIC_ID,
        "scenes": [
            {
                "id": "scene_001",
                "title": "Opening",
                "narration": "Opening narration explains the topic.",
                "word_count": 5,
                "estimated_duration_sec": 60,
                "status": "written",
            },
            {
                "id": "scene_002",
                "title": "Details",
                "narration": "Detailed narration completes the topic.",
                "word_count": 5,
                "estimated_duration_sec": 60,
                "status": "written",
            },
        ],
    }


def _final_script() -> str:
    return (
        "Title: Demo Workspace\n\n"
        "Scene 1: Opening\n"
        "Opening narration explains the topic.\n\n"
        "Scene 2: Details\n"
        "Detailed narration completes the topic.\n"
    )
