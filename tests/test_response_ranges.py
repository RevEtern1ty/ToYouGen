"""Verify byte ranges and response headers for media requests."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from ui.backend.response import parse_byte_range, write_file_response


class _Handler:
    def __init__(self, range_header: str | None = None) -> None:
        self.headers = {} if range_header is None else {"Range": range_header}
        self.path = "/api/topics/demo/render/video/content"
        self.wfile = io.BytesIO()
        self.status = None
        self.response_headers: dict[str, str] = {}

    def send_response(self, status: int) -> None:
        self.status = status

    def send_header(self, name: str, value: str) -> None:
        self.response_headers[name] = value

    def end_headers(self) -> None:
        return None


@pytest.mark.parametrize(
    ("value", "size", "expected"),
    [
        (None, 10, None),
        ("bytes=0-3", 10, (0, 3)),
        ("bytes=4-", 10, (4, 9)),
        ("bytes=-4", 10, (6, 9)),
        ("bytes=7-99", 10, (7, 9)),
    ],
)
def test_parse_byte_range(value: str | None, size: int, expected) -> None:
    assert parse_byte_range(value, size) == expected


@pytest.mark.parametrize(
    "value",
    ["items=0-2", "bytes=", "bytes=1-2,4-5", "bytes=20-", "bytes=4-2"],
)
def test_parse_byte_range_rejects_invalid_or_unsatisfiable_ranges(value: str) -> None:
    with pytest.raises(ValueError):
        parse_byte_range(value, 10)


def test_write_file_response_streams_requested_mp4_range(tmp_path: Path) -> None:
    path = tmp_path / "final_video.mp4"
    path.write_bytes(b"0123456789")
    handler = _Handler("bytes=2-5")

    write_file_response(handler, path, "video/mp4")

    assert handler.status == 206
    assert handler.response_headers["Content-Type"] == "video/mp4"
    assert handler.response_headers["Accept-Ranges"] == "bytes"
    assert handler.response_headers["Content-Range"] == "bytes 2-5/10"
    assert handler.response_headers["Content-Length"] == "4"
    assert handler.response_headers["X-Content-Type-Options"] == "nosniff"
    assert handler.wfile.getvalue() == b"2345"


def test_write_file_response_returns_416_without_content(tmp_path: Path) -> None:
    path = tmp_path / "final_video.mp4"
    path.write_bytes(b"0123456789")
    handler = _Handler("bytes=99-")

    write_file_response(handler, path, "video/mp4")

    assert handler.status == 416
    assert handler.response_headers["Content-Range"] == "bytes */10"
    assert handler.wfile.getvalue() == b""


def test_write_file_response_sets_safe_download_filename(tmp_path: Path) -> None:
    path = tmp_path / "customer_download.zip"
    path.write_bytes(b"PK fixture")
    handler = _Handler(range_header=None)

    write_file_response(
        handler,
        path,
        "application/zip",
        download_name="customer_download.zip",
    )

    assert handler.response_headers["Content-Disposition"] == (
        'attachment; filename="customer_download.zip"'
    )
    with pytest.raises(ValueError, match="safe filename"):
        write_file_response(
            _Handler(range_header=None),
            path,
            "application/zip",
            download_name="../unsafe.zip",
        )
