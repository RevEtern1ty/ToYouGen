import hashlib
import json

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.export.video_package_service import VideoPackageService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_video_package_uses_approved_revisions_and_reports_missing_media(tmp_path):
    output_dir, data_dir, exports_dir = _project(tmp_path)
    _seed_approved_text(output_dir)
    _write_quality(output_dir)

    result = VideoPackageService(
        output_dir,
        data_dir,
        exports_dir,
    ).build("demo", export_id="export_001")

    root = exports_dir / "demo" / "export_001"
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    assert result.publish_readiness == "READY_WITH_WARNINGS"
    assert manifest["approved_revision_ids"]["final_script"] == "rev_final"
    assert manifest["content_hashes"]["final_script"]
    assert set(manifest["missing_assets"]) == {
        "final_voiceover",
        "thumbnail",
        "scene_visuals",
    }
    assert (root / "script" / "final_script.txt").read_text(
        encoding="utf-8"
    ) == "Approved final script.\n"
    assert (root / "script" / "scene_scripts" / "scene_001.json").is_file()
    assert (root / "prompts" / "active_prompt_revisions.json").is_file()
    assert (root / "visuals" / "scene_manifest.json").is_file()
    assert (root / "project" / "approved_revisions.json").is_file()
    assert (root / "quality" / "validation_report.json").is_file()
    assert (root / "quality" / "fact_check_report.json").is_file()


def test_video_package_is_not_ready_without_current_quality_reports(tmp_path):
    output_dir, data_dir, exports_dir = _project(tmp_path)
    _seed_approved_text(output_dir)

    result = VideoPackageService(
        output_dir,
        data_dir,
        exports_dir,
    ).build("demo", export_id="export_002")

    manifest = json.loads(
        (exports_dir / "demo" / "export_002" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert result.publish_readiness == "NOT_READY"
    assert "current validation report is required" in manifest["blocking_reasons"]


def test_manual_assets_can_promote_complete_package_to_ready(tmp_path):
    output_dir, data_dir, exports_dir = _project(tmp_path)
    _seed_approved_text(output_dir)
    _write_quality(output_dir)
    service = VideoPackageService(output_dir, data_dir, exports_dir)
    service.build("demo", export_id="export_003")
    voice = tmp_path / "voice.wav"
    image = tmp_path / "scene.png"
    thumbnail = tmp_path / "thumb.jpg"
    voice.write_bytes(b"voice")
    image.write_bytes(b"image")
    thumbnail.write_bytes(b"thumb")

    service.attach_manual_asset(
        "demo",
        "export_003",
        asset_type="final_voiceover",
        source=voice,
    )
    service.attach_manual_asset(
        "demo",
        "export_003",
        asset_type="scene_image",
        source=image,
        scene_id="scene_001",
    )
    result = service.attach_manual_asset(
        "demo",
        "export_003",
        asset_type="thumbnail",
        source=thumbnail,
    )

    assert result["publish_readiness"] == "READY"
    assert result["missing_assets"] == []


def _project(tmp_path):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    exports_dir = tmp_path / "exports"
    (data_dir / "demo").mkdir(parents=True)
    (data_dir / "demo" / "config.yaml").write_text("", encoding="utf-8")
    return output_dir, data_dir, exports_dir


def _seed_approved_text(output_dir):
    revisions = RevisionStore(output_dir)
    approvals = ApprovalStore(output_dir)
    drafts = DraftStore(output_dir)
    service = ArtifactRevisionService(revisions)
    items = [
        (
            ArtifactRef(ArtifactKind.OUTLINE),
            "rev_outline",
            {"topic": "demo", "title": "Demo", "sections": []},
        ),
        (
            ArtifactRef(ArtifactKind.SCENES),
            "rev_scenes",
            {"topic": "demo", "scenes": [{"id": "scene_001", "title": "Opening", "image_count": 1}]},
        ),
        (
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, "scene_001"),
            "rev_scene_001",
            {"id": "scene_001", "title": "Opening", "narration": "Approved narration."},
        ),
        (
            ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            "rev_final",
            "Approved final script.",
        ),
    ]
    for ref, revision_id, content in items:
        revision = ArtifactRevisionService(
            revisions,
            id_factory=lambda revision_id=revision_id: revision_id,
        ).create_revision("demo", ref, content)
        ApprovalService(approvals, revisions, drafts).approve_revision(
            "demo",
            ref,
            revision.revision_id,
        )


def _write_quality(output_dir):
    script = "Approved final script."
    script_hash = hashlib.sha256(script.encode("utf-8")).hexdigest()
    topic = output_dir / "demo"
    topic.mkdir(parents=True, exist_ok=True)
    binding = {
        "target_id": "rev_final",
        "revision_id": "rev_final",
        "script_sha256": script_hash,
    }
    for name in ("script_validation.json", "script_fact_report.json"):
        (topic / name).write_text(
            json.dumps(
                {
                    "script_sha256": script_hash,
                    "artifact_binding": binding,
                }
            ),
            encoding="utf-8",
        )
