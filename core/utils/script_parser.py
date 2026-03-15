from pathlib import Path


def extract_scenes(script_path: Path) -> list[str]:

    lines = script_path.read_text(encoding="utf-8").splitlines()

    scenes = [l.strip() for l in lines if l.strip()]

    return scenes