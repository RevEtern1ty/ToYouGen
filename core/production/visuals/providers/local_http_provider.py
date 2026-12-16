"""Request image data from a local HTTP provider."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from core.domain.visuals import VisualPromptRevision
from core.production.visuals.providers.base import VisualProviderResponse
from exceptions.validation import ValidationError


MAX_RESPONSE_BYTES = 50 * 1024 * 1024
Transport = Callable[[Request, float], tuple[bytes, str, str]]


@dataclass(frozen=True)
class LocalHttpVisualProvider:
    endpoint: str
    timeout_sec: float = 60.0
    transport: Transport | None = None

    def __post_init__(self) -> None:
        _validate_local_endpoint(self.endpoint)
        if self.timeout_sec <= 0 or self.timeout_sec > 3600:
            raise ValidationError("visual provider timeout is invalid")

    def generate(
        self,
        prompt: VisualPromptRevision,
        *,
        seed: int | None = None,
    ) -> VisualProviderResponse:
        payload = json.dumps(
            {
                "prompt": _render_prompt(prompt),
                "negative_prompt": prompt.negative_prompt,
                "width": 1280,
                "height": 720,
                "seed": seed,
                "model": prompt.model,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=payload,
            method="POST",
            headers={
                "Accept": "application/json, image/png, image/jpeg, image/webp",
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "ToYouGen/visual-local-provider",
            },
        )
        try:
            content, content_type, final_url = (
                self.transport(request, self.timeout_sec)
                if self.transport
                else _transport(request, self.timeout_sec)
            )
        except HTTPError as exc:
            exc.close()
            raise ValidationError(
                f"local visual provider returned HTTP {exc.code}"
            ) from exc
        except (URLError, OSError, TimeoutError) as exc:
            raise ValidationError(
                f"local visual provider request failed: {exc}"
            ) from exc
        _validate_local_endpoint(final_url)
        if not content or len(content) > MAX_RESPONSE_BYTES:
            raise ValidationError("local visual provider response size is invalid")
        if content_type.startswith("image/"):
            image_bytes = content
            mime_type = content_type.split(";", 1)[0].strip().casefold()
            response_seed = seed
            model = prompt.model
        else:
            try:
                value = json.loads(content.decode("utf-8"))
                encoded = value["image_base64"]
                image_bytes = base64.b64decode(encoded, validate=True)
                mime_type = str(value.get("mime_type") or "image/png").casefold()
                response_seed = value.get("seed", seed)
                model = str(value.get("model") or prompt.model)
            except (
                KeyError,
                TypeError,
                ValueError,
                UnicodeError,
                json.JSONDecodeError,
            ) as exc:
                raise ValidationError(
                    "local visual provider response is invalid"
                ) from exc
        extension = {
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
        }.get(mime_type)
        if extension is None:
            raise ValidationError(
                f"local visual provider MIME type is unsupported: {mime_type}"
            )
        return VisualProviderResponse(
            content=image_bytes,
            filename=f"{prompt.scene_id}-local{extension}",
            provider="local_http",
            model=model,
            seed=response_seed,
            source_url=self.endpoint,
        )


def _transport(request: Request, timeout_sec: float) -> tuple[bytes, str, str]:
    with urlopen(request, timeout=timeout_sec) as response:
        content = response.read(MAX_RESPONSE_BYTES + 1)
        return (
            content,
            response.headers.get_content_type(),
            response.geturl(),
        )


def _validate_local_endpoint(endpoint: str) -> None:
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValidationError("local visual provider endpoint is required")
    parsed = urlparse(endpoint)
    if parsed.scheme not in {"http", "https"}:
        raise ValidationError("local visual provider endpoint must use HTTP(S)")
    if parsed.username or parsed.password or parsed.fragment:
        raise ValidationError("local visual provider endpoint contains unsafe parts")
    if parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValidationError("local visual provider endpoint must be loopback")


def _render_prompt(prompt: VisualPromptRevision) -> str:
    return "; ".join(
        value
        for value in (
            prompt.description,
            prompt.subject,
            prompt.environment,
            prompt.composition,
            prompt.camera,
            prompt.lighting,
            prompt.style,
            prompt.consistency_notes,
        )
        if value
    )
