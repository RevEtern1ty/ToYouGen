"""Check path length budgets and normalize paths for native file operations."""

from __future__ import annotations

import hashlib
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from exceptions.validation import ValidationError


DEFAULT_PATH_BUDGET = 240
DEFAULT_COMPONENT_BUDGET = 96


@dataclass(frozen=True)
class PathDiagnostics:
    path: str
    absolute_length: int
    longest_component: int
    path_budget: int
    component_budget: int
    within_budget: bool
    long_path_capable: bool

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class PathBudget:
    max_path: int = DEFAULT_PATH_BUDGET
    max_component: int = DEFAULT_COMPONENT_BUDGET

    def __post_init__(self) -> None:
        if self.max_path < 64:
            raise ValidationError("path budget must be at least 64 characters")
        if self.max_component < 16:
            raise ValidationError("component budget must be at least 16 characters")

    def diagnose(self, path: Path) -> PathDiagnostics:
        absolute = Path(path).resolve(strict=False)
        components = [len(part) for part in absolute.parts]
        path_length = len(str(absolute))
        component_length = max(components, default=0)
        return PathDiagnostics(
            path=str(absolute),
            absolute_length=path_length,
            longest_component=component_length,
            path_budget=self.max_path,
            component_budget=self.max_component,
            within_budget=(
                path_length <= self.max_path
                and component_length <= self.max_component
            ),
            long_path_capable=(os.name != "nt" or absolute.is_absolute()),
        )

    def require_external_tool_safe(self, path: Path, label: str) -> Path:
        diagnostics = self.diagnose(path)
        if not diagnostics.within_budget:
            raise ValidationError(
                f"{label} path exceeds the conservative external-tool budget: "
                f"{diagnostics.absolute_length}/{diagnostics.path_budget} characters; "
                "choose a shorter runtime root"
            )
        return Path(path)


class ShortIdAllocator:
    def __init__(self, *, digest_length: int = 12) -> None:
        if digest_length < 8 or digest_length > 40:
            raise ValidationError("short ID digest length must be between 8 and 40")
        self.digest_length = digest_length

    def allocate(self, value: str, *, prefix: str) -> str:
        if not isinstance(value, str) or not value:
            raise ValidationError("short ID source must be a non-empty string")
        if not prefix.isascii() or not prefix.isalnum():
            raise ValidationError("short ID prefix must be ASCII alphanumeric")
        digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
        return f"{prefix}_{digest[:self.digest_length]}"


def native_path(path: Path) -> str:
    """Return an OS path that preserves long absolute paths on Windows."""
    value = str(Path(path).resolve(strict=False))
    if os.name != "nt" or value.startswith("\\\\?\\"):
        return value
    if value.startswith("\\\\"):
        return "\\\\?\\UNC\\" + value.lstrip("\\")
    return "\\\\?\\" + value


def make_parents(path: Path) -> None:
    os.makedirs(native_path(path), exist_ok=True)


def replace_path(source: Path, target: Path) -> None:
    source = Path(source)
    target = Path(target)
    if os.name == "nt" and max(len(str(source)), len(str(target))) > 240:
        os.replace(native_path(source), native_path(target))
        return
    source.replace(target)


def unlink_path(path: Path, *, missing_ok: bool = False) -> None:
    try:
        os.unlink(native_path(path))
    except FileNotFoundError:
        if not missing_ok:
            raise


def path_exists(path: Path) -> bool:
    return os.path.exists(native_path(path))


def path_is_file(path: Path) -> bool:
    return os.path.isfile(native_path(path))
