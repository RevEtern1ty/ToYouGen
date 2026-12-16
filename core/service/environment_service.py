"""Check Python and installed packages against the release requirements."""

from __future__ import annotations

import hashlib
import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Mapping

from core.version import MINIMUM_PYTHON


REQUIRED_DISTRIBUTIONS = {
    "PyYAML": "6.0",
    "pytest": "8.0",
    "fpdf2": "2.8.8",
    "Pillow": "13.0.0",
}
LEGACY_PDF_DISTRIBUTION = "fpdf"
INSTALL_REQUIREMENTS_REMEDIATION = (
    "Install release dependencies with: python -m pip install -r requirements-lock.txt"
)


def matches_release_lock(root: Path = Path(__file__).resolve().parents[2]) -> bool:
    """Check a previous installation locally before starting the demo."""
    try:
        lock = (root / "requirements-lock.txt").read_bytes()
        checksum = (root / "requirements-lock.sha256").read_text(encoding="ascii").split()
        if not checksum or hashlib.sha256(lock).hexdigest() != checksum[0].lower():
            return False

        # Only exact pins can be compared without running a package resolver.
        pins = lock.decode("ascii").splitlines()
        for line in pins:
            pin = re.fullmatch(r"([\w.-]+)==([\w.+-]+)", line)
            if not pin or version(pin[1]) != pin[2]:
                return False
        return bool(pins) and sys.version_info[:2] >= MINIMUM_PYTHON
    except (OSError, UnicodeError, PackageNotFoundError):
        return False


def build_environment_report(
    *,
    python_version: tuple[int, int, int] | None = None,
    installed_versions: Mapping[str, str | None] | None = None,
    in_virtualenv: bool | None = None,
    executable: str | None = None,
) -> dict:
    resolved_python = python_version or (
        sys.version_info.major,
        sys.version_info.minor,
        sys.version_info.micro,
    )
    resolved_versions = (
        dict(installed_versions)
        if installed_versions is not None
        else collect_distribution_versions(
            [*REQUIRED_DISTRIBUTIONS, LEGACY_PDF_DISTRIBUTION]
        )
    )
    resolved_virtualenv = (
        in_virtualenv
        if in_virtualenv is not None
        else sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    )

    checks = []
    python_label = ".".join(str(part) for part in resolved_python)
    if resolved_python[:2] >= MINIMUM_PYTHON:
        checks.append(_check("python", "ok", f"Python {python_label}"))
    else:
        checks.append(
            _check(
                "python",
                "error",
                f"Python {python_label}; requires >= {MINIMUM_PYTHON[0]}.{MINIMUM_PYTHON[1]}",
                "Use a Python interpreter supported by this project.",
            )
        )

    for name, minimum in REQUIRED_DISTRIBUTIONS.items():
        installed = resolved_versions.get(name)
        if installed is None:
            checks.append(
                _check(
                    name,
                    "error",
                    f"{name} is not installed",
                    INSTALL_REQUIREMENTS_REMEDIATION,
                )
            )
        elif version_at_least(installed, minimum):
            checks.append(_check(name, "ok", f"{name} {installed}"))
        else:
            checks.append(
                _check(
                    name,
                    "error",
                    f"{name} {installed}; requires >= {minimum}",
                    INSTALL_REQUIREMENTS_REMEDIATION,
                )
            )

    legacy_version = resolved_versions.get(LEGACY_PDF_DISTRIBUTION)
    if legacy_version is None:
        checks.append(
            _check("pdf_namespace", "ok", "legacy PyFPDF distribution is absent")
        )
    else:
        checks.append(
            _check(
                "pdf_namespace",
                "error",
                f"legacy fpdf {legacy_version} conflicts with fpdf2",
                "Remove the legacy package with: python -m pip uninstall fpdf",
            )
        )

    if resolved_virtualenv:
        checks.append(_check("virtualenv", "ok", "virtual environment is active"))
    else:
        checks.append(
            _check(
                "virtualenv",
                "warning",
                "virtual environment is not active",
                "Activate the project virtual environment before real provider runs.",
            )
        )

    return {
        "ok": not any(check["status"] == "error" for check in checks),
        "python_executable": executable or sys.executable,
        "checks": checks,
    }


def collect_distribution_versions(names: list[str]) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for name in names:
        try:
            result[name] = version(name)
        except PackageNotFoundError:
            result[name] = None
    return result


def version_at_least(installed: str, minimum: str) -> bool:
    return _numeric_version(installed) >= _numeric_version(minimum)


def _numeric_version(value: str) -> tuple[int, ...]:
    parts = tuple(int(part) for part in re.findall(r"\d+", value))
    return parts or (0,)


def _check(
    name: str,
    status: str,
    message: str,
    remediation: str | None = None,
) -> dict[str, str]:
    check = {"name": name, "status": status, "message": message}
    if remediation:
        check["remediation"] = remediation
    return check
