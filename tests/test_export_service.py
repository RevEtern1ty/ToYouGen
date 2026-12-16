"""Verify standalone script formats and the exact content exported."""

import json
from pathlib import Path

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.export_service import ExportService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.products.etsy.generate_markdown import build_markdown


def test_export_service_writes_approved_final_script_txt_md_and_json(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_final",
    ).create_revision("demo", ref, "Line one.\nLine two.")
    ApprovalService(
        approval_store,
        revision_store,
    ).approve_revision("demo", ref, revision.revision_id)
    service = ExportService(
        output_dir,
        revision_store=revision_store,
        approval_store=approval_store,
    )

    txt = service.export_final_script("demo", export_format="txt")
    md = service.export_final_script("demo", export_format="md")
    json_export = service.export_final_script("demo", export_format="json")

    assert txt.target_id == "rev_final"
    assert md.target_id == txt.target_id
    assert (output_dir / "demo" / "exports" / "final_script_revision_rev_final.txt").read_text(
        encoding="utf-8"
    ) == "Line one.\nLine two.\n"
    assert (output_dir / "demo" / "exports" / "final_script_revision_rev_final.md").read_text(
        encoding="utf-8"
    ) == build_markdown("demo", "Line one.\nLine two.")
    payload = json.loads(
        (output_dir / "demo" / "exports" / "final_script_revision_rev_final.json").read_text(
            encoding="utf-8"
        )
    )
    assert payload["content"] == "Line one.\nLine two."
    assert json_export.format == "json"


def test_export_service_exports_immutable_revision_snapshotted_from_draft(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_final",
    ).create_revision("demo", ref, "Base script.")
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content="Approved draft script.",
    )
    ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_current_draft("demo", ref)

    result = ExportService(
        output_dir,
        revision_store=revision_store,
        draft_store=draft_store,
        approval_store=approval_store,
    ).export_final_script("demo", export_format="txt")

    assert result.target_kind == "revision"
    assert result.target_id != "draft_current"
    assert Path(result.path).read_text(encoding="utf-8") == "Approved draft script.\n"
