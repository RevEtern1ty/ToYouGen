"""Extract scene boundaries and text from a structured script."""

from pathlib import Path


def extract_scenes(script_path: Path,*,min_scene_count: int = 1,strip_lines: bool = True,) -> list[str]:

    """
    Extract scenes from script file.

    Accepts both string path and Path object.
    Returns a list of non-empty lines for now.
    """

    script_path = Path(script_path)

    if not script_path.exists():
        raise FileNotFoundError(f"Script file not found: {script_path}")

    if not script_path.is_file():
        raise ValueError(f"Script path is not a file: {script_path}")

    content = script_path.read_text(encoding="utf-8")

    if not content.strip():
        raise ValueError(f"Script file is empty: {script_path}")

    lines = content.splitlines()

    if strip_lines:
        scenes = [line.strip() for line in lines if line.strip()]
    else:
        scenes = [line for line in lines if line.strip()]

    if len(scenes) < min_scene_count:
        raise ValueError(
            f"Expected at least {min_scene_count} scenes, got {len(scenes)} | {script_path}"
        )

    return scenes