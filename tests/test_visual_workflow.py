"""Exercise visual asset generation, selection and review."""

from __future__ import annotations

import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from core.application.visuals import VisualStore, VisualWorkflowService
from core.domain.artifacts.revision import ArtifactKind
from core.domain.thumbnail_hypotheses import PROMISE_REVIEW_CHECKS
from core.production.visuals import VisualProcessor
from core.production.visuals.providers import LocalHttpVisualProvider
from exceptions.validation import ValidationError


FINAL_REVISION = "rev_final_visual"


class _Ids:
    def __init__(self) -> None:
        self.value = 0

    def __call__(self, prefix: str) -> str:
        self.value += 1
        return f"{prefix}_{self.value:04d}"


class _RevisionStore:
    def __init__(self, texts: dict[str, str]) -> None:
        self.texts = texts

    def load_revision(self, topic, artifact_ref, revision_id):
        del topic, revision_id
        if artifact_ref.kind is ArtifactKind.OUTLINE:
            return SimpleNamespace(content={"story_plan": _story_plan()})
        return SimpleNamespace(
            content={"narration": self.texts[artifact_ref.item_id]}
        )


class _Workspace:
    def __init__(
        self,
        data_dir: Path,
        output_dir: Path,
        texts: dict[str, str],
    ) -> None:
        self.data_dir = data_dir
        self.output_dir = output_dir
        self.editor = SimpleNamespace(revision_store=_RevisionStore(texts))
        self._texts = texts

    def get_workspace(self, topic: str):
        del topic
        scenes = tuple(
            SimpleNamespace(
                scene_id=scene_id,
                scene={
                    "title": scene_id.replace("_", " ").title(),
                    "visual_summary": f"Documentary visual for {scene_id}",
                    "mood": "grounded",
                    "image_count": 1,
                    "duration_sec_estimate": 20,
                    "beats": [
                        {
                            "beat_id": f"beat_{scene_id}",
                            "function": "evidence",
                            "summary": f"Develop the evidence for {scene_id}.",
                            "script_range": f"{scene_id}:0%-100%",
                            "visual_intent": "PROVE",
                            "expected_duration_sec": 20,
                            "evidence_requirement": "Use approved evidence.",
                            "source_ids": [],
                            "re_hook": None,
                            "payoff": None,
                            "schema_version": 1,
                        }
                    ],
                },
            )
            for scene_id in self._texts
        )
        scripts = tuple(
            SimpleNamespace(
                scene_id=scene_id,
                summary=SimpleNamespace(
                    approved_revision_id=f"rev_script_{scene_id}"
                ),
            )
            for scene_id in self._texts
        )
        return SimpleNamespace(
            outline=SimpleNamespace(
                summary=SimpleNamespace(
                    approved_revision_id="rev_outline_visual"
                )
            ),
            final_script=SimpleNamespace(
                summary=SimpleNamespace(approved_revision_id=FINAL_REVISION)
            ),
            scenes=SimpleNamespace(
                scenes=scenes,
                scene_plan_summary=SimpleNamespace(
                    approved_revision_id="rev_scene_plan_visual"
                ),
            ),
            scene_scripts=scripts,
        )


@pytest.fixture
def visual_service(tmp_path: Path) -> VisualWorkflowService:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topic_dir = data_dir / "visual_demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text(
        "script:\n  style: documentary\n",
        encoding="utf-8",
    )
    texts = {
        "scene_one": "The opening introduces a verified idea.",
        "scene_two": "The conclusion connects evidence to action.",
    }
    workspace = _Workspace(data_dir, output_dir, texts)
    return VisualWorkflowService(
        workspace_service=workspace,
        store=VisualStore(data_dir=data_dir, output_dir=output_dir),
        processor=VisualProcessor(
            video_probe=lambda path: {
                "width": 1920,
                "height": 1080,
                "duration_sec": 4.5,
            }
        ),
        clock=lambda: datetime(2026, 7, 31, tzinfo=timezone.utc),
        id_factory=_Ids(),
    )


def _png(width: int = 1280, height: int = 720, *, alpha: bool = False) -> bytes:
    mode = "RGBA" if alpha else "RGB"
    color = (30, 80, 140, 180) if alpha else (30, 80, 140)
    image = Image.new(mode, (width, height), color)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def _license() -> dict[str, object]:
    return {
        "license_name": "Owned production asset",
        "usage_notes": "Created for this project.",
        "commercial_use_allowed": True,
    }


def _story_plan() -> dict[str, object]:
    return {
        "audience": "Evidence-minded general viewers",
        "core_promise": "Explain how the documented mechanism changed the outcome.",
        "opening_hook": "One omitted record changes the familiar explanation",
        "primary_question": "What does the complete evidence actually show?",
        "causal_spine": ["Record", "Mechanism", "Outcome"],
        "tension_or_uncertainty": "The incomplete record supports a simpler story.",
        "evidence_progression": ["Primary source", "Mechanism", "Outcome"],
        "curiosity_gaps": ["Which record changes the interpretation?"],
        "re_hook_points": ["Return to the omitted record."],
        "mini_payoffs": ["Resolve the mechanism."],
        "final_payoff": "The full record supports a narrower conclusion.",
        "practical_conclusion": "Preserve the evidence boundary.",
        "callback": "Return to the familiar explanation.",
        "optional_cta": None,
        "strategy_preset": "documentary_v1",
        "strategy_version": "story_strategy_v1",
        "schema_version": 1,
    }


def test_prompt_generation_preview_and_revision_history(
    visual_service: VisualWorkflowService,
) -> None:
    generated = visual_service.generate_prompts("visual_demo")
    scene_id = generated["prompts"][0]["scene_id"]
    preview = visual_service.preview_prompt("visual_demo", scene_id)
    saved = visual_service.save_prompt(
        "visual_demo",
        scene_id,
        {"camera": "Low-angle tracking shot", "seed": 42},
    )["prompt"]
    workspace = visual_service.get_workspace("visual_demo")
    scene = next(item for item in workspace["scenes"] if item["scene_id"] == scene_id)

    assert "Scene:" in preview["rendered_prompt"]
    assert saved["parent_prompt_revision_id"] == generated["prompts"][0][
        "prompt_revision_id"
    ]
    assert len(scene["prompt_selection"]["revisions"]) == 2
    assert scene["active_prompt"]["camera"] == "Low-angle tracking shot"


def test_visual_workspace_exposes_revision_bound_event_plan(
    visual_service: VisualWorkflowService,
) -> None:
    plan = visual_service.get_workspace("visual_demo")["visual_event_plan"]

    assert plan["available"] is True
    assert plan["final_script_revision_id"] == FINAL_REVISION
    assert plan["scene_plan_revision_id"] == "rev_scene_plan_visual"
    assert plan["metrics"]["planned_beat_coverage_rate"] == 1.0
    assert 5 <= plan["metrics"]["average_visual_event_cadence_sec"] <= 10
    assert plan["human_review_required"] is True


def test_thumbnail_hypotheses_require_complete_revision_bound_review(
    visual_service: VisualWorkflowService,
) -> None:
    hypotheses = visual_service.get_workspace("visual_demo")[
        "thumbnail_hypotheses"
    ]
    checklist = [
        {
            "check_id": check_id,
            "acknowledged": True,
            "note": f"Reviewed {check_id} against the approved promise.",
        }
        for check_id in PROMISE_REVIEW_CHECKS
    ]

    review = visual_service.save_thumbnail_promise_review(
        "visual_demo",
        set_sha256=hypotheses["set_sha256"],
        selected_hypothesis_id=hypotheses["hypotheses"][0]["hypothesis_id"],
        operator_id="editor@example.com",
        decision="REVISIONS_REQUIRED",
        notes="The evidence boundary needs a more literal visual concept.",
        checklist=checklist,
    )
    reloaded = visual_service.get_workspace("visual_demo")[
        "thumbnail_hypotheses"
    ]

    assert len(hypotheses["hypotheses"]) == 3
    assert hypotheses["human_review_required"] is True
    assert review.set_sha256 == hypotheses["set_sha256"]
    assert reloaded["promise_review"]["stale"] is False
    assert reloaded["promise_review"]["review"]["decision"] == (
        "REVISIONS_REQUIRED"
    )
    with pytest.raises(ValidationError, match="current hypotheses"):
        visual_service.save_thumbnail_promise_review(
            "visual_demo",
            set_sha256="0" * 64,
            selected_hypothesis_id=hypotheses["hypotheses"][0][
                "hypothesis_id"
            ],
            operator_id="editor@example.com",
            decision="APPROVED",
            notes="A stale review must be rejected.",
            checklist=checklist,
        )
    with pytest.raises(ValidationError, match="current contract"):
        visual_service.save_thumbnail_promise_review(
            "visual_demo",
            set_sha256=hypotheses["set_sha256"],
            selected_hypothesis_id=hypotheses["hypotheses"][0][
                "hypothesis_id"
            ],
            operator_id="editor@example.com",
            decision="APPROVED",
            notes="An incomplete review must be rejected.",
            checklist=checklist[:-1],
        )


def test_manual_image_validation_duplicate_and_safety(
    visual_service: VisualWorkflowService,
) -> None:
    visual_service.generate_prompts("visual_demo")
    low_resolution = _png(640, 360, alpha=True)
    first = visual_service.import_scene_asset(
        "visual_demo",
        "scene_one",
        "primary",
        filename="first.png",
        content=low_resolution,
    )
    duplicate = visual_service.import_scene_asset(
        "visual_demo",
        "scene_one",
        "secondary",
        filename="copy.png",
        content=low_resolution,
    )

    assert "low resolution: 640x360" in first["validation"]["warnings"]
    assert "visual contains transparency" in first["validation"]["warnings"]
    assert "license metadata is missing" in first["validation"]["warnings"]
    assert "duplicate visual content hash" in duplicate["validation"]["warnings"]
    with pytest.raises(ValidationError, match="signature"):
        visual_service.import_scene_asset(
            "visual_demo",
            "scene_one",
            "primary",
            filename="broken.png",
            content=b"not-png",
        )
    with pytest.raises(ValidationError, match="path"):
        visual_service.import_scene_asset(
            "visual_demo",
            "scene_one",
            "primary",
            filename="../escape.png",
            content=_png(),
        )
    with pytest.raises(ValidationError, match="active scene"):
        visual_service.import_scene_asset(
            "visual_demo",
            "retired_scene",
            "primary",
            filename="safe.png",
            content=_png(),
        )


def test_visual_workspace_uses_indexed_paths_and_streaming_hashes(
    visual_service: VisualWorkflowService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    visual_service.generate_prompts("visual_demo")
    imported = visual_service.import_scene_asset(
        "visual_demo",
        "scene_one",
        "primary",
        filename="indexed.png",
        content=_png(),
    )
    original_glob = Path.glob

    def guarded_glob(path: Path, pattern: str):
        if pattern.startswith("revisions/*/*/"):
            raise AssertionError("indexed visual lookup must not glob")
        return original_glob(path, pattern)

    def refuse_read_bytes(path: Path) -> bytes:
        raise AssertionError(f"visual checksum must stream: {path}")

    monkeypatch.setattr(Path, "glob", guarded_glob)
    monkeypatch.setattr(Path, "read_bytes", refuse_read_bytes)

    workspace = visual_service.store.list_workspace("visual_demo")

    revisions = workspace["scenes"]["scene_one"]["slots"]["primary"][
        "revisions"
    ]
    assert revisions[0]["asset_revision_id"] == imported["asset"][
        "asset_revision_id"
    ]


def test_manual_video_import_uses_probe_and_preview(
    visual_service: VisualWorkflowService,
) -> None:
    visual_service.generate_prompts("visual_demo")
    content = b"\x00\x00\x00\x18ftypisom" + b"video-payload"
    imported = visual_service.import_scene_asset(
        "visual_demo",
        "scene_one",
        "transition",
        filename="transition.mp4",
        content=content,
        license_metadata=_license(),
    )
    revision = imported["asset"]
    preview, content_type = visual_service.asset_content(
        "visual_demo",
        revision["asset_revision_id"],
        preview=True,
    )

    assert revision["media_type"] == "video"
    assert revision["duration_sec"] == 4.5
    assert preview.startswith(b"\x89PNG")
    assert content_type == "image/png"


def test_slot_replacement_approval_and_history_protection(
    visual_service: VisualWorkflowService,
) -> None:
    visual_service.generate_prompts("visual_demo")
    first = visual_service.import_scene_asset(
        "visual_demo",
        "scene_one",
        "primary",
        filename="first.png",
        content=_png(),
        license_metadata=_license(),
    )["asset"]
    visual_service.approve(
        "visual_demo",
        "scene_one",
        "primary",
        first["asset_revision_id"],
    )
    second = visual_service.import_scene_asset(
        "visual_demo",
        "scene_one",
        "primary",
        filename="replacement.png",
        content=_png(1280, 800),
        license_metadata=_license(),
    )["asset"]
    workspace = visual_service.get_workspace("visual_demo")
    slot = workspace["scenes"][0]["slots"]["primary"]

    assert slot["selection"]["approved_revision_id"] == first[
        "asset_revision_id"
    ]
    assert slot["selection"]["active_revision_id"] == second[
        "asset_revision_id"
    ]
    detached = visual_service.detach("visual_demo", "scene_one", "primary")
    assert detached["history_preserved"] is True
    assert len(
        visual_service.get_workspace("visual_demo")["scenes"][0]["slots"][
            "primary"
        ]["selection"]["revision_ids"]
    ) == 2
    with pytest.raises(ValidationError, match="explicit detach confirmation"):
        visual_service.detach("visual_demo", "scene_one", "primary")
    confirmed = visual_service.detach(
        "visual_demo",
        "scene_one",
        "primary",
        confirm_approved=True,
    )
    assert confirmed["detached_revision_id"] == first["asset_revision_id"]


def test_scene_coverage_and_manifest_include_license_metadata(
    visual_service: VisualWorkflowService,
) -> None:
    visual_service.generate_prompts("visual_demo")
    before = visual_service.get_workspace("visual_demo")
    assert before["coverage"]["ready"] is False

    for index, scene_id in enumerate(("scene_one", "scene_two"), start=1):
        asset = visual_service.import_scene_asset(
            "visual_demo",
            scene_id,
            "primary",
            filename=f"scene-{index}.png",
            content=_png(1280 + index * 16, 720),
            license_metadata=_license(),
        )["asset"]
        visual_service.approve(
            "visual_demo",
            scene_id,
            "primary",
            asset["asset_revision_id"],
        )

    after = visual_service.get_workspace("visual_demo")
    manifest = visual_service.build_manifest("visual_demo")

    assert after["coverage"] == {
        "ready": True,
        "active_scene_count": 2,
        "covered_scene_count": 2,
        "missing": [],
    }
    assert manifest["coverage_ready"] is True
    assert len(manifest["assets"]) == 2
    assert all(item["license"]["license_name"] for item in manifest["assets"])


def test_mock_generation_creates_valid_scene_visual(
    visual_service: VisualWorkflowService,
) -> None:
    visual_service.generate_prompts("visual_demo")
    generated = visual_service.generate(
        "visual_demo",
        scene_ids=["scene_one"],
        slot_kind="primary",
    )["assets"][0]
    workspace = visual_service.get_workspace("visual_demo")
    scene = workspace["scenes"][0]

    assert generated["provider"] == "mock"
    assert generated["source_type"] == "generated"
    assert generated["width"] == 1280
    assert generated["height"] == 720
    assert scene["slots"]["primary"]["validation"]["valid"] is True


def test_thumbnail_validation_generation_and_approval(
    visual_service: VisualWorkflowService,
) -> None:
    with pytest.raises(ValidationError, match="aspect ratio"):
        visual_service.import_thumbnail(
            "visual_demo",
            filename="square.png",
            content=_png(1280, 1280),
            license_metadata=_license(),
        )
    with pytest.raises(ValidationError, match="at least 1280x720"):
        visual_service.import_thumbnail(
            "visual_demo",
            filename="small.png",
            content=_png(640, 360),
            license_metadata=_license(),
        )

    generated = visual_service.generate_thumbnail(
        "visual_demo",
        prompt="A clear evidence-led title image",
        seed=17,
    )
    revision = generated["thumbnail"]
    visual_service.approve_thumbnail(
        "visual_demo",
        revision["thumbnail_revision_id"],
    )
    workspace = visual_service.get_workspace("visual_demo")
    preview, mime_type = visual_service.thumbnail_content(
        "visual_demo",
        revision["thumbnail_revision_id"],
        preview=True,
    )

    assert revision["prompt"] == "A clear evidence-led title image"
    assert revision["title_safe_area"] == {
        "left": 0.08,
        "top": 0.08,
        "right": 0.92,
        "bottom": 0.92,
    }
    assert workspace["thumbnail"]["approval_state"] == "approved"
    assert preview.startswith(b"\x89PNG")
    assert mime_type == "image/png"


def test_local_http_provider_request_mapping_and_endpoint_safety(
    visual_service: VisualWorkflowService,
) -> None:
    prompt = visual_service.generate_prompts("visual_demo", ["scene_one"])[
        "prompts"
    ][0]
    revision = visual_service.store.load_prompt(
        "visual_demo",
        prompt["prompt_revision_id"],
    )
    captured: dict[str, object] = {}

    def transport(request, timeout):
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _png(), "image/png", "http://127.0.0.1:8188/generate"

    response = LocalHttpVisualProvider(
        endpoint="http://127.0.0.1:8188/generate",
        timeout_sec=12,
        transport=transport,
    ).generate(revision, seed=99)

    assert captured["payload"]["negative_prompt"] == revision.negative_prompt
    assert captured["payload"]["width"] == 1280
    assert captured["payload"]["height"] == 720
    assert captured["timeout"] == 12
    assert response.provider == "local_http"
    assert response.seed == 99
    with pytest.raises(ValidationError, match="loopback"):
        LocalHttpVisualProvider(endpoint="https://example.com/generate")


@pytest.mark.skipif(
    os.getenv("TOYOUGEN_VISUAL_PROVIDER_SMOKE") != "1",
    reason="opt-in local visual provider smoke test",
)
def test_optional_local_visual_provider_smoke(
    visual_service: VisualWorkflowService,
) -> None:
    if not os.getenv("TOYOUGEN_VISUAL_ENDPOINT"):
        pytest.skip("TOYOUGEN_VISUAL_ENDPOINT is not configured")
    visual_service.generate_prompts("visual_demo", ["scene_one"])
    generated = visual_service.generate(
        "visual_demo",
        scene_ids=["scene_one"],
        provider="local_http",
    )["assets"][0]
    assert generated["provider"] == "local_http"
    assert generated["width"] > 0
    assert generated["height"] > 0
