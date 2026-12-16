"""Send structured requests to an approved remote HTTP endpoint."""

from __future__ import annotations

import socket
import os
from pathlib import Path
from typing import Any

from core.domain.config.url_validation import (
    require_remote_consent,
    require_remote_https_endpoint,
)
from core.infrastructure.network import EndpointScope, open_provider_request
from core.infrastructure.security import PlatformSecretStore
from core.infrastructure.storage.paths import SECRETS_DIR
from core.production.content.text_generation.providers.base import (
    get_config_value,
)
from core.production.content.text_generation.providers.local_http_provider import (
    LocalHttpTextProvider,
)


_MISSING = object()


class RemoteHttpTextProvider(LocalHttpTextProvider):
    """Consent-bound HTTPS provider using the generic structured contract."""

    def __init__(
        self,
        config: object | None = None,
        *,
        urlopen: Any = None,
        resolver: Any = socket.getaddrinfo,
        api_key: str | None = None,
        secrets_path: Path | None = None,
    ) -> None:
        super().__init__(
            _local_constructor_config(config),
            urlopen=urlopen,
            resolver=resolver,
        )
        self.endpoint = require_remote_https_endpoint(
            get_config_value(config, "script.generation.endpoint", _MISSING),
            "script.generation.endpoint",
        )
        consent_host = get_config_value(
            config,
            "script.generation.remote_consent_host",
            "",
        )
        self.remote_consent_host = require_remote_consent(
            self.endpoint,
            consent_host,
            "script.generation.endpoint",
        )
        self._api_key = _resolve_optional_api_key(
            api_key,
            secrets_path or SECRETS_DIR / "secrets.json",
        )

    def _open(self, request: Any) -> Any:
        if self._api_key:
            request.add_header("Authorization", f"Bearer {self._api_key}")
        return open_provider_request(
            request,
            timeout=self.timeout_sec,
            scope=EndpointScope.REMOTE_HTTP,
            consent_host=self.remote_consent_host,
            resolver=self._resolver,
            urlopen=self._urlopen,
        )

    def _sanitize(self, value: str) -> str:
        if self._api_key:
            return value.replace(self._api_key, "[REDACTED]")
        return value


def _local_constructor_config(config: object | None) -> dict[str, Any]:
    return {
        "script": {
            "generation": {
                "endpoint": "http://127.0.0.1/",
                "model": get_config_value(
                    config,
                    "script.generation.model",
                    _MISSING,
                ),
                "timeout_sec": get_config_value(
                    config,
                    "script.generation.timeout_sec",
                    30,
                ),
                "temperature": get_config_value(
                    config,
                    "script.generation.temperature",
                    0.7,
                ),
            }
        }
    }


def _resolve_optional_api_key(explicit: str | None, secrets_path: Path) -> str | None:
    candidate = explicit or os.environ.get("TOYOUGEN_REMOTE_HTTP_API_KEY")
    if candidate and candidate.strip():
        return candidate.strip()
    if secrets_path.is_file():
        candidate = PlatformSecretStore(
            secrets_path,
            allowed_fields={"text_api_key", "tts_api_key"},
        ).get("text_api_key")
        if candidate and candidate.strip():
            return candidate.strip()
    return None
