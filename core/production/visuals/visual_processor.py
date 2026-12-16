"""Inspect and prepare visual files for use in a scene."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from PIL import Image, ImageDraw, ImageFile, UnidentifiedImageError

from exceptions.validation import ValidationError


VISUAL_VALIDATOR_VERSION = "visual-validator-1"
IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm"})
MAX_IMAGE_BYTES = 50 * 1024 * 1024
MAX_VIDEO_BYTES = 500 * 1024 * 1024
SCENE_MIN_WIDTH = 1280
SCENE_MIN_HEIGHT = 720
THUMBNAIL_MIN_WIDTH = 1280
THUMBNAIL_MIN_HEIGHT = 720
THUMBNAIL_WARNING_BYTES = 2 * 1024 * 1024
ASPECT_TOLERANCE = 0.03
VideoProbe = Callable[[Path], dict[str, Any]]


@dataclass(frozen=True)
class VisualInspection:
    content_sha256: str
    media_type: str
    mime_type: str
    width: int
    height: int
    aspect_ratio: str
    duration_sec: float | None
    has_alpha: bool | None
    size_bytes: int
    preview_bytes: bytes
    warnings: tuple[str, ...]
    metrics: dict[str, Any]


class VisualProcessor:
    """Validate visual media and build non-destructive PNG previews."""

    def __init__(
        self,
        *,
        ffprobe_path: str = "ffprobe",
        video_probe: VideoProbe | None = None,
    ) -> None:
        self.ffprobe_path = ffprobe_path
        self._video_probe = video_probe or self._probe_video

    def inspect(
        self,
        filename: str,
        content: bytes,
        *,
        target_kind: str = "asset",
        known_hashes: Iterable[str] = (),
    ) -> VisualInspection:
        original_name = _validate_filename(filename)
        extension = Path(original_name).suffix.casefold()
        if extension not in IMAGE_EXTENSIONS | VIDEO_EXTENSIONS:
            raise ValidationError(
                "unsupported visual extension; allowed: "
                + ", ".join(sorted(IMAGE_EXTENSIONS | VIDEO_EXTENSIONS))
            )
        if not isinstance(content, bytes) or not content:
            raise ValidationError("visual file must not be empty")
        maximum = (
            MAX_IMAGE_BYTES if extension in IMAGE_EXTENSIONS else MAX_VIDEO_BYTES
        )
        if len(content) > maximum:
            raise ValidationError(f"visual file exceeds {maximum} bytes")
        _validate_signature(extension, content)
        content_sha256 = hashlib.sha256(content).hexdigest()
        duplicate = content_sha256 in set(known_hashes)
        if extension in IMAGE_EXTENSIONS:
            media = self._inspect_image(extension, content)
        else:
            media = self._inspect_video(extension, content)
        warnings = list(media["warnings"])
        if duplicate:
            warnings.append("duplicate visual content hash")
        if media["width"] < SCENE_MIN_WIDTH or media["height"] < SCENE_MIN_HEIGHT:
            warnings.append(
                f"low resolution: {media['width']}x{media['height']}"
            )
        if media["has_alpha"]:
            warnings.append("visual contains transparency")
        if target_kind == "thumbnail":
            if media["media_type"] != "image":
                raise ValidationError("thumbnail must be an image")
            ratio = media["width"] / media["height"]
            if abs(ratio - (16 / 9)) > ASPECT_TOLERANCE:
                raise ValidationError("thumbnail aspect ratio must be 16:9")
            if (
                media["width"] < THUMBNAIL_MIN_WIDTH
                or media["height"] < THUMBNAIL_MIN_HEIGHT
            ):
                raise ValidationError(
                    "thumbnail must be at least 1280x720 pixels"
                )
            if len(content) > THUMBNAIL_WARNING_BYTES:
                warnings.append("thumbnail exceeds the 2 MB delivery guideline")
        elif target_kind != "asset":
            raise ValidationError("target_kind must be asset or thumbnail")
        metrics = {
            "width": media["width"],
            "height": media["height"],
            "aspect_ratio": media["aspect_ratio"],
            "size_bytes": len(content),
            "media_type": media["media_type"],
            "duration_sec": media["duration_sec"],
            "has_alpha": media["has_alpha"],
            "duplicate_hash": duplicate,
        }
        return VisualInspection(
            content_sha256=content_sha256,
            media_type=media["media_type"],
            mime_type=media["mime_type"],
            width=media["width"],
            height=media["height"],
            aspect_ratio=media["aspect_ratio"],
            duration_sec=media["duration_sec"],
            has_alpha=media["has_alpha"],
            size_bytes=len(content),
            preview_bytes=media["preview_bytes"],
            warnings=tuple(dict.fromkeys(warnings)),
            metrics=metrics,
        )

    def _inspect_image(
        self,
        extension: str,
        content: bytes,
    ) -> dict[str, Any]:
        ImageFile.LOAD_TRUNCATED_IMAGES = False
        try:
            with Image.open(io.BytesIO(content)) as candidate:
                candidate.verify()
            with Image.open(io.BytesIO(content)) as source:
                source.load()
                width, height = source.size
                if width <= 0 or height <= 0:
                    raise ValidationError("visual image dimensions are invalid")
                has_alpha = _has_alpha(source)
                preview = _image_preview(source)
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ValidationError(f"visual image is corrupt: {exc}") from exc
        mime_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
        }[extension]
        return {
            "media_type": "image",
            "mime_type": mime_type,
            "width": width,
            "height": height,
            "aspect_ratio": _ratio_label(width, height),
            "duration_sec": None,
            "has_alpha": has_alpha,
            "preview_bytes": preview,
            "warnings": [],
        }

    def _inspect_video(
        self,
        extension: str,
        content: bytes,
    ) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="toyougen-visual-") as raw_dir:
            path = Path(raw_dir) / f"input{extension}"
            path.write_bytes(content)
            try:
                probe = self._video_probe(path)
            except ValidationError:
                raise
            except Exception as exc:
                raise ValidationError(f"visual video probe failed: {exc}") from exc
        width = _positive_probe_int(probe.get("width"), "video width")
        height = _positive_probe_int(probe.get("height"), "video height")
        duration = _positive_probe_number(
            probe.get("duration_sec"),
            "video duration",
        )
        return {
            "media_type": "video",
            "mime_type": {
                ".mp4": "video/mp4",
                ".mov": "video/quicktime",
                ".webm": "video/webm",
            }[extension],
            "width": width,
            "height": height,
            "aspect_ratio": _ratio_label(width, height),
            "duration_sec": duration,
            "has_alpha": None,
            "preview_bytes": _video_preview(width, height, duration),
            "warnings": [],
        }

    def _probe_video(self, path: Path) -> dict[str, Any]:
        command = [
            self.ffprobe_path,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "json",
            str(path),
        ]
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValidationError(f"ffprobe is unavailable: {exc}") from exc
        if result.returncode != 0:
            message = result.stderr.strip() or "unknown ffprobe error"
            raise ValidationError(f"visual video is corrupt: {message}")
        try:
            payload = json.loads(result.stdout)
            stream = payload["streams"][0]
            duration = payload["format"]["duration"]
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ValidationError("visual video metadata is incomplete") from exc
        return {
            "width": stream.get("width"),
            "height": stream.get("height"),
            "duration_sec": duration,
        }


def _validate_filename(filename: str) -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise ValidationError("filename must be a non-empty string")
    value = filename.strip()
    if Path(value).name != value or "/" in value or "\\" in value:
        raise ValidationError("filename must not contain a path")
    if value in {".", ".."}:
        raise ValidationError("filename is invalid")
    return value


def _validate_signature(extension: str, content: bytes) -> None:
    valid = False
    if extension == ".png":
        valid = content.startswith(b"\x89PNG\r\n\x1a\n")
    elif extension in {".jpg", ".jpeg"}:
        valid = content.startswith(b"\xff\xd8") and content.endswith(b"\xff\xd9")
    elif extension == ".webp":
        valid = (
            len(content) >= 12
            and content[:4] == b"RIFF"
            and content[8:12] == b"WEBP"
        )
    elif extension in {".mp4", ".mov"}:
        valid = len(content) >= 12 and content[4:8] == b"ftyp"
    elif extension == ".webm":
        valid = content.startswith(b"\x1aE\xdf\xa3")
    if not valid:
        raise ValidationError(f"{extension} file signature is invalid")


def _has_alpha(image: Image.Image) -> bool:
    if image.mode in {"RGBA", "LA"}:
        alpha = image.getchannel("A")
        extrema = alpha.getextrema()
        return extrema is not None and extrema[0] < 255
    if image.mode == "P" and "transparency" in image.info:
        return True
    return False


def _image_preview(image: Image.Image) -> bytes:
    source = image.convert("RGB")
    source.thumbnail((640, 360), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (640, 360), (18, 20, 24))
    left = (canvas.width - source.width) // 2
    top = (canvas.height - source.height) // 2
    canvas.paste(source, (left, top))
    stream = io.BytesIO()
    canvas.save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def _video_preview(width: int, height: int, duration: float) -> bytes:
    canvas = Image.new("RGB", (640, 360), (22, 26, 34))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((24, 24, 616, 336), outline=(78, 91, 115), width=3)
    draw.polygon([(294, 142), (294, 218), (366, 180)], fill=(226, 232, 240))
    draw.text((32, 300), f"Video {width}x{height} / {duration:.1f}s", fill="white")
    stream = io.BytesIO()
    canvas.save(stream, format="PNG", optimize=True)
    return stream.getvalue()


def _ratio_label(width: int, height: int) -> str:
    from math import gcd

    divisor = gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def _positive_probe_int(value: Any, name: str) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} is invalid") from exc
    if parsed <= 0:
        raise ValidationError(f"{name} is invalid")
    return parsed


def _positive_probe_number(value: Any, name: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} is invalid") from exc
    if parsed <= 0:
        raise ValidationError(f"{name} is invalid")
    return parsed
