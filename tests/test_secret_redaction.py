from core.domain.provider_diagnostics import REDACTED, redact_metadata


def test_provider_diagnostics_redact_secrets_content_and_url_credentials():
    result = redact_metadata(
        {
            "authorization": "Bearer secret",
            "prompt": "private prompt",
            "endpoint": "https://user:pass@example.test/api?token=secret&safe=1",
            "nested": {"api_key": "secret"},
        }
    )

    assert result["authorization"] == REDACTED
    assert result["prompt"] == REDACTED
    assert result["nested"]["api_key"] == REDACTED
    assert "user:pass" not in result["endpoint"]
    assert "secret" not in result["endpoint"]
    assert "safe=1" in result["endpoint"]
