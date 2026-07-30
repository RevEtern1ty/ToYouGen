from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from core.domain.statuses import ALLOWED_STATUSES
from core.infrastructure.storage.atomic import atomic_publish_file
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR, ensure_within_root
from exceptions.validation import ValidationError


PACKAGE_FORMAT = "toyougen-topic-package"
PACKAGE_VERSION = 1
MANIFEST_NAME = "manifest.json"
REQUIRED_TOPIC_FILES = ("topic.yaml", "context.txt", "config.yaml")
TOPIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def export_topic_package(
    topic: str,
    destination: str,
    *,
    include_output: bool = False,
) -> dict[str, Any]:
    """Write a portable ZIP package for one topic."""

    topic = validate_topic_id(topic)
    destination_path = _resolve_user_output_file(destination)
    data_topic_dir = _topic_dir(DATA_DIR, topic)
    output_topic_dir = _topic_dir(OUTPUT_DIR, topic)
    _validate_exportable_topic_dir(data_topic_dir)

    output_included = include_output and output_topic_dir.exists()
    if include_output and output_topic_dir.exists() and not output_topic_dir.is_dir():
        raise ValidationError(f"Topic output path is not a directory: {output_topic_dir}")

    roots: list[tuple[str, Path]] = [("data", data_topic_dir)]
    if output_included:
        roots.append(("output", output_topic_dir))

    skip_paths = {destination_path.resolve(strict=False)}
    files = _collect_package_files(topic, roots, skip_paths=skip_paths)
    manifest = {
        "format": PACKAGE_FORMAT,
        "version": PACKAGE_VERSION,
        "topic": topic,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "include_output": bool(include_output),
        "output_included": bool(output_included),
        "roots": [root for root, _ in roots],
        "files": len(files),
    }

    def write_zip(temp_path: Path) -> None:
        with zipfile.ZipFile(
            temp_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            archive.writestr(
                MANIFEST_NAME,
                json.dumps(manifest, indent=2, sort_keys=True),
            )
            for archive_name, source in files:
                archive.write(source, archive_name)

    atomic_publish_file(destination_path, write_zip)
    return {
        "topic": topic,
        "path": str(destination_path),
        "data_dir": str(data_topic_dir),
        "output_dir": str(output_topic_dir) if output_included else None,
        "include_output": bool(include_output),
        "output_included": bool(output_included),
        "files": len(files),
        "bytes": destination_path.stat().st_size,
        "manifest": manifest,
    }


def backup_topic_package(
    topic: str,
    directory: str = "backups",
    *,
    include_output: bool = False,
) -> dict[str, Any]:
    topic = validate_topic_id(topic)
    backup_dir = _resolve_user_output_dir(directory)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"{topic}-{timestamp}-{uuid4().hex[:8]}.toyougen-topic.zip"
    report = export_topic_package(
        topic,
        str(Path(directory) / filename),
        include_output=include_output,
    )
    report["backup"] = True
    report["backup_dir"] = str(backup_dir)
    return report


def import_topic_package(
    package: str,
    *,
    topic: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    return _install_topic_package(
        package,
        topic=topic,
        overwrite=overwrite,
        operation="import",
    )


def restore_topic_package(
    package: str,
    *,
    topic: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    return _install_topic_package(
        package,
        topic=topic,
        overwrite=overwrite,
        operation="restore",
    )


def format_topic_package_report(message: str, report: dict[str, Any]) -> list[str]:
    lines = [
        message,
        f"Topic: {report['topic']}",
        f"Package: {report['path']}",
        f"Files: {report['files']}",
    ]
    if report.get("source_topic") and report["source_topic"] != report["topic"]:
        lines.append(f"Source topic: {report['source_topic']}")
    if report.get("output_dir"):
        lines.append(f"Output: {report['output_dir']}")
    if report.get("backup_dir"):
        lines.append(f"Backup dir: {report['backup_dir']}")
    return lines


def validate_topic_id(topic: str) -> str:
    topic_id = str(topic or "").strip()
    if not topic_id:
        raise ValidationError("Topic name is empty")
    if not TOPIC_ID_PATTERN.fullmatch(topic_id):
        raise ValidationError(
            "Invalid topic name. Use only letters, digits, underscore, and hyphen."
        )
    return topic_id


def _install_topic_package(
    package: str,
    *,
    topic: str | None,
    overwrite: bool,
    operation: str,
) -> dict[str, Any]:
    package_path = _resolve_user_input_file(package)
    manifest = _read_package_manifest(package_path)
    source_topic = validate_topic_id(manifest["topic"])
    target_topic = validate_topic_id(topic or source_topic)
    has_output = "output" in manifest["roots"]
    target_data_dir = _topic_dir(DATA_DIR, target_topic)
    target_output_dir = _topic_dir(OUTPUT_DIR, target_topic)

    _validate_install_target(target_data_dir, overwrite=overwrite, label="data")
    if has_output:
        _validate_install_target(target_output_dir, overwrite=overwrite, label="output")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    staging_data = Path(
        tempfile.mkdtemp(prefix=f".{target_topic}.{operation}-data-", dir=DATA_DIR)
    )
    staging_output: Path | None = None
    if has_output:
        staging_output = Path(
            tempfile.mkdtemp(
                prefix=f".{target_topic}.{operation}-output-",
                dir=OUTPUT_DIR,
            )
        )

    backup_data: Path | None = None
    backup_output: Path | None = None
    installed_output = False
    succeeded = False

    try:
        files = _extract_package(
            package_path,
            source_topic=source_topic,
            target_topic=target_topic,
            staging_data=staging_data,
            staging_output=staging_output,
        )
        _rewrite_topic_yaml_id(staging_data, target_topic)
        _validate_exportable_topic_dir(staging_data)
        metadata = _read_topic_metadata(staging_data, target_topic)

        if target_data_dir.exists():
            backup_data = DATA_DIR / f".{target_topic}.backup-data-{uuid4().hex}"
            target_data_dir.replace(backup_data)
        staging_data.replace(target_data_dir)

        if staging_output is not None:
            if target_output_dir.exists():
                backup_output = OUTPUT_DIR / f".{target_topic}.backup-output-{uuid4().hex}"
                target_output_dir.replace(backup_output)
            staging_output.replace(target_output_dir)
            installed_output = True

        _register_imported_topic(
            target_topic,
            metadata,
            overwrite=overwrite,
        )
        succeeded = True
    except Exception:
        _rollback_install(
            target_data_dir,
            target_output_dir,
            backup_data=backup_data,
            backup_output=backup_output,
            installed_output=installed_output,
        )
        raise
    finally:
        if staging_data.exists():
            shutil.rmtree(staging_data)
        if staging_output is not None and staging_output.exists():
            shutil.rmtree(staging_output)
        if succeeded:
            _remove_backup(backup_data)
            _remove_backup(backup_output)

    return {
        "operation": operation,
        "topic": target_topic,
        "source_topic": source_topic,
        "path": str(package_path),
        "data_dir": str(target_data_dir),
        "output_dir": str(target_output_dir) if installed_output else None,
        "output_restored": installed_output,
        "files": files,
        "metadata": metadata,
    }


def _validate_exportable_topic_dir(topic_dir: Path) -> None:
    if not topic_dir.exists():
        raise ValidationError(f"Topic data folder not found: {topic_dir}")
    if not topic_dir.is_dir():
        raise ValidationError(f"Topic data path is not a directory: {topic_dir}")

    for filename in REQUIRED_TOPIC_FILES:
        path = topic_dir / filename
        if not path.exists():
            raise ValidationError(f"Missing required topic file: {path}")
        if not path.is_file():
            raise ValidationError(f"Required topic path is not a file: {path}")
        if path.stat().st_size == 0:
            raise ValidationError(f"Required topic file is empty: {path}")


def _collect_package_files(
    topic: str,
    roots: list[tuple[str, Path]],
    *,
    skip_paths: set[Path],
) -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = []
    for root_name, root_path in roots:
        for source in sorted(path for path in root_path.rglob("*") if path.is_file()):
            if source.is_symlink():
                raise ValidationError(f"Refusing to export symlink: {source}")
            if source.resolve(strict=False) in skip_paths:
                continue
            relative = source.relative_to(root_path).as_posix()
            archive_name = f"{root_name}/{topic}/{relative}"
            files.append((archive_name, source))
    return files


def _read_package_manifest(package_path: Path) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(package_path, "r") as archive:
            _validate_zip_members(archive)
            try:
                raw_manifest = archive.read(MANIFEST_NAME)
            except KeyError as exc:
                raise ValidationError("Topic package is missing manifest.json") from exc
    except zipfile.BadZipFile as exc:
        raise ValidationError(f"Invalid topic package: {exc}") from exc

    try:
        manifest = json.loads(raw_manifest.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid topic package manifest: {exc}") from exc

    if not isinstance(manifest, dict):
        raise ValidationError("Invalid topic package manifest: expected object")
    if manifest.get("format") != PACKAGE_FORMAT:
        raise ValidationError("Invalid topic package format")
    if manifest.get("version") != PACKAGE_VERSION:
        raise ValidationError(
            f"Unsupported topic package version: {manifest.get('version')}"
        )
    topic = validate_topic_id(str(manifest.get("topic") or ""))
    roots = manifest.get("roots")
    if not isinstance(roots, list) or "data" not in roots:
        raise ValidationError("Invalid topic package manifest: data root is required")
    normalized_roots = []
    for root in roots:
        if root not in {"data", "output"}:
            raise ValidationError(f"Invalid topic package root: {root}")
        normalized_roots.append(root)

    return {
        **manifest,
        "topic": topic,
        "roots": normalized_roots,
    }


def _validate_zip_members(archive: zipfile.ZipFile) -> None:
    for info in archive.infolist():
        _safe_zip_path(info.filename)


def _extract_package(
    package_path: Path,
    *,
    source_topic: str,
    target_topic: str,
    staging_data: Path,
    staging_output: Path | None,
) -> int:
    files = 0
    with zipfile.ZipFile(package_path, "r") as archive:
        for info in archive.infolist():
            safe_path = _safe_zip_path(info.filename)
            if info.is_dir() or info.filename == MANIFEST_NAME:
                continue
            parts = safe_path.parts
            if len(parts) < 3:
                raise ValidationError(f"Invalid topic package member: {info.filename}")
            root, archived_topic = parts[0], parts[1]
            if root not in {"data", "output"}:
                raise ValidationError(f"Invalid topic package root: {root}")
            if archived_topic != source_topic:
                raise ValidationError(
                    f"Package member topic '{archived_topic}' does not match "
                    f"manifest topic '{source_topic}'"
                )
            relative = Path(*parts[2:])
            if root == "data":
                target = ensure_within_root(staging_data / relative, staging_data)
            else:
                if staging_output is None:
                    raise ValidationError(
                        "Topic package contains output files but manifest does not "
                        "declare output root"
                    )
                target = ensure_within_root(staging_output / relative, staging_output)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info, "r") as source, target.open("wb") as destination:
                shutil.copyfileobj(source, destination)
            files += 1
    return files


def _safe_zip_path(name: str) -> PurePosixPath:
    if not name or "\\" in name:
        raise ValidationError(f"Unsafe topic package member path: {name}")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ValidationError(f"Unsafe topic package member path: {name}")
    path = PurePosixPath(name)
    if any(part in {"", ".", ".."} for part in path.parts):
        raise ValidationError(f"Unsafe topic package member path: {name}")
    return path


def _validate_install_target(path: Path, *, overwrite: bool, label: str) -> None:
    if not path.exists():
        return
    if not path.is_dir():
        raise ValidationError(f"Target {label} path is not a directory: {path}")
    if not overwrite:
        raise ValidationError(f"Target {label} already exists: {path} (use --yes)")


def _rollback_install(
    target_data_dir: Path,
    target_output_dir: Path,
    *,
    backup_data: Path | None,
    backup_output: Path | None,
    installed_output: bool,
) -> None:
    if target_data_dir.exists():
        shutil.rmtree(target_data_dir)
    if backup_data and backup_data.exists():
        backup_data.replace(target_data_dir)

    if installed_output and target_output_dir.exists():
        shutil.rmtree(target_output_dir)
    if backup_output and backup_output.exists():
        backup_output.replace(target_output_dir)


def _remove_backup(path: Path | None) -> None:
    if path and path.exists():
        shutil.rmtree(path)


def _rewrite_topic_yaml_id(topic_dir: Path, topic: str) -> None:
    path = topic_dir / "topic.yaml"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Could not read topic.yaml: {exc}") from exc

    id_line = f"id: {topic}"
    if re.search(r"(?m)^id\s*:", text):
        text = re.sub(r"(?m)^id\s*:.*$", id_line, text, count=1)
    else:
        text = id_line + "\n" + text
    path.write_text(text, encoding="utf-8")


def _read_topic_metadata(topic_dir: Path, topic: str) -> dict[str, Any]:
    path = topic_dir / "topic.yaml"
    data = _read_yaml_mapping(path)
    title = str(data.get("title") or topic.replace("_", " ").title()).strip()
    status = str(data.get("status") or "draft").strip()
    if status not in ALLOWED_STATUSES:
        raise ValidationError(
            f"topic.yaml status must be one of: {sorted(ALLOWED_STATUSES)}"
        )

    metadata: dict[str, Any] = {
        "title": title,
        "status": status,
    }
    for field in ("niche", "cluster"):
        value = data.get(field)
        if value is not None and str(value).strip():
            metadata[field] = str(value).strip()

    episode = data.get("episode")
    if episode is not None:
        try:
            metadata["episode"] = int(episode)
        except (TypeError, ValueError) as exc:
            raise ValidationError("topic.yaml episode must be an integer") from exc

    return metadata


def _read_yaml_mapping(path: Path) -> dict[str, Any]:
    try:
        import yaml

        raw_data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return raw_data if isinstance(raw_data, dict) else {}
    except ModuleNotFoundError:
        return _read_simple_yaml_mapping(path)
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        raise ValidationError(f"Invalid topic metadata: {exc}") from exc


def _read_simple_yaml_mapping(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValidationError(f"Invalid topic metadata: {exc}") from exc

    data: dict[str, Any] = {}
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*?)\s*$", line)
        if not match:
            continue
        key, value = match.groups()
        data[key] = _coerce_simple_yaml_scalar(value)
    return data


def _coerce_simple_yaml_scalar(value: str) -> Any:
    stripped = value.strip()
    if stripped in {"", "null", "Null", "NULL", "~"}:
        return None
    if stripped.startswith("'") and stripped.endswith("'") and len(stripped) >= 2:
        return stripped[1:-1].replace("''", "'")
    if stripped.startswith('"') and stripped.endswith('"') and len(stripped) >= 2:
        return stripped[1:-1]
    if re.fullmatch(r"-?\d+", stripped):
        return int(stripped)
    return stripped


def _register_imported_topic(
    topic: str,
    metadata: dict[str, Any],
    *,
    overwrite: bool,
) -> None:
    from core.infrastructure.storage.topic_registry import register_topic

    register_topic(
        topic,
        title=metadata["title"],
        status=metadata["status"],
        niche=metadata.get("niche"),
        cluster=metadata.get("cluster"),
        episode=metadata.get("episode"),
        overwrite=overwrite,
    )


def _topic_dir(root: Path, topic: str) -> Path:
    return ensure_within_root(root / validate_topic_id(topic), root)


def _resolve_user_input_file(path: str) -> Path:
    resolved = _resolve_user_path(path)
    if not resolved.exists() or not resolved.is_file():
        raise ValidationError(f"Topic package file does not exist: {resolved}")
    return resolved


def _resolve_user_output_file(path: str) -> Path:
    resolved = _resolve_user_path(path)
    if resolved.exists() and not resolved.is_file():
        raise ValidationError(f"Output path is not a file: {resolved}")
    return resolved


def _resolve_user_output_dir(path: str) -> Path:
    resolved = _resolve_user_path(path)
    if resolved.exists() and not resolved.is_dir():
        raise ValidationError(f"Output path is not a directory: {resolved}")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _resolve_user_path(path: str) -> Path:
    raw = str(path or "").strip()
    if not raw:
        raise ValidationError("File path is required.")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise ValidationError("Use a relative file path inside the project workspace.")
    if any(part == ".." for part in candidate.parts):
        raise ValidationError("File path must not contain '..'.")
    return ensure_within_root(Path.cwd() / candidate, Path.cwd())
