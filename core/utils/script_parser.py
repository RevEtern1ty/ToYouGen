from pathlib import Path


def extract_scenes(script_path: Path) -> list[str]:

    """
    Extract scenes from script file.

    Accepts both string path and Path object.
    Returns a list of non-empty lines for now.
    """

    script_path = Path(script_path)

    lines = script_path.read_text(encoding="utf-8").splitlines()

    scenes = [l.strip() for l in lines if l.strip()]

    return scenes