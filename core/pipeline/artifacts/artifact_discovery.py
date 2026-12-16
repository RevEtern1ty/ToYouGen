"""Find reusable artifacts in a topic output directory."""

from pathlib import Path

from core.pipeline.artifacts import ARTIFACT_SPECS, is_complete_artifact


def discover_artifacts(topic_dir: Path) -> dict[str, str]:
    """
    Rebuild known pipeline artifacts from existing files on disk.
    This allows step auto-skip across separate pipeline runs.
    """

    artifacts: dict[str, str] = {}

    for spec in ARTIFACT_SPECS:
        path = topic_dir / spec.path

        if spec.kind == "file":
            if is_complete_artifact(spec.key, path):
                artifacts[spec.key] = str(path)
            continue

        if spec.kind == "directory":
            if is_complete_artifact(spec.key, path):
                artifacts[spec.key] = str(path)
            continue

        raise ValueError(f"Unknown artifact kind: {spec.kind}")

    return artifacts
