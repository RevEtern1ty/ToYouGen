"""Check when changed inputs invalidate previously generated outputs."""

import json
from pathlib import Path

import core.pipeline.pipeline as pipeline
from core.production.content.script_integrity import calculate_script_sha256
from core.domain.config.generation_config import GenerationConfig
from core.pipeline.registry.step_registry import StepDefinition


def test_unchanged_profile_reuses_complete_artifact(tmp_path, monkeypatch):
    runtime = _isolated_pipeline(tmp_path, monkeypatch)

    first = pipeline.run("demo", mock=True, product="text")
    second = pipeline.run("demo", mock=True, product="text")

    assert first.steps[0].message == "done"
    assert second.steps[0].message == "skipped"
    assert runtime["calls"] == 1


def test_mock_artifact_is_not_reused_by_real_profile(tmp_path, monkeypatch):
    runtime = _isolated_pipeline(tmp_path, monkeypatch)

    pipeline.run("demo", mock=True, product="text")
    runtime["config"] = _config(provider="local_http")
    result = pipeline.run("demo", mock=False, product="text")

    assert result.mode == "REAL"
    assert result.text_provider == "local_http"
    assert result.steps[0].message == "done"
    assert runtime["calls"] == 2


def test_context_change_invalidates_previous_run(tmp_path, monkeypatch):
    runtime = _isolated_pipeline(tmp_path, monkeypatch)

    pipeline.run("demo", mock=True, product="text")
    context_path = runtime["data_root"] / "demo" / "context.txt"
    context_path.write_text("Changed source context.", encoding="utf-8")
    result = pipeline.run("demo", mock=True, product="text")

    assert result.steps[0].message == "done"
    assert runtime["calls"] == 2


def test_effective_config_change_invalidates_previous_run(tmp_path, monkeypatch):
    runtime = _isolated_pipeline(tmp_path, monkeypatch)

    pipeline.run("demo", mock=True, product="text")
    runtime["config"] = _config(model="changed-model")
    result = pipeline.run("demo", mock=True, product="text")

    assert result.steps[0].message == "done"
    assert runtime["calls"] == 2


def test_stale_explicit_resume_falls_back_to_full_rebuild(tmp_path, monkeypatch):
    runtime = _isolated_pipeline(tmp_path, monkeypatch, two_steps=True)

    pipeline.run("demo", mock=True, product="text")
    context_path = runtime["data_root"] / "demo" / "context.txt"
    context_path.write_text("Changed source context.", encoding="utf-8")
    result = pipeline.run(
        "demo",
        mock=True,
        product="text",
        resume_from="second_step",
    )

    assert [step.name for step in result.steps] == ["first_step", "second_step"]
    assert runtime["calls"] == 4


def test_pipeline_result_persists_secret_free_provenance(tmp_path, monkeypatch):
    runtime = _isolated_pipeline(tmp_path, monkeypatch)

    pipeline.run("demo", mock=True, product="text")

    saved = json.loads(
        (runtime["output_root"] / "demo" / "pipeline_result.json").read_text(
            encoding="utf-8"
        )
    )
    provenance = saved["provenance"]
    assert len(provenance["fingerprint"]) == 64
    assert len(provenance["config_sha256"]) == 64
    assert provenance["execution"] == {
        "mode": "MOCK",
        "product": "text",
        "text_provider": "mock",
    }
    assert "endpoint" not in json.dumps(provenance)


def _isolated_pipeline(tmp_path: Path, monkeypatch, *, two_steps: bool = False):
    data_root = tmp_path / "data"
    output_root = tmp_path / "output"
    topic_dir = data_root / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "topic.yaml").write_text(
        "id: demo\ntitle: Demo\nstatus: approved\n",
        encoding="utf-8",
    )
    (topic_dir / "context.txt").write_text(
        "Stable source context.",
        encoding="utf-8",
    )
    (topic_dir / "config.yaml").write_text("{}\n", encoding="utf-8")
    runtime = {
        "calls": 0,
        "config": _config(),
        "data_root": data_root,
        "output_root": output_root,
    }

    def first_step(topic, artifacts=None, mock=False):
        runtime["calls"] += 1
        path = output_root / topic / "script.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Scene 1: Stable generated narration.", encoding="utf-8")
        return {"script_path": str(path)}

    def second_step(topic, artifacts=None, mock=False):
        runtime["calls"] += 1
        path = output_root / topic / "script_validation.json"
        script_path = output_root / topic / "script.txt"
        script = script_path.read_text(encoding="utf-8")
        script_text = script.strip()
        path.write_text(
            json.dumps(
                {
                    "valid": True,
                    "script_path": str(script_path),
                    "script_sha256": calculate_script_sha256(script_path),
                    "char_count": len(script_text),
                    "word_count": len(script_text.split()),
                    "line_count": len(
                        [line for line in script.splitlines() if line.strip()]
                    ),
                    "min_script_chars": 20,
                    "mock": mock,
                    "timestamp": "2026-01-01T00:00:00+00:00",
                }
            ),
            encoding="utf-8",
        )
        return {"script_validation_path": str(path)}

    steps = [
        StepDefinition(
            name="first_step",
            fn=first_step,
            produces=["script_path"],
        )
    ]
    if two_steps:
        steps.append(
            StepDefinition(
                name="second_step",
                fn=second_step,
                produces=["script_validation_path"],
                requires=["script_path"],
                depends_on=["first_step"],
            )
        )

    monkeypatch.setattr(pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(pipeline, "build_pipeline_steps", lambda product: steps)
    monkeypatch.setattr(
        pipeline,
        "load_generation_config",
        lambda topic_path: runtime["config"],
    )
    monkeypatch.setattr(pipeline, "validate_topic_lifecycle", lambda *a, **k: "approved")
    monkeypatch.setattr(pipeline, "update_status", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "is_step_locked", lambda topic, step: False)
    return runtime


def _config(*, provider: str = "mock", model: str = "test-model"):
    return GenerationConfig.from_dict(
        {
            "script": {
                "generation": {
                    "provider": provider,
                    "endpoint": "http://localhost:11434/api/generate",
                    "model": model,
                }
            },
            "pipeline": {
                "retry_count": 1,
                "step_timeout_sec": 5,
            },
        }
    )
