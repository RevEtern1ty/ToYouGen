import tomllib
from pathlib import Path


def test_pyproject_declares_cli_ui_entry_points_and_package_data():
    repository_root = Path(__file__).resolve().parents[1]
    pyproject = tomllib.loads(
        (repository_root / "pyproject.toml").read_text(encoding="utf-8")
    )

    project = pyproject["project"]
    assert project["name"] == "toyougen"
    assert project["requires-python"] == ">=3.11"
    assert "PyYAML>=6.0" in project["dependencies"]
    assert "fpdf2>=2.8.6" in project["dependencies"]
    assert "Pillow>=10.0" in project["dependencies"]
    assert project["optional-dependencies"]["dev"] == ["pytest>=8.0"]
    assert project["scripts"]["toyougen"] == "cli.main:main"
    assert project["scripts"]["toyougen-ui"] == "ui.app:main"

    package_data = pyproject["tool"]["setuptools"]["package-data"]
    assert package_data["ui"] == [
        "frontend/*.html",
        "frontend/*.js",
        "frontend/*.css",
    ]
