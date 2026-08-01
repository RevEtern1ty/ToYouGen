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
