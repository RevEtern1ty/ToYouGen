"""Recover interrupted project state and manage archived project data."""

from __future__ import annotations

import hashlib
import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from core.application.operator.settings_service import OperatorSettingsService
from core.application.topic.validation import validate_topic_id
from core.domain.generation_job import GenerationJob
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import is_link_like
from core.infrastructure.storage.topic_registry import (
    load_registry,
    remove_topic,
    save_registry,
    update_status,
)
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


STALE_LOCK_AGE_SEC = 24 * 60 * 60


class RecoveryService:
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

    def inspect(self) -> dict[str, Any]:
        issues: list[dict[str, Any]] = []
        registry_error: str | None = None
        try:
            registry = load_registry(self.topics_file)
        except ValidationError as exc:
            registry = {}
            registry_error = str(exc)
            issues.append(
                self._issue(
                    "registry_malformed",
                    None,
                    "BLOCKED",
                    str(exc),
                    ["rebuild_registry"],
                )
            )

        roots = self._runtime_roots()
        data_topics = self._topic_directories(roots["data"])
        output_topics = self._topic_directories(roots["output"])

        if registry_error is None:
            for topic_id in sorted(registry):
                if topic_id not in data_topics:
                    issues.append(
                        self._issue(
                            "registry_missing_data",
                            topic_id,
                            "ERROR",
                            "Registry entry has no data directory.",
                            ["detach", "restore_backup"],
                        )
                    )

        for topic_id, path in sorted(data_topics.items()):
            metadata, error = self._topic_metadata(path)
            if error:
                issues.append(
                    self._issue(
                        "malformed_metadata",
                        topic_id,
                        "ERROR",
                        error,
                        ["archive", "delete_safely", "restore_backup"],
                        path=path,
                    )
                )
                continue
            missing_files = [
                name
                for name in ("topic.yaml", "config.yaml", "context.txt")
                if not (path / name).is_file()
            ]
            if missing_files:
                issues.append(
                    self._issue(
                        "interrupted_initialization",
                        topic_id,
                        "ERROR",
                        "Project initialization is incomplete; missing: "
                        + ", ".join(missing_files),
                        ["archive", "delete_safely", "restore_backup"],
                        path=path,
                    )
                )
            if registry_error is None and topic_id not in registry:
                issues.append(
                    self._issue(
                        "data_unregistered",
                        topic_id,
                        "WARNING",
                        "Data directory is not present in the registry.",
                        ["repair", "archive", "delete_safely"],
                        path=path,
                    )
                )
            if metadata and metadata.get("id") not in {None, topic_id}:
                issues.append(
                    self._issue(
                        "metadata_id_mismatch",
                        topic_id,
                        "ERROR",
                        "topic.yaml ID does not match its directory name.",
                        ["repair", "archive"],
                        path=path / "topic.yaml",
                    )
                )

        for topic_id, path in sorted(output_topics.items()):
            if topic_id not in data_topics:
                issues.append(
                    self._issue(
                        "output_without_data",
                        topic_id,
                        "WARNING",
                        "Output directory has no matching data directory.",
                        ["archive", "delete_safely"],
                        path=path,
                    )
                )
            issues.extend(self._approval_issues(topic_id, path))
            lock_issue = self._lock_issue(topic_id, path / ".locks.json")
            if lock_issue:
                issues.append(lock_issue)

        issues.extend(self._job_issues(roots["output"] / ".jobs"))
        issues.extend(self._export_issues(roots["exports"]))
        return {
            "status": "ATTENTION" if issues else "HEALTHY",
            "issue_count": len(issues),
            "issues": issues,
            "registry_error": registry_error,
            "recovery_moves": self.list_recovery_moves(),
        }

    def rebuild_registry(self) -> dict[str, Any]:
        roots = self._runtime_roots()
        rebuilt: dict[str, dict[str, Any]] = {}
        skipped: list[dict[str, str]] = []
        for topic_id, path in sorted(
            self._topic_directories(roots["data"]).items()
        ):
            metadata, error = self._topic_metadata(path)
            if error or metadata is None:
                skipped.append({"topic_id": topic_id, "reason": error or "invalid"})
                continue
            title = str(metadata.get("title") or "").strip()
            if not title:
                skipped.append(
                    {"topic_id": topic_id, "reason": "metadata title is missing"}
                )
                continue
            status = str(metadata.get("status") or "draft").strip()
            if status not in {
                "draft",
                "suggested",
                "approved",
                "ready",
                "processing",
                "done",
                "error",
                "archived",
            }:
                status = "draft"
            entry: dict[str, Any] = {"title": title, "status": status}
            created_at = metadata.get("created_at")
            if created_at:
                entry["created_at"] = str(created_at)
            rebuilt[topic_id] = entry
        snapshot = self._snapshot_file(self.topics_file, "registry")
        save_registry(rebuilt, self.topics_file)
        return {
            "registered": sorted(rebuilt),
            "skipped": skipped,
            "previous_registry_backup": str(snapshot) if snapshot else None,
        }

    def repair(self, issue_id: str) -> dict[str, Any]:
        issue = self._find_issue(issue_id)
        issue_type = issue["type"]
        topic_id = issue.get("topic_id")
        roots = self._runtime_roots()
        if issue_type == "registry_malformed":
            return self.rebuild_registry()
        if issue_type == "data_unregistered":
            assert topic_id is not None
            metadata, error = self._topic_metadata(roots["data"] / topic_id)
            if error or metadata is None:
                raise ValidationError(error or "project metadata is invalid")
            registry = load_registry(self.topics_file)
            registry[topic_id] = {
                "title": str(metadata.get("title") or topic_id),
                "status": str(metadata.get("status") or "draft"),
                "created_at": str(metadata.get("created_at") or _utc_now()),
            }
            save_registry(registry, self.topics_file)
            return {"issue_id": issue_id, "repaired": True}
        if issue_type == "metadata_id_mismatch":
            assert topic_id is not None
            path = roots["data"] / topic_id / "topic.yaml"
            metadata = yaml.safe_load(path.read_text(encoding="utf-8"))
            backup = self._snapshot_file(path, "metadata")
            metadata["id"] = topic_id
            path.write_text(
                yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
            return {"issue_id": issue_id, "backup": str(backup)}
        if issue_type == "stale_lock":
            assert topic_id is not None
            path = roots["output"] / topic_id / ".locks.json"
            backup = self._snapshot_file(path, "lock")
            atomic_write_json(
                path,
                {"topic": False, "steps": [], "artifacts": []},
            )
            return {"issue_id": issue_id, "backup": str(backup)}
        if issue_type in {
            "corrupt_job",
            "corrupt_approval",
            "missing_approved_revision",
        }:
            path = Path(issue["path"])
            move = self._move_paths(
                [path],
                mode="quarantine",
                topic_id=topic_id or "system",
            )
            return {"issue_id": issue_id, "recovery_move": move}
        raise ValidationError(
            f"issue requires archive, safe delete, or restore: {issue_type}"
        )

    def detach(self, topic_id: str) -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        registry = load_registry(self.topics_file)
        registry_entry = registry.get(topic_id)
        registry_backup = self._snapshot_file(self.topics_file, "registry")
        removed = remove_topic(topic_id, self.topics_file)
        recovery_move = None
        if removed and registry_entry is not None:
            recovery_move = self._write_move_manifest(
                mode="detach",
                topic_id=topic_id,
                paths=[],
                registry_entry=registry_entry,
            )
        return {
            "topic_id": topic_id,
            "detached": removed,
            "registry_backup": str(registry_backup) if registry_backup else None,
            "recovery_move": recovery_move,
        }

    def archive_issue(self, issue_id: str) -> dict[str, Any]:
        issue = self._find_issue(issue_id)
        if issue["type"] not in {
            "incomplete_export",
            "output_without_data",
            "interrupted_initialization",
            "malformed_metadata",
        }:
            raise ValidationError(
                f"issue cannot be archived directly: {issue['type']}"
            )
        path_value = issue.get("path")
        if not path_value:
            raise ValidationError("recovery issue has no path to archive")
        path = Path(path_value)
        move = self._move_paths(
            [path],
            mode="archive",
            topic_id=issue.get("topic_id") or "system",
        )
        return {"issue_id": issue_id, "recovery_move": move}

    def archive(self, topic_id: str) -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        try:
            registry = load_registry(self.topics_file)
        except ValidationError:
            registry = {}
        if topic_id in registry and (
            self._runtime_roots()["data"] / topic_id
        ).is_dir():
            previous = registry[topic_id]["status"]
            update_status(topic_id, "archived", self.topics_file)
            return {
                "topic_id": topic_id,
                "archived": True,
                "previous_status": previous,
                "reversible_action": "unarchive",
            }
        paths = self._project_paths(topic_id)
        return self._move_paths(
            [path for path in paths if path.exists()],
            mode="archive",
            topic_id=topic_id,
        )

    def unarchive(self, topic_id: str, *, status: str = "draft") -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        if status not in {"draft", "approved", "ready", "done", "error"}:
            raise ValidationError("invalid unarchive status")
        update_status(topic_id, status, self.topics_file)
        return {"topic_id": topic_id, "status": status}

    def delete_safely(
        self,
        topic_id: str,
        *,
        confirmation: str,
    ) -> dict[str, Any]:
        topic_id = validate_topic_id(topic_id)
        if confirmation != topic_id:
            raise ValidationError("confirmation must exactly match the topic ID")
        try:
            registry_entry = load_registry(self.topics_file).get(topic_id)
        except ValidationError:
            registry_entry = None
        paths = [path for path in self._project_paths(topic_id) if path.exists()]
        move = self._move_paths(
            paths,
            mode="trash",
            topic_id=topic_id,
            registry_entry=registry_entry,
        )
        try:
            registry_backup = self._snapshot_file(self.topics_file, "registry")
            remove_topic(topic_id, self.topics_file)
        except ValidationError:
            registry_backup = None
        move["registry_backup"] = (
            str(registry_backup) if registry_backup else None
        )
        return move

    def restore_recovery_move(self, move_id: str) -> dict[str, Any]:
        manifest_path = self._move_manifest_path(move_id)
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid recovery move: {exc}") from exc
        if manifest.get("restored_at"):
            raise ValidationError("recovery move has already been restored")
        records = manifest.get("paths", [])
        if not isinstance(records, list):
            raise ValidationError("invalid recovery move paths")
        recovery_root = self._recovery_root().resolve()
        runtime_roots = [path.resolve() for path in self._runtime_roots().values()]
        for record in records:
            if not isinstance(record, dict):
                raise ValidationError("invalid recovery move path record")
            source_value = record.get("stored_path")
            destination_value = record.get("original_path")
            if not isinstance(source_value, str) or not isinstance(
                destination_value,
                str,
            ):
                raise ValidationError("invalid recovery move path record")
            source = Path(source_value).resolve()
            destination = Path(destination_value).resolve()
            if not source.is_relative_to(recovery_root):
                raise ValidationError("recovery source escapes the recovery root")
            if not any(destination.is_relative_to(root) for root in runtime_roots):
                raise ValidationError("recovery target escapes runtime roots")
            if not source.exists():
                raise ValidationError(f"recovery source is missing: {source}")
            if destination.exists():
                raise ValidationError(
                    f"cannot restore over existing path: {destination}"
                )
        registry_entry = manifest.get("registry_entry")
        registry = None
        if registry_entry is not None:
            registry = load_registry(self.topics_file)
            topic_id = validate_topic_id(str(manifest.get("topic_id") or ""))
            if topic_id in registry:
                raise ValidationError(
                    f"cannot restore over existing registry entry: {topic_id}"
                )
        restored: list[str] = []
        for record in records:
            source = Path(record["stored_path"]).resolve()
            destination = Path(record["original_path"]).resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(destination))
            restored.append(str(destination))
        restored_registry_entry = False
        if registry is not None:
            topic_id = str(manifest["topic_id"])
            registry[topic_id] = registry_entry
            save_registry(registry, self.topics_file)
            restored_registry_entry = True
        manifest["restored_at"] = _utc_now()
        atomic_write_json(manifest_path, manifest)
        return {
            "move_id": move_id,
            "restored_paths": restored,
            "restored_registry_entry": restored_registry_entry,
        }

    def list_recovery_moves(self) -> list[dict[str, Any]]:
        root = self._recovery_root() / "moves"
        if not root.exists():
            return []
        results: list[dict[str, Any]] = []
        for path in sorted(root.glob("*.json"), reverse=True):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                continue
            if isinstance(value, dict):
                results.append(value)
        return results

    def _approval_issues(
        self,
        topic_id: str,
        output_root: Path,
    ) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        artifacts = output_root / "text_factory" / "artifacts"
        if not artifacts.is_dir():
            return issues
        for path in artifacts.rglob("approved.json"):
            try:
                value = read_json(path)
                revision_id = value.get("approved_revision_id")
                if not isinstance(revision_id, str) or not revision_id:
                    raise ValueError("approved_revision_id is missing")
            except (
                OSError,
                UnicodeError,
                ValueError,
                TypeError,
                ValidationError,
            ) as exc:
                issues.append(
                    self._issue(
                        "corrupt_approval",
                        topic_id,
                        "ERROR",
                        f"Approval record is corrupt: {exc}",
                        ["repair", "restore_backup"],
                        path=path,
                    )
                )
                continue
            revision = path.parent / "revisions" / revision_id / "revision.json"
            if not revision.is_file():
                issues.append(
                    self._issue(
                        "missing_approved_revision",
                        topic_id,
                        "ERROR",
                        f"Approved revision is missing: {revision_id}",
                        ["repair", "restore_backup"],
                        path=path,
                    )
                )
        return issues

    def _job_issues(self, jobs_root: Path) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        if not jobs_root.is_dir():
            return issues
        for path in jobs_root.glob("*.json"):
            try:
                GenerationJob.from_dict(read_json(path))
            except (
                OSError,
                UnicodeError,
                ValueError,
                TypeError,
                ValidationError,
            ) as exc:
                issues.append(
                    self._issue(
                        "corrupt_job",
                        None,
                        "WARNING",
                        f"Job state is corrupt: {path.name}: {exc}",
                        ["repair"],
                        path=path,
                    )
                )
        return issues

    def _lock_issue(
        self,
        topic_id: str,
        path: Path,
    ) -> dict[str, Any] | None:
        if not path.is_file() or time.time() - path.stat().st_mtime < STALE_LOCK_AGE_SEC:
            return None
        try:
            value = read_json(path)
        except (
            OSError,
            UnicodeError,
            ValueError,
            TypeError,
            ValidationError,
        ):
            return self._issue(
                "stale_lock",
                topic_id,
                "WARNING",
                "Lock file is old and unreadable.",
                ["repair"],
                path=path,
            )
        active = bool(value.get("topic") or value.get("steps") or value.get("artifacts"))
        if not active:
            return None
        return self._issue(
            "stale_lock",
            topic_id,
            "WARNING",
            "Lock file is older than 24 hours and still contains active locks.",
            ["repair"],
            path=path,
        )

    def _export_issues(self, exports_root: Path) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        if not exports_root.is_dir():
            return issues
        for topic_root in self._topic_directories(exports_root).values():
            for export_root in topic_root.iterdir():
                if export_root.name == "repurpose" and export_root.is_dir():
                    issues.extend(
                        self._repurpose_export_issues(topic_root.name, export_root)
                    )
                    continue
                if (
                    export_root.is_dir()
                    and not (export_root / "manifest.json").is_file()
                ):
                    issues.append(
                        self._issue(
                            "incomplete_export",
                            topic_root.name,
                            "WARNING",
                            f"Export is incomplete: {export_root.name}",
                            ["archive"],
                            path=export_root,
                        )
                    )
        return issues

    def _repurpose_export_issues(
        self,
        topic_id: str,
        repurpose_root: Path,
    ) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        for product_root in repurpose_root.iterdir():
            if not product_root.is_dir() or product_root.name.startswith("."):
                continue
            for export_root in product_root.iterdir():
                if (
                    not export_root.is_dir()
                    or export_root.name.startswith(".")
                    or (export_root / "internal" / "export_manifest.json").is_file()
                ):
                    continue
                issues.append(
                    self._issue(
                        "incomplete_export",
                        topic_id,
                        "WARNING",
                        "Repurpose export is incomplete: "
                        f"{product_root.name}/{export_root.name}",
                        ["archive"],
                        path=export_root,
                    )
                )
        return issues

    def _find_issue(self, issue_id: str) -> dict[str, Any]:
        issue = next(
            (
                item
                for item in self.inspect()["issues"]
                if item["issue_id"] == issue_id
            ),
            None,
        )
        if issue is None:
            raise ValidationError("recovery issue no longer exists")
        return issue

    def _issue(
        self,
        issue_type: str,
        topic_id: str | None,
        severity: str,
        message: str,
        actions: list[str],
        *,
        path: Path | None = None,
    ) -> dict[str, Any]:
        raw = "|".join(
            (issue_type, topic_id or "", str(path or ""), message)
        )
        return {
            "issue_id": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
            "type": issue_type,
            "topic_id": topic_id,
            "severity": severity,
            "message": message,
            "actions": actions,
            "reversible": True,
            "path": str(path) if path else None,
        }

    def _move_paths(
        self,
        paths: list[Path],
        *,
        mode: str,
        topic_id: str,
        registry_entry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not paths:
            raise ValidationError("there is no matching state to move")
        move_id = f"{mode}-{topic_id}-{uuid.uuid4().hex[:10]}"
        root = self._recovery_root() / mode / move_id
        records: list[dict[str, str]] = []
        try:
            for index, path in enumerate(paths):
                destination = root / f"{index:02d}-{path.parent.name}" / path.name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(destination))
                records.append(
                    {
                        "original_path": str(path),
                        "stored_path": str(destination),
                    }
                )
        except Exception:
            for record in reversed(records):
                original = Path(record["original_path"])
                stored = Path(record["stored_path"])
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(stored), str(original))
            if root.exists():
                shutil.rmtree(root)
            raise
        return self._write_move_manifest(
            mode=mode,
            topic_id=topic_id,
            paths=records,
            registry_entry=registry_entry,
            move_id=move_id,
        )

    def _write_move_manifest(
        self,
        *,
        mode: str,
        topic_id: str,
        paths: list[dict[str, str]],
        registry_entry: dict[str, Any] | None = None,
        move_id: str | None = None,
    ) -> dict[str, Any]:
        move_id = move_id or f"{mode}-{topic_id}-{uuid.uuid4().hex[:10]}"
        manifest = {
            "move_id": move_id,
            "mode": mode,
            "topic_id": topic_id,
            "created_at": _utc_now(),
            "restored_at": None,
            "paths": paths,
        }
        if registry_entry is not None:
            manifest["registry_entry"] = registry_entry
        manifest_path = self._move_manifest_path(move_id)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(manifest_path, manifest)
        return manifest

    def _snapshot_file(self, path: Path, label: str) -> Path | None:
        if not path.is_file():
            return None
        root = self._recovery_root() / "snapshots"
        root.mkdir(parents=True, exist_ok=True)
        destination = root / (
            f"{label}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-"
            f"{uuid.uuid4().hex[:8]}{path.suffix or '.bak'}"
        )
        shutil.copy2(path, destination)
        return destination

    def _runtime_roots(self) -> dict[str, Path]:
        values = self.settings.get_settings()["settings"]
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

    def _project_paths(self, topic_id: str) -> list[Path]:
        return [root / topic_id for root in self._runtime_roots().values()]

    def _recovery_root(self) -> Path:
        values = self.settings.get_settings()["settings"]
        backup_root = self.settings.resolve_runtime_path(
            values["backup_dir"], "backup_dir"
        )
        return backup_root / "recovery"

    def _move_manifest_path(self, move_id: str) -> Path:
        if (
            not isinstance(move_id, str)
            or not move_id
            or Path(move_id).name != move_id
            or ".." in move_id
        ):
            raise ValidationError("invalid recovery move ID")
        return self._recovery_root() / "moves" / f"{move_id}.json"

    @staticmethod
    def _topic_directories(root: Path) -> dict[str, Path]:
        if not root.is_dir():
            return {}
        result: dict[str, Path] = {}
        for path in root.iterdir():
            if (
                not path.is_dir()
                or is_link_like(path)
                or path.name.startswith(".")
            ):
                continue
            try:
                topic_id = validate_topic_id(path.name)
            except ValidationError:
                continue
            result[topic_id] = path
        return result

    @staticmethod
    def _topic_metadata(path: Path) -> tuple[dict[str, Any] | None, str | None]:
        metadata_path = path / "topic.yaml"
        if not metadata_path.is_file():
            return None, "Project metadata file is missing."
        try:
            value = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            return None, f"Project metadata is malformed: {exc}"
        if not isinstance(value, dict):
            return None, "Project metadata root must be an object."
        return dict(value), None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
