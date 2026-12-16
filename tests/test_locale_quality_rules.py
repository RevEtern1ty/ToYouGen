"""Test language selection and localized content rules."""

from core.domain.config.generation_config import ContentQualityConfig
from core.production.content.content_quality_analyzer import analyze_content_quality


def _analyze(content: str, *, locale: str, require_cta: bool = False):
    return analyze_content_quality(
        content,
        config=ContentQualityConfig(
            require_hook=True,
            require_transitions=True,
            require_conclusion=True,
            require_cta=require_cta,
            min_factual_claims_per_100_words=0,
        ),
        target_duration_sec=60,
        scene_mode="auto",
        fixed_scene_count=None,
        max_scenes=10,
        evidence_items=[],
        valid_source_ids=set(),
        locale=locale,
    )


def test_russian_question_is_not_automatically_a_meaningful_hook():
    analysis = _analyze(
        "\u0421\u0446\u0435\u043d\u0430 1: \u041d\u0430\u0447\u0430\u043b\u043e\n\u042d\u0442\u043e \u043f\u0440\u0430\u0432\u0434\u0430? \u0421\u043f\u043e\u043a\u043e\u0439\u043d\u044b\u0439 \u0440\u0430\u0441\u0441\u043a\u0430\u0437 \u043f\u0440\u043e\u0434\u043e\u043b\u0436\u0430\u0435\u0442\u0441\u044f \u0431\u0435\u0437 \u043a\u043e\u043d\u043a\u0440\u0435\u0442\u043d\u043e\u0433\u043e \u043e\u0431\u0435\u0449\u0430\u043d\u0438\u044f \u0437\u0440\u0438\u0442\u0435\u043b\u044e.",
        locale="ru",
    )

    assert analysis.metrics["hook_present"] is False


def test_russian_hook_does_not_require_a_question_mark():
    analysis = _analyze(
        "\u0421\u0446\u0435\u043d\u0430 1: \u041d\u0430\u0447\u0430\u043b\u043e\n\u041f\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u044c\u0442\u0435 \u0433\u043e\u0440\u043e\u0434, \u043a\u043e\u0442\u043e\u0440\u044b\u0439 \u043a\u0430\u0436\u0434\u0443\u044e \u043d\u043e\u0447\u044c \u043f\u043e\u043b\u043d\u043e\u0441\u0442\u044c\u044e \u043c\u0435\u043d\u044f\u0435\u0442 \u0441\u0432\u043e\u0438 \u0443\u043b\u0438\u0446\u044b \u0438 \u043f\u0440\u0430\u0432\u0438\u043b\u0430.",
        locale="ru",
    )

    assert analysis.metrics["hook_present"] is True


def test_russian_conclusion_rule_is_locale_aware():
    analysis = _analyze(
        "\u0421\u0446\u0435\u043d\u0430 1: \u041d\u0430\u0447\u0430\u043b\u043e\n\u041f\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u044c\u0442\u0435 \u0438\u0441\u0442\u043e\u0440\u0438\u044e, \u0433\u0434\u0435 \u043a\u0430\u0436\u0434\u0430\u044f \u0443\u043b\u0438\u0446\u0430 \u0445\u0440\u0430\u043d\u0438\u0442 \u0432\u0430\u0436\u043d\u044b\u0439 \u043e\u0442\u0432\u0435\u0442. "
        "\u0422\u0430\u043a\u0438\u043c \u043e\u0431\u0440\u0430\u0437\u043e\u043c, \u043e\u0442\u0432\u0435\u0442 \u0440\u0430\u0441\u043a\u0440\u044b\u0432\u0430\u0435\u0442 \u0441\u043c\u044b\u0441\u043b \u0432\u0441\u0435\u0439 \u044d\u0442\u043e\u0439 \u0438\u0441\u0442\u043e\u0440\u0438\u0438.",
        locale="Russian",
    )

    assert analysis.metrics["locale_resolved"] == "ru"
    assert analysis.metrics["conclusion_present"] is True


def test_russian_call_to_action_rule_is_locale_aware():
    analysis = _analyze(
        "\u0421\u0446\u0435\u043d\u0430 1: \u041d\u0430\u0447\u0430\u043b\u043e\n\u041f\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u044c\u0442\u0435 \u043f\u043e\u0434\u0440\u043e\u0431\u043d\u0443\u044e \u0438\u0441\u0442\u043e\u0440\u0438\u044e \u0433\u043e\u0440\u043e\u0434\u0430 \u0438 \u0435\u0433\u043e \u0436\u0438\u0442\u0435\u043b\u0435\u0439. "
        "\u0412 \u0438\u0442\u043e\u0433\u0435 \u043c\u044b \u043d\u0430\u0448\u043b\u0438 \u043e\u0442\u0432\u0435\u0442. \u041f\u043e\u0434\u043f\u0438\u0448\u0438\u0442\u0435\u0441\u044c \u0438 \u043d\u0430\u043f\u0438\u0448\u0438\u0442\u0435 \u0432 \u043a\u043e\u043c\u043c\u0435\u043d\u0442\u0430\u0440\u0438\u044f\u0445.",
        locale="ru",
        require_cta=True,
    )

    assert analysis.metrics["cta_present"] is True
    assert not any("call to action" in warning for warning in analysis.warnings)


def test_ukrainian_transition_rule_is_locale_aware():
    analysis = _analyze(
        "\u0421\u0446\u0435\u043d\u0430 1: \u041f\u043e\u0447\u0430\u0442\u043e\u043a\n\u0423\u044f\u0432\u0456\u0442\u044c \u043c\u0456\u0441\u0442\u043e, \u0434\u0435 \u043a\u043e\u0436\u0435\u043d \u0431\u0443\u0434\u0438\u043d\u043e\u043a \u0437\u0431\u0435\u0440\u0456\u0433\u0430\u0454 \u043e\u043a\u0440\u0435\u043c\u0443 \u0456\u0441\u0442\u043e\u0440\u0456\u044e.\n\n"
        "\u0421\u0446\u0435\u043d\u0430 2: \u041f\u043e\u0432\u043e\u0440\u043e\u0442\n\u041e\u0434\u043d\u0430\u043a \u0430\u0440\u0445\u0456\u0432 \u0432\u0456\u0434\u043a\u0440\u0438\u0432\u0430\u0454 \u0437\u043e\u0432\u0441\u0456\u043c \u0456\u043d\u0448\u0443 \u0432\u0435\u0440\u0441\u0456\u044e \u043f\u043e\u0434\u0456\u0439. "
        "\u0423 \u043f\u0456\u0434\u0441\u0443\u043c\u043a\u0443 \u0432\u0456\u0434\u043f\u043e\u0432\u0456\u0434\u044c \u043f\u043e\u044f\u0441\u043d\u044e\u0454 \u0433\u043e\u043b\u043e\u0432\u043d\u0443 \u0437\u0430\u0433\u0430\u0434\u043a\u0443.",
        locale="uk",
    )

    assert analysis.metrics["transition_ratio"] == 1.0
    assert analysis.metrics["locale_resolved"] == "uk"


def test_english_hook_regression_uses_rule_pack():
    analysis = _analyze(
        "Scene 1: Opening\nImagine a library where every book changes its ending overnight. "
        "In the end, the answer explains why the archive matters.",
        locale="en",
    )

    assert analysis.metrics["hook_present"] is True
    assert analysis.metrics["conclusion_present"] is True


def test_mixed_language_script_is_explicit_in_metrics():
    analysis = _analyze(
        "\u0421\u0446\u0435\u043d\u0430 1: Start\n\u041f\u0440\u0435\u0434\u0441\u0442\u0430\u0432\u044c\u0442\u0435 a city where \u043a\u0430\u0436\u0434\u044b\u0439 \u0430\u0440\u0445\u0438\u0432 keeps a different memory for visitors.",
        locale="ru",
    )

    assert analysis.metrics["locale_detected"] == "mixed"
    assert analysis.metrics["locale_resolved"] == "ru"
    assert any("Mixed-language" in warning for warning in analysis.warnings)


def test_opening_curiosity_gap_requires_a_payoff():
    analysis = _analyze(
        "Scene 1: Opening\nWhat if every map in the archive pointed to a different coast? "
        "Finally, the narrator closes with a generic farewell about tomorrow.",
        locale="en",
    )

    assert analysis.metrics["curiosity_gap_opened"] is True
    assert analysis.metrics["payoff_present"] is False
    assert any("no detectable payoff" in warning for warning in analysis.warnings)


def test_number_alone_is_not_a_hook_signal():
    analysis = _analyze(
        "Scene 1: Opening\nIn 1974 the archive recorded 42 entries in an ordinary register.",
        locale="en",
    )

    assert analysis.metrics["hook_present"] is False


def test_unsupported_locale_falls_back_to_detected_supported_locale():
    analysis = _analyze(
        "Scene 1: Opening\nImagine a detailed story that follows one archive through a difficult year. "
        "In the end, the answer explains the archive's survival.",
        locale="de-DE",
    )

    assert analysis.metrics["locale_requested"] == "und"
    assert analysis.metrics["locale_detected"] == "en"
    assert analysis.metrics["locale_resolved"] == "en"
    assert analysis.metrics["locale_fallback_used"] is True
