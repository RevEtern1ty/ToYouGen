"""Check provider URLs against the required protocol and host scope."""

import ipaddress
from urllib.parse import urlsplit


def require_http_endpoint(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")

    endpoint = value.strip()
    try:
        parsed = urlsplit(endpoint)
        parsed_port = parsed.port
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid HTTP(S) URL") from exc

    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError(f"{field_name} must use http or https")
    if not parsed.hostname or any(character.isspace() for character in parsed.hostname):
        raise ValueError(f"{field_name} must include a valid host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError(f"{field_name} must not include credentials")
    if parsed.fragment:
        raise ValueError(f"{field_name} must not include a fragment")
    if parsed_port is not None and not 1 <= parsed_port <= 65535:
        raise ValueError(f"{field_name} port must be between 1 and 65535")

    return endpoint


def require_loopback_endpoint(value: object, field_name: str) -> str:
    endpoint = require_http_endpoint(value, field_name)
    hostname = endpoint_hostname(endpoint, field_name)
    if not is_loopback_hostname(hostname):
        raise ValueError(f"{field_name} must use a loopback host")
    return endpoint


def require_remote_https_endpoint(value: object, field_name: str) -> str:
    endpoint = require_http_endpoint(value, field_name)
    parsed = urlsplit(endpoint)
    if parsed.scheme.lower() != "https":
        raise ValueError(f"{field_name} must use https for a remote provider")
    hostname = endpoint_hostname(endpoint, field_name)
    if is_loopback_hostname(hostname):
        raise ValueError(f"{field_name} must not use a loopback host")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError(f"{field_name} must use a public remote host")
    return endpoint


def require_remote_consent(
    endpoint: str,
    consent_host: object,
    field_name: str,
) -> str:
    hostname = endpoint_hostname(endpoint, field_name)
    if not isinstance(consent_host, str) or not consent_host.strip():
        raise ValueError(
            f"{field_name} requires explicit consent for remote host {hostname}"
        )
    canonical_consent = canonical_hostname(consent_host, field_name)
    if canonical_consent != hostname:
        raise ValueError(
            f"{field_name} consent is for {canonical_consent}, not {hostname}"
        )
    return hostname


def endpoint_hostname(endpoint: str, field_name: str = "endpoint") -> str:
    try:
        parsed = urlsplit(endpoint)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid HTTP(S) URL") from exc
    if not parsed.hostname:
        raise ValueError(f"{field_name} must include a valid host")
    return canonical_hostname(parsed.hostname, field_name)


def canonical_hostname(value: str, field_name: str = "hostname") -> str:
    text = value.rstrip(".").casefold()
    if not text or any(character.isspace() for character in text):
        raise ValueError(f"{field_name} must include a valid host")
    try:
        return text.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError(f"{field_name} contains an invalid host") from exc


def is_loopback_hostname(hostname: str) -> bool:
    canonical = canonical_hostname(hostname)
    if canonical == "localhost":
        return True
    try:
        return ipaddress.ip_address(canonical).is_loopback
    except ValueError:
        return False
