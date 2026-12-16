"""Exercise atomic storage at a requested absolute Windows path length."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_write_text,
)
from core.infrastructure.storage.path_policy import native_path, path_exists


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-length", type=int, required=True)
    parser.add_argument(
        "--base",
        type=Path,
        default=Path.cwd() / ".long-path-matrix",
    )
    return parser.parse_args(argv)


def build_deep_path(base: Path, target_length: int) -> Path:
    path = base.resolve(strict=False)
    if target_length < len(str(path)) + 2:
        raise ValueError("target length must leave room for a child component")
    while len(str(path)) < target_length:
        difference = target_length - len(str(path))
        if difference == 1:
            path = path.parent / f"{path.name}p"
            break
        component_length = min(48, difference - 1)
        path /= "p" * component_length
    return path


def run_case(base: Path, target_length: int) -> dict[str, object]:
    case_root = base.resolve(strict=False) / f"case-{target_length}"
    if path_exists(case_root):
        raise FileExistsError(f"long-path case already exists: {case_root}")
    deep_root = build_deep_path(case_root, target_length)
    text_path = deep_root / "state.json"
    directory_path = deep_root / "published"
    try:
        atomic_write_text(text_path, '{"status": "qualified"}')

        def build(staging: Path) -> None:
            atomic_write_text(staging / "manifest.json", '{"files": 1}')

        atomic_publish_directory(directory_path, build)
        with open(native_path(text_path), encoding="utf-8") as stream:
            text_payload = stream.read()
        with open(
            native_path(directory_path / "manifest.json"),
            encoding="utf-8",
        ) as stream:
            manifest_payload = stream.read()
        if text_payload != '{"status": "qualified"}':
            raise AssertionError("atomic text content mismatch")
        if manifest_payload != '{"files": 1}':
            raise AssertionError("atomic directory content mismatch")
        return {
            "status": "passed",
            "target_length": target_length,
            "deep_root_length": len(str(deep_root)),
            "published_file_length": len(str(directory_path / "manifest.json")),
        }
    finally:
        if path_exists(case_root):
            shutil.rmtree(native_path(case_root))


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    result = run_case(args.base, args.target_length)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
