"""Create verified project archives and restore them without overwriting projects."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Iterator

import yaml

from core.application.operator.settings_service import OperatorSettingsService
from core.application.topic.validation import validate_topic_id, validate_topic_input
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.paths import filesystem_path, is_link_like
from core.infrastructure.storage.path_policy import make_parents, replace_path
from core.infrastructure.storage.topic_registry import (
    load_registry,
    save_registry,
)
from exceptions.validation import ValidationError


BACKUP_SUFFIX = ".tygbackup"
BACKUP_SCHEMA_VERSION = 1
BACKUP_IO_CHUNK_BYTES = 1024 * 1024
MAX_BACKUP_FILES = 100_000
MAX_BACKUP_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_BACKUP_MEMBER_BYTES = 16 * 1024 * 1024 * 1024
MAX_BACKUP_UNCOMPRESSED_BYTES = 32 * 1024 * 1024 * 1024
MAX_BACKUP_COMPRESSION_RATIO = 10_000


@contextmanager
def _temporary_extraction_root(
    backup_root: Path,
    *,
    prefix: str,
) -> Iterator[Path]:
    """Create a staging tree whose descendants retain Win32 long-path support."""

    make_parents(backup_root)
    temporary = Path(
        tempfile.mkdtemp(prefix=prefix, dir=filesystem_path(backup_root))
    )
    staging = filesystem_path(temporary)
    try:
        yield staging
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def _copy_new_file(source: Path, target: Path) -> None:
    """Stream into an exclusive file and clean up partial copies after closing it."""
    make_parents(target.parent)
    with filesystem_path(source).open("rb") as reader:
        writer = filesystem_path(target).open("xb")
        try:
            with writer:
                shutil.copyfileobj(reader, writer, length=BACKUP_IO_CHUNK_BYTES)
        except Exception:
            filesystem_path(target).unlink(missing_ok=True)
            raise


class BackupService:
    def __init__(
        self,
        settings: OperatorSettingsService | None = None,
        *,
        topics_file: Path | None = None,
    ) -> None:
        self.settings = settings or OperatorSettingsService()
        self.topics_file = (
            Path(topics_file)
            if topics_file is not None
            else self.settings.topics_file
        )

    def create_project_backup(
        self,
        topic_id: str,
        *,
        include_exports: bool = False,
    ) -> dict[str, Any]:
        return self._create_backup(
            [validate_topic_id(topic_id)],
            include_exports=include_exports,
            backup_type="project",
        )

    def export_package(
        self,
        topic_id: str,
        *,
        include_output: bool,
        file: Path | None = None,
        directory: Path | None = None,
    ) -> dict[str, Any]:
        """Write one verified package and refuse to replace an existing file."""
        if file is not None and directory is not None:
            raise ValidationError("choose a file or a directory")
        result = self._create_backup(
            [validate_topic_id(topic_id)],
            include_exports=False,
            backup_type="project",
            include_output=include_output,
        )
        source = Path(result["path"])
        if file is not None:
            target = file
        elif directory is not None:
            target = directory / source.name
        else:
            return result
        try:
            _copy_new_file(source, target)
        finally:
            filesystem_path(source).unlink(missing_ok=True)
        return {**result, "path": str(target), "backup_id": target.name}

    def restore_package(
        self, file: Path, *, target_topic_id: str | None = None
    ) -> dict[str, Any]:
        """Validate a private snapshot so the input cannot change during restore."""
        staged = self._backup_path(f"restore-{uuid.uuid4().hex}{BACKUP_SUFFIX}")
        _copy_new_file(file, staged)
        try:
            result = self.restore_project(staged.name, target_topic_id=target_topic_id)
        finally:
            filesystem_path(staged).unlink(missing_ok=True)
        return {**result, "backup_id": file.name}

    def create_all_backup(
        self,
        *,
        include_exports: bool = False,
    ) -> dict[str, Any]:
        registry = load_registry(self.topics_file)
        return self._create_backup(
            sorted(registry),
            include_exports=include_exports,
            backup_type="all_projects",
        )

    def list_backups(self) -> list[dict[str, Any]]:
        root = self._backup_root()
        if not root.exists():
            return []
        results: list[dict[str, Any]] = []
        for path in sorted(
            root.glob(f"*{BACKUP_SUFFIX}"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        ):
            try:
                details = self.inspect_backup(path.name)
                details["valid"] = True
            except ValidationError as exc:
                details = {
                    "backup_id": path.name,
                    "path": str(path),
                    "valid": False,
                    "error": str(exc),
                    "size_bytes": path.stat().st_size,
                }
            results.append(details)
        return results

    def inspect_backup(self, backup_id: str) -> dict[str, Any]:
        path = self._backup_path(backup_id)
        if not path.is_file():
            raise ValidationError(f"backup not found: {backup_id}")
        try:
            with zipfile.ZipFile(path, "r") as archive:
                members = archive.infolist()
                if len(members) > MAX_BACKUP_FILES + 1:
                    raise ValidationError("backup contains too many files")
                names = [item.filename for item in members]
                if len(names) != len(set(names)):
                    raise ValidationError("backup contains duplicate file paths")
                for member in members:
                    _validate_member(member)
                try:
                    manifest_member = archive.getinfo("manifest.json")
                    if manifest_member.file_size > MAX_BACKUP_MANIFEST_BYTES:
                        raise ValidationError("backup manifest is too large")
                    manifest = json.loads(
                        archive.read("manifest.json").decode("utf-8")
                    )
                except KeyError as exc:
                    raise ValidationError("backup manifest is missing") from exc
                except (UnicodeError, json.JSONDecodeError) as exc:
                    raise ValidationError(
                        f"backup manifest is invalid: {exc}"
                    ) from exc
                manifest = _validate_manifest(manifest)
                expected_names = {
                    item["path"] for item in manifest["files"]
                } | {"manifest.json"}
                if set(names) != expected_names:
                    raise ValidationError(
                        "backup file list does not match its manifest"
                    )
                members_by_name = {item.filename: item for item in members}
                for record in manifest["files"]:
                    member = members_by_name[record["path"]]
                    if member.file_size != record["size_bytes"]:
                        raise ValidationError(
                            f"backup size mismatch: {record['path']}"
                        )
                    with archive.open(member, "r") as source:
                        size, digest = _stream_metadata(source)
                    if size != record["size_bytes"]:
                        raise ValidationError(
                            f"backup size mismatch: {record['path']}"
                        )
                    if digest != record["sha256"]:
                        raise ValidationError(
                            f"backup checksum mismatch: {record['path']}"
                        )
        except zipfile.BadZipFile as exc:
            raise ValidationError(f"backup archive is corrupt: {exc}") from exc
        return {
            "backup_id": path.name,
            "path": str(path),
            "backup_type": manifest["backup_type"],
            "created_at": manifest["created_at"],
            "include_exports": manifest["include_exports"],
            "projects": manifest["projects"],
            "file_count": len(manifest["files"]),
            "uncompressed_size_bytes": sum(
                item["size_bytes"] for item in manifest["files"]
            ),
            "size_bytes": path.stat().st_size,
            "checksum_verified": True,
        }

    def restore_project(
        self,
        backup_id: str,
        *,
        source_topic_id: str | None = None,
        target_topic_id: str | None = None,
    ) -> dict[str, Any]:
        inspection = self.inspect_backup(backup_id)
        projects = inspection["projects"]
        if source_topic_id is None:
            if len(projects) != 1:
                raise ValidationError(
                    "source_topic_id is required for an all-project backup"
                )
            source_topic_id = projects[0]["topic_id"]
        source_topic_id = validate_topic_id(source_topic_id)
        project = next(
            (
                item
                for item in projects
                if item["topic_id"] == source_topic_id
            ),
            None,
        )
        if project is None:
            raise ValidationError(
                f"project is not present in backup: {source_topic_id}"
            )
        target_topic_id = validate_topic_id(
            target_topic_id or source_topic_id
        )
        registry = load_registry(self.topics_file)
        roots = self._runtime_roots()
        conflicts = [
            name
            for name, root in roots.items()
            if (root / target_topic_id).exists()
        ]
        if target_topic_id in registry:
            conflicts.append("registry")
        if conflicts:
            raise ValidationError(
                "restore target already exists in: "
                + ", ".join(sorted(set(conflicts)))
                + "; choose a new topic ID"
            )

        backup_path = self._backup_path(backup_id)
        created: list[Path] = []
        with _temporary_extraction_root(
            self._backup_root(), prefix="restore-"
        ) as staging:
            with zipfile.ZipFile(backup_path, "r") as archive:
                prefix = f"projects/{source_topic_id}/"
                for member in archive.infolist():
                    if not member.filename.startswith(prefix):
                        continue
                    relative = PurePosixPath(member.filename).relative_to(
                        PurePosixPath(prefix)
                    )
                    destination = staging.joinpath(*relative.parts)
                    make_parents(destination.parent)
                    with (
                        archive.open(member, "r") as source,
                        filesystem_path(destination).open("xb") as target,
                    ):
                        shutil.copyfileobj(
                            source,
                            target,
                            length=BACKUP_IO_CHUNK_BYTES,
                        )

            try:
                for name, root in roots.items():
                    if target_topic_id != source_topic_id and name != "data":
                        continue
                    source_root = staging / name
                    if not source_root.is_dir():
                        continue
                    target_root = root / target_topic_id
                    shutil.copytree(
                        filesystem_path(source_root),
                        filesystem_path(target_root),
                    )
                    created.append(target_root)
                data_root = roots["data"] / target_topic_id
                if not data_root.is_dir():
                    raise ValidationError("backup has no project data directory")
                entry = dict(project["registry_entry"])
                if target_topic_id != source_topic_id:
                    entry.update(
                        {
                            "title": f"{entry['title']} (copy)",
                            "status": "draft",
                            "created_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                self._rewrite_topic_metadata(
                    data_root,
                    target_topic_id,
                    entry["title"],
                    status=str(entry.get("status") or "draft"),
                    created_at=entry.get("created_at"),
                )
                registry[target_topic_id] = entry
                save_registry(registry, self.topics_file)
            except Exception:
                for path in reversed(created):
                    if path.is_dir():
                        shutil.rmtree(filesystem_path(path))
                raise
        return {
            "backup_id": backup_id,
            "source_topic_id": source_topic_id,
            "topic_id": target_topic_id,
            "restored_roots": [path.parent.name for path in created],
            "duplicate": target_topic_id != source_topic_id,
            "generated_state_reset": target_topic_id != source_topic_id,
        }

    def rehearse_restore(self, backup_id: str) -> dict[str, Any]:
        """Verify isolated extraction without changing projects or registry."""
        inspection = self.inspect_backup(backup_id)
        backup_path = self._backup_path(backup_id)
        checked_projects: list[str] = []
        with _temporary_extraction_root(
            self._backup_root(), prefix="rehearse-"
        ) as staging:
            with zipfile.ZipFile(backup_path, "r") as archive:
                for member in archive.infolist():
                    if member.filename == "manifest.json":
                        continue
                    _validate_member(member)
                    destination = staging.joinpath(
                        *PurePosixPath(member.filename).parts
                    )
                    make_parents(destination.parent)
                    with (
                        archive.open(member, "r") as source,
                        filesystem_path(destination).open("xb") as target,
                    ):
                        shutil.copyfileobj(
                            source,
                            target,
                            length=BACKUP_IO_CHUNK_BYTES,
                        )
            for project in inspection["projects"]:
                topic_id = project["topic_id"]
                data_root = staging / "projects" / topic_id / "data"
                validate_topic_input(topic_id, data_root)
                checked_projects.append(topic_id)
        return {
            "backup_id": backup_id,
            "status": "PASSED",
            "checksum_verified": True,
            "projects": checked_projects,
            "file_count": inspection["file_count"],
            "runtime_modified": False,
        }

    def _create_backup(
        self,
        topic_ids: list[str],
        *,
        include_exports: bool,
        backup_type: str,
        include_output: bool = True,
    ) -> dict[str, Any]:
        registry = load_registry(self.topics_file)
        missing = [topic_id for topic_id in topic_ids if topic_id not in registry]
        if missing:
            raise ValidationError(
                "unknown projects: " + ", ".join(sorted(missing))
            )
        roots = self._runtime_roots()
        for topic_id in topic_ids:
            if not (roots["data"] / topic_id).is_dir():
                raise ValidationError(
                    f"project data directory is missing: {topic_id}"
                )

        created_at = datetime.now(timezone.utc)
        stem = (
            topic_ids[0]
            if len(topic_ids) == 1
            else "all-projects"
        )
        backup_id = (
            f"{stem}-{created_at.strftime('%Y%m%dT%H%M%SZ')}-"
            f"{uuid.uuid4().hex[:8]}{BACKUP_SUFFIX}"
        )
        root = self._backup_root()
        make_parents(root)
        final_path = self._backup_path(backup_id)
        temporary_path = final_path.with_suffix(final_path.suffix + ".tmp")
        records: list[dict[str, Any]] = []
        files = list(
            self._project_files(
                topic_ids,
                roots,
                include_exports=include_exports,
                include_output=include_output,
            )
        )
        manifest = {
            "schema_version": BACKUP_SCHEMA_VERSION,
            "backup_type": backup_type,
            "created_at": created_at.isoformat().replace("+00:00", "Z"),
            "include_exports": include_exports,
            "projects": [
                {
                    "topic_id": topic_id,
                    "registry_entry": registry[topic_id],
                }
                for topic_id in topic_ids
            ],
            "files": records,
        }
        try:
            with zipfile.ZipFile(
                temporary_path,
                "w",
                compression=zipfile.ZIP_DEFLATED,
            ) as archive:
                for member_name, source in files:
                    size_bytes, digest = _write_streaming_member(
                        archive,
                        member_name,
                        source,
                    )
                    records.append(
                        {
                            "path": member_name,
                            "size_bytes": size_bytes,
                            "sha256": digest,
                        }
                    )
                archive.writestr(
                    "manifest.json",
                    json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                )
            replace_path(temporary_path, final_path)
        finally:
            if temporary_path.exists():
                temporary_path.unlink()
        try:
            return self.inspect_backup(backup_id)
        except Exception:
            final_path.unlink(missing_ok=True)
            raise

    def _project_files(
        self,
        topic_ids: list[str],
        roots: dict[str, Path],
        *,
        include_exports: bool,
        include_output: bool,
    ) -> Iterable[tuple[str, Path]]:
        included_roots = ["data"]
        if include_output:
            included_roots.append("output")
        if include_exports:
            included_roots.append("exports")
        for topic_id in topic_ids:
            for name in included_roots:
                project_root = roots[name] / topic_id
                if not project_root.exists():
                    continue
                if not project_root.is_dir() or is_link_like(project_root):
                    raise ValidationError(
                        f"unsafe project directory: {project_root}"
                    )
                for source in sorted(project_root.rglob("*")):
                    if is_link_like(source):
                        raise ValidationError(
                            f"backup refuses symbolic links: {source}"
                        )
                    if not source.is_file():
                        continue
                    relative = source.relative_to(project_root).as_posix()
                    yield (
                        f"projects/{topic_id}/{name}/{relative}",
                        source,
                    )

    def _runtime_roots(self) -> dict[str, Path]:
        snapshot = self.settings.get_settings()
        values = snapshot["settings"]
        return {
            "data": self.settings.resolve_runtime_path(
                values["data_dir"], "data_dir"
            ),
            "output": self.settings.resolve_runtime_path(
                values["output_dir"], "output_dir"
            ),
            "exports": self.settings.resolve_runtime_path(
                values["export_dir"], "export_dir"
            ),
        }

    def _backup_root(self) -> Path:
        values = self.settings.get_settings()["settings"]
        return self.settings.resolve_runtime_path(
            values["backup_dir"], "backup_dir"
        )

    def _backup_path(self, backup_id: str) -> Path:
        if not isinstance(backup_id, str) or not backup_id.endswith(BACKUP_SUFFIX):
            raise ValidationError("backup ID must end with .tygbackup")
        if Path(backup_id).name != backup_id or ".." in backup_id:
            raise ValidationError("backup ID must be a file name")
        return self._backup_root() / backup_id

    @staticmethod
    def _rewrite_topic_metadata(
        data_root: Path,
        topic_id: str,
        title: str,
        *,
        status: str,
        created_at: Any,
    ) -> None:
        path = data_root / "topic.yaml"
        try:
            value = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ValidationError(f"restored topic metadata is invalid: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError("restored topic metadata must be an object")
        value["id"] = topic_id
        value["title"] = title
        value["status"] = status
        if created_at:
            value["created_at"] = str(created_at)
        atomic_write_text(
            path,
            yaml.safe_dump(value, sort_keys=False, allow_unicode=True),
        )


def _validate_member(member: zipfile.ZipInfo) -> None:
    name = member.filename
    path = PurePosixPath(name)
    if (
        not name
        or "\\" in name
        or path.is_absolute()
        or ".." in path.parts
        or name.endswith("/")
    ):
        raise ValidationError(f"unsafe backup member: {name}")
    file_type = (member.external_attr >> 16) & 0o170000
    if file_type == 0o120000:
        raise ValidationError(f"backup contains a symbolic link: {name}")
    if member.file_size > MAX_BACKUP_MEMBER_BYTES:
        raise ValidationError(f"backup member is too large: {name}")
    if (
        member.file_size > 0
        and member.file_size / max(1, member.compress_size)
        > MAX_BACKUP_COMPRESSION_RATIO
    ):
        raise ValidationError(f"backup member compression ratio is unsafe: {name}")


def _validate_manifest(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValidationError("backup manifest must be an object")
    if value.get("schema_version") != BACKUP_SCHEMA_VERSION:
        raise ValidationError("unsupported backup schema version")
    if value.get("backup_type") not in {"project", "all_projects"}:
        raise ValidationError("invalid backup type")
    if not isinstance(value.get("include_exports"), bool):
        raise ValidationError("backup include_exports must be boolean")
    projects = value.get("projects")
    files = value.get("files")
    if not isinstance(projects, list) or not projects:
        raise ValidationError("backup has no projects")
    if not isinstance(files, list):
        raise ValidationError("backup files must be a list")
    if len(files) > MAX_BACKUP_FILES:
        raise ValidationError("backup contains too many files")
    for project in projects:
        if not isinstance(project, dict):
            raise ValidationError("backup project entry must be an object")
        validate_topic_id(project.get("topic_id"))
        if not isinstance(project.get("registry_entry"), dict):
            raise ValidationError("backup registry entry must be an object")
    total_size = 0
    for record in files:
        if not isinstance(record, dict):
            raise ValidationError("backup file entry must be an object")
        path = record.get("path")
        if not isinstance(path, str):
            raise ValidationError("backup file path must be a string")
        _validate_member(zipfile.ZipInfo(path))
        size = record.get("size_bytes")
        digest = record.get("sha256")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValidationError("backup file size must be non-negative")
        if size > MAX_BACKUP_MEMBER_BYTES:
            raise ValidationError("backup file size exceeds the member limit")
        total_size += size
        if total_size > MAX_BACKUP_UNCOMPRESSED_BYTES:
            raise ValidationError("backup uncompressed size exceeds the limit")
        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise ValidationError("backup file checksum is invalid")
    return dict(value)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _stream_metadata(source: Any) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    while chunk := source.read(BACKUP_IO_CHUNK_BYTES):
        size += len(chunk)
        digest.update(chunk)
    return size, digest.hexdigest()


def _write_streaming_member(
    archive: zipfile.ZipFile,
    member_name: str,
    source: Path,
) -> tuple[int, str]:
    member = zipfile.ZipInfo.from_file(source, arcname=member_name)
    member.compress_type = zipfile.ZIP_DEFLATED
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as input_stream, archive.open(member, "w") as output:
        while chunk := input_stream.read(BACKUP_IO_CHUNK_BYTES):
            size += len(chunk)
            if size > MAX_BACKUP_MEMBER_BYTES:
                raise ValidationError(f"backup member is too large: {member_name}")
            digest.update(chunk)
            output.write(chunk)
    return size, digest.hexdigest()
