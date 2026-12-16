"""Guard required compatibility modules and reject obsolete project files."""

import ast
from pathlib import Path

from core.pipeline.registry.step_registry import build_pipeline_steps


def test_confirmed_dead_candidates_are_removed() -> None:
    removed = (
        Path("core/infrastructure/external/openai_client.py"),
        Path("core/application/common/progress.py"),
        Path("core/application/topic/topic_reader.py"),
    )

    assert all(not path.exists() for path in removed)


def test_dynamic_and_compatibility_candidates_are_retained() -> None:
    routes = Path("ui/backend/routes.py").read_text(encoding="utf-8")
    legacy_registry = {step.name for step in build_pipeline_steps("all")}

    assert "from ui.backend.topics_reader import load_topics" in routes
    assert "generate_images" in legacy_registry
    assert Path("ui/core/command_builder.py").is_file()
    assert Path("ui/views/main_window.py").is_file()
    assert Path("ui/widgets/status_bar.py").is_file()


def test_repository_contains_only_deliverable_sources() -> None:
    from scripts.check_repository_language import tracked_paths

    root = Path(__file__).resolve().parents[1]
    forbidden = {"audit_input", "audit_reports", ".codex", "__pycache__", ".venv", "node_modules"}
    for entry in tracked_paths(root):
        path = Path(entry)
        assert not forbidden.intersection(path.parts), entry
        assert path.name not in {"AGENTS.md", "CODEX_TASK.md", ".gitkeep", ".keep", ".DS_Store"}, entry
        assert path.suffix not in {".pyc", ".pyo", ".bak", ".tmp"}, entry


def test_packages_have_content_beyond_empty_initializers() -> None:
    from scripts.check_repository_language import tracked_paths

    root = Path(__file__).resolve().parents[1]
    files = [Path(name) for name in tracked_paths(root)]
    populated = {
        parent
        for path in files if path.name != "__init__.py"
        for parent in path.parents
    }
    empty = [
        str(path.parent) for path in files
        if path.name == "__init__.py" and path.parent not in populated
        and not any(
            not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Constant)
            for node in ast.parse((root / path).read_text(encoding="utf-8")).body
        )
    ]

    assert not empty, f"Empty package directories: {empty}"
