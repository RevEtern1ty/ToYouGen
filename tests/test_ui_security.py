import pytest

from ui.backend.routes import request_host_allowed, request_origin_allowed
from ui.backend.server import validate_bind_host


@pytest.mark.parametrize(
    "host",
    ["127.0.0.1:8765", "localhost:8765", "[::1]:8765"],
)
def test_local_hosts_are_allowed(host):
    assert request_host_allowed(host)


@pytest.mark.parametrize(
    "host",
    ["evil.example", "0.0.0.0:8765", "192.168.1.5:8765", ""],
)
def test_nonlocal_host_headers_are_rejected(host):
    assert not request_host_allowed(host)


def test_cross_origin_mutation_is_rejected():
    assert not request_origin_allowed(
        "https://evil.example",
        "127.0.0.1:8765",
    )
    assert request_origin_allowed(
        "http://127.0.0.1:8765",
        "127.0.0.1:8765",
    )


def test_external_bind_requires_explicit_opt_in():
    with pytest.raises(ValueError, match="External UI binding is disabled"):
        validate_bind_host("0.0.0.0")
    assert validate_bind_host("0.0.0.0", allow_external=True) == "0.0.0.0"
