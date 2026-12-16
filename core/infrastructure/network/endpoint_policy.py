"""Validate the runtime destination against the selected provider scope."""

from __future__ import annotations

import ipaddress
import socket
import urllib.request
from enum import Enum
from typing import Any, Callable
from urllib.parse import urljoin, urlsplit

from core.domain.config.url_validation import (
    endpoint_hostname,
    require_loopback_endpoint,
    require_remote_consent,
    require_remote_https_endpoint,
)


class EndpointScope(str, Enum):
    LOCAL_HTTP = "LOCAL_HTTP"
    REMOTE_HTTP = "REMOTE_HTTP"


Resolver = Callable[..., list[tuple[Any, ...]]]


def validate_runtime_endpoint(
    endpoint: str,
    *,
    scope: EndpointScope,
    consent_host: str = "",
    resolver: Resolver = socket.getaddrinfo,
) -> str:
    if scope is EndpointScope.LOCAL_HTTP:
        validated = require_loopback_endpoint(endpoint, "provider endpoint")
    else:
        validated = require_remote_https_endpoint(
            endpoint,
            "provider endpoint",
        )
        require_remote_consent(
            validated,
            consent_host,
            "provider endpoint",
        )
    hostname = endpoint_hostname(validated, "provider endpoint")
    parsed = urlsplit(validated)
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    try:
        resolved = resolver(hostname, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ConnectionError(
            f"provider endpoint host could not be resolved: {hostname}"
        ) from exc
    addresses = {
        str(item[4][0])
        for item in resolved
        if len(item) >= 5
        and isinstance(item[4], tuple)
        and item[4]
    }
    if not addresses:
        raise ConnectionError(
            f"provider endpoint host resolved to no addresses: {hostname}"
        )
    for raw in addresses:
        try:
            address = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise ConnectionError(
                f"provider endpoint resolved to an invalid address: {raw}"
            ) from exc
        if scope is EndpointScope.LOCAL_HTTP and not address.is_loopback:
            raise ConnectionError(
                "local provider endpoint resolved outside loopback"
            )
        if scope is EndpointScope.REMOTE_HTTP and not address.is_global:
            raise ConnectionError(
                "remote provider endpoint resolved to a non-public address"
            )
    return validated


def open_provider_request(
    request: urllib.request.Request,
    *,
    timeout: float,
    scope: EndpointScope,
    consent_host: str = "",
    resolver: Resolver = socket.getaddrinfo,
    urlopen: Callable[..., Any] | None = None,
) -> Any:
    validate = lambda endpoint: validate_runtime_endpoint(
        endpoint,
        scope=scope,
        consent_host=consent_host,
        resolver=resolver,
    )
    validate(request.full_url)
    if urlopen is not None:
        response = urlopen(request, timeout=timeout)
    else:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _ValidatedRedirectHandler(validate),
        )
        response = opener.open(request, timeout=timeout)
    final_url = getattr(response, "geturl", lambda: request.full_url)()
    validate(str(final_url))
    return response


class _ValidatedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, validate: Callable[[str], str]) -> None:
        super().__init__()
        self._validate = validate

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        target = urljoin(req.full_url, newurl)
        self._validate(target)
        return super().redirect_request(req, fp, code, msg, headers, target)
