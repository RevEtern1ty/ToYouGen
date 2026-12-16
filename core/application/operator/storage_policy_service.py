"""Apply storage limits and identify data eligible for cleanup."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from core.application.operator.settings_service import OperatorSettingsService
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import ensure_within_root, is_link_like
from exceptions.validation import ValidationError


STORAGE_POLICY_SCHEMA_VERSION = 1
RETENTION_PLAN_TTL_HOURS = 24
DEFAULT_RETENTION_DAYS = {
    "cache": 7,
    "staged_upload": 1,
    "job_log": 30,
    "render_intermediate": 7,
    "failure_diagnostic": 30,
    "application_log": 30,
}
ELIGIBLE_CLASSES = frozenset(DEFAULT_RETENTION_DAYS)


class StoragePolicyService:
    """Inventory storage and execute only previously previewed safe cleanup."""

    def __init__(
        self,
        settings: OperatorSettingsService | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.settings = settings or OperatorSettingsService()
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self.state_root = self.settings.base_dir / "runtime" / "storage"

    def inventory(self) -> dict[str, Any]:
        pins = self._load_pins()
        items: list[dict[str, Any]] = []
        unsafe: list[dict[str, str]] = []
        roots = self._roots()
        active_jobs = self._active_generation_jobs(roots["output"])
        active_renders = self._active_render_jobs(roots["output"])
        for root_name, root in roots.items():
            if not root.exists():
                continue
            if not root.is_dir() or is_link_like(root):
                unsafe.append({"root": root_name, "path": str(root)})
                continue
            for path in sorted(root.rglob("*")):
                if is_link_like(path):
                    unsafe.append({"root": root_name, "path": str(path)})
                    continue
                if not path.is_file():
                    continue
                relative = path.relative_to(root).as_posix()
                category, protected, reason = self._classify(
                    root_name,
                    relative,
                    active_jobs,
                    active_renders,
                )
                item_id = _item_id(root_name, relative)
                if item_id in pins:
                    protected = True
                    reason = "operator_pin"
                stat = path.stat()
                items.append(
                    {
                        "item_id": item_id,
                        "root": root_name,
                        "relative_path": relative,
                        "storage_class": category,
                        "size_bytes": stat.st_size,
                        "modified_at": _timestamp_from_epoch(stat.st_mtime),
                        "protected": protected,
                        "protection_reason": reason,
                        "pinned": item_id in pins,
                        "eligible": category in ELIGIBLE_CLASSES and not protected,
                    }
                )
        totals: dict[str, dict[str, int]] = {}
        for item in items:
            bucket = totals.setdefault(
                item["storage_class"],
                {"files": 0, "bytes": 0},
            )
            bucket["files"] += 1
            bucket["bytes"] += item["size_bytes"]
        return {
            "schema_version": STORAGE_POLICY_SCHEMA_VERSION,
            "generated_at": self._timestamp(),
            "items": items,
            "totals": totals,
            "total_files": len(items),
            "total_bytes": sum(item["size_bytes"] for item in items),
            "unsafe_paths": unsafe,
            "pins": sorted(pins),
        }

    def preview(self, policy: Mapping[str, Any] | None = None) -> dict[str, Any]:
        values = dict(policy or {})
        unknown = sorted(set(values) - {"retention_days", "include_classes"})
        if unknown:
            raise ValidationError(
                "unknown storage policy fields: " + ", ".join(unknown)
            )
        retention = dict(DEFAULT_RETENTION_DAYS)
        overrides = values.get("retention_days", {})
        if not isinstance(overrides, Mapping):
            raise ValidationError("retention_days must be an object")
        for category, days in overrides.items():
            if category not in ELIGIBLE_CLASSES:
                raise ValidationError(f"storage class is not cleanup-eligible: {category}")
            if isinstance(days, bool) or not isinstance(days, int) or days < 0:
                raise ValidationError("retention days must be non-negative integers")
            retention[category] = days
        included = values.get("include_classes", sorted(ELIGIBLE_CLASSES))
        if not isinstance(included, list) or not all(
            isinstance(item, str) and item in ELIGIBLE_CLASSES for item in included
        ):
            raise ValidationError("include_classes contains an invalid storage class")
        now = self._clock().astimezone(timezone.utc)
        inventory = self.inventory()
        candidates = []
        for item in inventory["items"]:
            category = item["storage_class"]
            if not item["eligible"] or category not in included:
                continue
            modified = _parse_timestamp(item["modified_at"])
            if modified > now - timedelta(days=retention[category]):
                continue
            candidates.append(item)
        payload = {
            "schema_version": STORAGE_POLICY_SCHEMA_VERSION,
            "created_at": self._timestamp(),
            "expires_at": (now + timedelta(hours=RETENTION_PLAN_TTL_HOURS))
            .isoformat()
            .replace("+00:00", "Z"),
            "policy": {
                "retention_days": retention,
                "include_classes": sorted(set(included)),
            },
            "items": candidates,
            "file_count": len(candidates),
            "reclaimable_bytes": sum(item["size_bytes"] for item in candidates),
        }
        plan_id = "retention_" + hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:20]
        payload["plan_id"] = plan_id
        atomic_write_json(self._plan_path(plan_id), payload)
        return payload

    def cleanup(self, plan_id: str, *, confirmation: str) -> dict[str, Any]:
        if confirmation != plan_id:
            raise ValidationError("cleanup confirmation must equal the retention plan ID")
        plan = self._load_plan(plan_id)
        if _parse_timestamp(plan["expires_at"]) <= self._clock().astimezone(timezone.utc):
            raise ValidationError("retention plan has expired; create a fresh preview")
        current = {item["item_id"]: item for item in self.inventory()["items"]}
        roots = self._roots()
        removed: list[dict[str, Any]] = []
        skipped: list[dict[str, str]] = []
        for planned in plan["items"]:
            item = current.get(planned["item_id"])
            if item is None:
                skipped.append({"item_id": planned["item_id"], "reason": "missing"})
                continue
            if (
                item["protected"]
                or not item["eligible"]
                or item["size_bytes"] != planned["size_bytes"]
                or item["modified_at"] != planned["modified_at"]
            ):
                skipped.append({"item_id": item["item_id"], "reason": "changed_or_protected"})
                continue
            root = roots[item["root"]]
            path = ensure_within_root(root / item["relative_path"], root)
            if is_link_like(path):
                skipped.append({"item_id": item["item_id"], "reason": "unsafe_link"})
                continue
            path.unlink(missing_ok=True)
            self._remove_empty_parents(path.parent, root)
            removed.append(item)
        result = {
            "schema_version": STORAGE_POLICY_SCHEMA_VERSION,
            "plan_id": plan_id,
            "completed_at": self._timestamp(),
            "removed_files": len(removed),
            "removed_bytes": sum(item["size_bytes"] for item in removed),
            "removed_item_ids": [item["item_id"] for item in removed],
            "skipped": skipped,
            "recoverable": False,
        }
        self._append_audit(result)
        return result

    def set_pin(self, item_id: str, *, pinned: bool) -> dict[str, Any]:
        inventory = {item["item_id"] for item in self.inventory()["items"]}
        if item_id not in inventory:
            raise ValidationError("storage item does not exist")
        pins = self._load_pins()
        if pinned:
            pins.add(item_id)
        else:
            pins.discard(item_id)
        atomic_write_json(self._pins_path(), {"schema_version": 1, "item_ids": sorted(pins)})
        return {"item_id": item_id, "pinned": pinned}

    def preflight(self, required_bytes: int, *, root_name: str = "output") -> dict[str, Any]:
        if isinstance(required_bytes, bool) or not isinstance(required_bytes, int) or required_bytes < 0:
            raise ValidationError("required_bytes must be a non-negative integer")
        roots = self._roots()
        if root_name not in roots:
            raise ValidationError("storage preflight root is invalid")
        root = roots[root_name]
        root.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(root)
        return {
            "root": root_name,
            "path": str(root),
            "required_bytes": required_bytes,
            "free_bytes": usage.free,
            "ready": usage.free >= required_bytes,
        }

    def _roots(self) -> dict[str, Path]:
        values = self.settings.get_settings()["settings"]
        return {
            "data": self.settings.resolve_runtime_path(values["data_dir"], "data_dir"),
            "output": self.settings.resolve_runtime_path(values["output_dir"], "output_dir"),
            "exports": self.settings.resolve_runtime_path(values["export_dir"], "export_dir"),
            "backups": self.settings.resolve_runtime_path(values["backup_dir"], "backup_dir"),
            "cache": self.settings.base_dir / "cache",
            "logs": self.settings.base_dir / "logs",
        }

    @staticmethod
    def _classify(
        root: str,
        relative: str,
        active_jobs: set[str],
        active_renders: set[str],
    ) -> tuple[str, bool, str | None]:
        parts = Path(relative).parts
        lowered = tuple(part.casefold() for part in parts)
        if root == "data":
            return "project_data", True, "user_project_data"
        if root == "exports":
            return "export", True, "immutable_export"
        if root == "backups":
            return "backup", True, "recovery_artifact"
        if root == "cache":
            return "cache", False, None
        if root == "logs":
            return "application_log", False, None
        if ".ingest" in lowered:
            return "staged_upload", False, None
        if ".jobs" in lowered:
            job_id = next(
                (Path(part).stem for part in parts if part.startswith("job_")),
                "",
            )
            if job_id in active_jobs:
                return "job_log", True, "active_job"
            return "job_log", False, None
        if "render" in lowered and "jobs" in lowered and "work" in lowered:
            render_id = next((part for part in parts if part.startswith("render_job_")), "")
            if render_id in active_renders:
                return "render_intermediate", True, "active_render"
            return "render_intermediate", False, None
        if "repurpose" in lowered and "cache" in lowered:
            return "cache", False, None
        if "repurpose" in lowered and "renders" in lowered:
            return "render_intermediate", False, None
        if "failure.json" in lowered or any(part.endswith(".log") for part in lowered):
            return "failure_diagnostic", False, None
        return "project_output", True, "project_history_or_current_output"

    @staticmethod
    def _active_generation_jobs(output_root: Path) -> set[str]:
        result: set[str] = set()
        root = output_root / ".jobs"
        if not root.is_dir():
            return result
        for path in root.glob("job_*.json"):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                continue
            if value.get("status") in {"QUEUED", "RUNNING", "CANCEL_REQUESTED"}:
                result.add(str(value.get("job_id") or path.stem))
        return result

    @staticmethod
    def _active_render_jobs(output_root: Path) -> set[str]:
        result: set[str] = set()
        for path in output_root.glob("*/text_factory/render/index.json"):
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError):
                continue
            active = value.get("active_job_id")
            if isinstance(active, str):
                result.add(active)
        return result

    def _plan_path(self, plan_id: str) -> Path:
        if not plan_id.startswith("retention_") or not plan_id[10:].isalnum():
            raise ValidationError("retention plan ID is invalid")
        return self.state_root / "plans" / f"{plan_id}.json"

    def _load_plan(self, plan_id: str) -> dict[str, Any]:
        path = self._plan_path(plan_id)
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ValidationError("retention plan was not found") from exc
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValidationError(f"retention plan is invalid: {exc}") from exc
        if value.get("schema_version") != STORAGE_POLICY_SCHEMA_VERSION:
            raise ValidationError("retention plan schema is unsupported")
        return value

    def _pins_path(self) -> Path:
        return self.state_root / "pins.json"

    def _load_pins(self) -> set[str]:
        path = self._pins_path()
        if not path.is_file():
            return set()
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValidationError(f"storage pins are invalid: {exc}") from exc
        item_ids = value.get("item_ids", [])
        if not isinstance(item_ids, list) or not all(isinstance(item, str) for item in item_ids):
            raise ValidationError("storage pins must be a list of strings")
        return set(item_ids)

    def _append_audit(self, value: dict[str, Any]) -> None:
        path = self.state_root / "cleanup_audit.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, sort_keys=True) + "\n")

    @staticmethod
    def _remove_empty_parents(path: Path, root: Path) -> None:
        current = path
        root = root.resolve(strict=False)
        while current.resolve(strict=False) != root:
            try:
                current.rmdir()
            except OSError:
                break
            current = current.parent

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _item_id(root: str, relative: str) -> str:
    return "storage_" + hashlib.sha256(f"{root}:{relative}".encode("utf-8")).hexdigest()[:20]


def _timestamp_from_epoch(value: float) -> str:
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_timestamp(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValidationError("storage timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise ValidationError("storage timestamp must include a timezone")
    return parsed.astimezone(timezone.utc)
