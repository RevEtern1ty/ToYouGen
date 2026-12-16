"""Fingerprint inputs and settings to detect incompatible cached results."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any


PROVENANCE_SCHEMA_VERSION = 1
TOPIC_INPUT_FILES = ("topic.yaml", "context.txt", "config.yaml")


def build_execution_provenance(
    topic_dir: Path,
    config: object,
    *,
    mode: str,
    product: str,
    text_provider: str,
) -> dict[str, Any]:
    """Build a stable, secret-free identity for reusable pipeline artifacts."""
    inputs = {
        filename: _file_digest(topic_dir / filename)
        for filename in TOPIC_INPUT_FILES
    }
    config_digest = _digest_json(_config_payload(config))
    identity = {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "inputs": inputs,
        "config_sha256": config_digest,
        "execution": {
            "mode": mode,
            "product": product,
            "text_provider": text_provider,
        },
    }
    return {
        **identity,
        "fingerprint": _digest_json(identity),
    }


def read_execution_fingerprint(output_dir: Path) -> str | None:
    path = output_dir / "pipeline_result.json"
    if not path.exists() or not path.is_file():
        return None

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict):
        return None
    provenance = data.get("provenance")
    if not isinstance(provenance, dict):
        return None
    fingerprint = provenance.get("fingerprint")
    if not isinstance(fingerprint, str) or not fingerprint.strip():
        return None
    return fingerprint.strip()


def _file_digest(path: Path) -> str:
    if not path.exists():
        return "missing"
    if not path.is_file():
        return "not-a-file"

    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(64 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return "unreadable"
    return digest.hexdigest()


def _config_payload(config: object) -> Any:
    if is_dataclass(config) and not isinstance(config, type):
        return asdict(config)
    if isinstance(config, dict):
        return config
    return str(config)


def _digest_json(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
