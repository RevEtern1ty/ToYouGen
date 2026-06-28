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
