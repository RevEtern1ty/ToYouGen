from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "quality.yml"


def test_quality_workflow_defines_the_required_ten_jobs() -> None:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    jobs = document["jobs"]
    assert set(jobs) == {
        "fast-gates",
        "windows-short-path",
        "windows-long-path",
        "real-media",
        "browser-states",
        "security",
        "localization",
        "package-smoke",
        "golden-export",
        "nightly-scale",
    }
    assert len(jobs) == 10


def test_quality_workflow_covers_release_qualification_contracts() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")
    document = yaml.safe_load(source)
    assert "Development-step-*" in document[True]["push"]["branches"]
    for length in (240, 260, 280, 320):
        assert str(length) in source
    assert "test_real_ffmpeg_rendering.py" in source
    assert "if ($skips -ne 0)" in source
    assert "check_repository_language.py" in source
    assert "test_multilingual_fact_safety.py" in source
    assert "verify_release_package.py" in source
    assert "Release builds are not reproducible" in source
    assert "test_phase6_scale_contracts.py" in source
    assert "github.event_name == 'schedule'" in source
    assert "Get-ChildItem ui/frontend -Filter *.js" in source
    assert "node --check $_.FullName" in source
