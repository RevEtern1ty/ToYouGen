"""Validate generation options and their dependent settings."""

from dataclasses import dataclass, field, fields
from enum import Enum

from core.domain.config.url_validation import (
    require_http_endpoint,
    require_loopback_endpoint,
    require_remote_consent,
    require_remote_https_endpoint,
)


SUPPORTED_CONFIG_SECTIONS = frozenset(
    {
        "script",
        "tts",
        "images",
        "video",
        "shorts",
        "metadata",
        "pipeline",
    }
)


class SceneMode(str, Enum):
    AUTO = "auto"
    FIXED = "fixed"


STYLE_PRESETS = frozenset(
    {
        "science_documentary",
        "noir_narrative",
        "educational_explainer",
        "custom",
    }
)


@dataclass
class ContentQualityConfig:
    target_audience: str = "general audience"
    style_preset: str = "science_documentary"
    pacing: str = "balanced"
    words_per_minute: int = 150
    min_scene_words: int = 8
    max_scene_words: int = 500
    duration_tolerance_ratio: float = 0.35
    max_repeated_sentence_occurrences: int = 1
    repeated_ngram_size: int = 4
    max_repeated_ngram_occurrences: int = 3
    require_hook: bool = True
    require_transitions: bool = True
    require_conclusion: bool = True
    require_cta: bool = False
    min_factual_claims_per_100_words: float = 0.5
    prohibited_filler: list[str] = field(
        default_factory=lambda: [
            "as an ai language model",
            "in today's fast-paced world",
            "delve into",
            "it is important to note",
        ]
    )

    def validate(self) -> None:
        _require_text(self.target_audience, "script.quality.target_audience")
        if self.style_preset not in STYLE_PRESETS:
            raise ValueError(
                "script.quality.style_preset must be one of: "
                + ", ".join(sorted(STYLE_PRESETS))
            )
        if self.pacing not in {"slow", "balanced", "fast"}:
            raise ValueError(
                "script.quality.pacing must be slow, balanced, or fast"
            )
        _require_int(self.words_per_minute, "script.quality.words_per_minute")
        _require_int(self.min_scene_words, "script.quality.min_scene_words")
        _require_int(self.max_scene_words, "script.quality.max_scene_words")
        if self.min_scene_words > self.max_scene_words:
            raise ValueError(
                "script.quality.min_scene_words must be <= max_scene_words"
            )
        _require_ratio(
            self.duration_tolerance_ratio,
            "script.quality.duration_tolerance_ratio",
        )
        _require_int(
            self.max_repeated_sentence_occurrences,
            "script.quality.max_repeated_sentence_occurrences",
        )
        _require_int(
            self.repeated_ngram_size,
            "script.quality.repeated_ngram_size",
        )
        _require_int(
            self.max_repeated_ngram_occurrences,
            "script.quality.max_repeated_ngram_occurrences",
        )
        for value, label in (
            (self.require_hook, "require_hook"),
            (self.require_transitions, "require_transitions"),
            (self.require_conclusion, "require_conclusion"),
            (self.require_cta, "require_cta"),
        ):
            _require_bool(value, f"script.quality.{label}")
        _require_number(
            self.min_factual_claims_per_100_words,
            "script.quality.min_factual_claims_per_100_words",
            allow_zero=True,
        )
        if not isinstance(self.prohibited_filler, list) or not all(
            isinstance(item, str) and item.strip()
            for item in self.prohibited_filler
        ):
            raise ValueError(
                "script.quality.prohibited_filler must be a list of strings"
            )

    @classmethod
    def from_dict(cls, data: dict | None) -> "ContentQualityConfig":
        data = _require_mapping(data, "script.quality")
        _reject_unknown_fields(data, cls, "script.quality")
        return cls(**data)

@dataclass
class ScriptGenerationConfig:
    provider: str = "mock"
    endpoint: str = "http://localhost:11434/api/generate"
    model: str = "llama3.1:8b"
    timeout_sec: float = 30
    temperature: float = 0.7
    remote_consent_host: str = ""

    def validate(self) -> None:
        _require_text(self.provider, "script.generation.provider")
        if self.provider not in {"mock", "local_http", "remote_http", "openai"}:
            raise ValueError(
                "script.generation.provider must be one of: "
                "mock, local_http, remote_http, openai"
            )
        if self.provider == "local_http":
            require_loopback_endpoint(
                self.endpoint,
                "script.generation.endpoint",
            )
        elif self.provider in {"remote_http", "openai"}:
            require_remote_https_endpoint(
                self.endpoint,
                "script.generation.endpoint",
            )
            require_remote_consent(
                self.endpoint,
                self.remote_consent_host,
                "script.generation.endpoint",
            )
        else:
            require_http_endpoint(self.endpoint, "script.generation.endpoint")
        if (
            self.provider == "openai"
            and self.endpoint != "https://api.openai.com/v1/responses"
        ):
            raise ValueError(
                "OpenAI provider endpoint must be "
                "https://api.openai.com/v1/responses"
            )
        _require_text(self.model, "script.generation.model")
        _require_number(self.timeout_sec, "script.generation.timeout_sec")
        _require_number(
            self.temperature,
            "script.generation.temperature",
            allow_zero=True,
        )
        if not 0 <= self.temperature <= 2:
            raise ValueError("script.generation.temperature must be between 0 and 2")

    @classmethod
    def from_dict(cls, data: dict | None) -> "ScriptGenerationConfig":
        data = _require_mapping(data, "script.generation")
        _reject_unknown_fields(data, cls, "script.generation")
        return cls(
            provider=data.get("provider", "mock"),
            endpoint=data.get("endpoint", "http://localhost:11434/api/generate"),
            model=data.get("model", "llama3.1:8b"),
            timeout_sec=data.get("timeout_sec", 30),
            temperature=data.get("temperature", 0.7),
            remote_consent_host=data.get("remote_consent_host", ""),
        )


@dataclass
class ScriptConfig:
    scene_mode: str = "auto"
    fixed_scene_count: int | None = None
    max_scenes: int = 50
    language: str = "en"
    style: str = "documentary"
    tone: str = "serious, narrative"
    target_duration_sec: int = 1800
    generation: ScriptGenerationConfig = field(default_factory=ScriptGenerationConfig)
    quality: ContentQualityConfig = field(default_factory=ContentQualityConfig)

    def validate(self) -> None:
        if isinstance(self.generation, dict):
            self.generation = ScriptGenerationConfig.from_dict(self.generation)
        if isinstance(self.quality, dict):
            self.quality = ContentQualityConfig.from_dict(self.quality)

        _require_text(self.scene_mode, "script.scene_mode")
        if self.scene_mode not in {"auto", "fixed"}:
            raise ValueError("script.scene_mode must be 'auto' or 'fixed'")

        if self.fixed_scene_count is not None:
            _require_int(self.fixed_scene_count, "script.fixed_scene_count")

        if self.scene_mode == "fixed":
            if self.fixed_scene_count is None:
                raise ValueError("script.fixed_scene_count is required when scene_mode='fixed'")
            if self.fixed_scene_count <= 0:
                raise ValueError("script.fixed_scene_count must be > 0")

        _require_int(self.max_scenes, "script.max_scenes")
        _require_text(self.language, "script.language")
        _require_text(self.style, "script.style")
        _require_text(self.tone, "script.tone")
        _require_int(self.target_duration_sec, "script.target_duration_sec")
        if (
            self.scene_mode == "fixed"
            and self.fixed_scene_count is not None
            and self.fixed_scene_count > self.max_scenes
        ):
            raise ValueError(
                "script.fixed_scene_count must be <= script.max_scenes"
            )

        self.generation.validate()
        self.quality.validate()

    @classmethod
    def from_dict(cls, data: dict | None) -> "ScriptConfig":
        data = _require_mapping(data, "script")
        _reject_unknown_fields(data, cls, "script")
        return cls(
            scene_mode=data.get("scene_mode", "auto"),
            fixed_scene_count=data.get("fixed_scene_count"),
            max_scenes=data.get("max_scenes", 50),
            language=data.get("language", "en"),
            style=data.get("style", "documentary"),
            tone=data.get("tone", "serious, narrative"),
            target_duration_sec=data.get("target_duration_sec", 1800),
            generation=ScriptGenerationConfig.from_dict(data.get("generation")),
            quality=ContentQualityConfig.from_dict(data.get("quality")),
        )


@dataclass
class TTSConfig:
    enabled: bool = True
    workers: int = 2
    provider: str = "mock"
    model: str = "mock-narrator-v1"
    voice: str = "default"
    voice_name: str = "Default narrator"
    language: str = "en"
    output_format: str = "wav_44100"
    sample_rate_hz: int = 44100
    channels: int = 1
    speed: float = 1.0
    stability: float = 0.5
    similarity_boost: float = 0.75
    style: float = 0.0
    speaker_boost: bool = True
    normalize_loudness: bool = True
    loudness_target_lufs: float = -16.0
    true_peak_dbfs: float = -1.5
    trim_silence: bool = True
    max_silence_sec: float = 2.0
    duration_tolerance_ratio: float = 0.4
    final_format: str = "aac"
    bitrate_kbps: int = 192

    def validate(self) -> None:
        _require_bool(self.enabled, "tts.enabled")
        _require_int(self.workers, "tts.workers")
        _require_text(self.provider, "tts.provider")
        if self.provider not in {"mock", "manual", "elevenlabs"}:
            raise ValueError(
                "tts.provider must be mock, manual, or elevenlabs"
            )
        _require_text(self.model, "tts.model")
        _require_text(self.voice, "tts.voice")
        _require_text(self.voice_name, "tts.voice_name")
        _require_text(self.language, "tts.language")
        _require_text(self.output_format, "tts.output_format")
        _require_int(self.sample_rate_hz, "tts.sample_rate_hz")
        if not 8000 <= self.sample_rate_hz <= 192000:
            raise ValueError(
                "tts.sample_rate_hz must be between 8000 and 192000"
            )
        _require_int(self.channels, "tts.channels")
        if self.channels not in {1, 2}:
            raise ValueError("tts.channels must be 1 or 2")
        _require_number(self.speed, "tts.speed")
        if not 0.5 <= self.speed <= 2:
            raise ValueError("tts.speed must be between 0.5 and 2")
        for value, label in (
            (self.stability, "stability"),
            (self.similarity_boost, "similarity_boost"),
            (self.style, "style"),
        ):
            _require_ratio(value, f"tts.{label}")
        for value, label in (
            (self.speaker_boost, "speaker_boost"),
            (self.normalize_loudness, "normalize_loudness"),
            (self.trim_silence, "trim_silence"),
        ):
            _require_bool(value, f"tts.{label}")
        _require_signed_number(
            self.loudness_target_lufs,
            "tts.loudness_target_lufs",
        )
        if not -30 <= self.loudness_target_lufs <= -8:
            raise ValueError(
                "tts.loudness_target_lufs must be between -30 and -8"
            )
        _require_signed_number(self.true_peak_dbfs, "tts.true_peak_dbfs")
        if not -6 <= self.true_peak_dbfs <= -0.1:
            raise ValueError(
                "tts.true_peak_dbfs must be between -6 and -0.1"
            )
        _require_number(self.max_silence_sec, "tts.max_silence_sec")
        _require_ratio(
            self.duration_tolerance_ratio,
            "tts.duration_tolerance_ratio",
        )
        if self.final_format not in {"aac", "wav"}:
            raise ValueError("tts.final_format must be aac or wav")
        _require_int(self.bitrate_kbps, "tts.bitrate_kbps")
        if not 64 <= self.bitrate_kbps <= 512:
            raise ValueError(
                "tts.bitrate_kbps must be between 64 and 512"
            )


@dataclass
class ImagesConfig:
    enabled: bool = True
    images_per_scene: int = 2
    workers: int = 4
    max_images: int = 300
    width: int = 1280
    height: int = 720

    def validate(self) -> None:
        _require_bool(self.enabled, "images.enabled")
        _require_int(self.images_per_scene, "images.images_per_scene")
        _require_int(self.workers, "images.workers")
        _require_int(self.max_images, "images.max_images")
        _require_int(self.width, "images.width")
        _require_int(self.height, "images.height")


@dataclass
class VideoConfig:
    enabled: bool = True
    fps: int = 30
    format: str = "mp4"
    max_duration_sec: int = 600

    def validate(self) -> None:
        _require_bool(self.enabled, "video.enabled")
        _require_int(self.fps, "video.fps")
        _require_int(self.max_duration_sec, "video.max_duration_sec")
        _require_text(self.format, "video.format")


@dataclass
class ShortsConfig:
    enabled: bool = True
    count: int = 3
    duration_sec: int = 30

    def validate(self) -> None:
        _require_bool(self.enabled, "shorts.enabled")
        _require_int(self.count, "shorts.count", allow_zero=True)
        _require_int(self.duration_sec, "shorts.duration_sec")


@dataclass
class MetadataConfig:
    enabled: bool = True

    def validate(self) -> None:
        _require_bool(self.enabled, "metadata.enabled")


@dataclass
class PipelineConfig:
    show_progress: bool = True
    retry_count: int = 3
    step_timeout_sec: int = 120
    fail_fast: bool = True

    def validate(self) -> None:
        _require_bool(self.show_progress, "pipeline.show_progress")
        _require_int(self.retry_count, "pipeline.retry_count")
        _require_int(self.step_timeout_sec, "pipeline.step_timeout_sec")
        _require_bool(self.fail_fast, "pipeline.fail_fast")



@dataclass
class GenerationConfig:
    script: ScriptConfig = field(default_factory=ScriptConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    images: ImagesConfig = field(default_factory=ImagesConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    shorts: ShortsConfig = field(default_factory=ShortsConfig)
    metadata: MetadataConfig = field(default_factory=MetadataConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)

    def validate(self) -> None:
        self.script.validate()
        self.tts.validate()
        self.images.validate()
        self.video.validate()
        self.shorts.validate()
        self.metadata.validate()
        self.pipeline.validate()

    @classmethod
    def from_dict(cls, data: dict) -> "GenerationConfig":
        if not isinstance(data, dict):
            raise ValueError("Generation config must be a mapping")

        if "text" in data:
            raise ValueError(
                "Legacy config section 'text' is not supported; "
                "move text provider settings to 'script.generation'"
            )

        unknown_sections = sorted(set(data) - SUPPORTED_CONFIG_SECTIONS)
        if unknown_sections:
            raise ValueError(
                "Unknown generation config sections: "
                + ", ".join(unknown_sections)
            )

        config = cls(
            script=ScriptConfig.from_dict(data.get("script", {})),
            tts=_build_section(TTSConfig, data.get("tts", {}), "tts"),
            images=_build_section(ImagesConfig, data.get("images", {}), "images"),
            video=_build_section(VideoConfig, data.get("video", {}), "video"),
            shorts=_build_section(ShortsConfig, data.get("shorts", {}), "shorts"),
            metadata=_build_section(
                MetadataConfig,
                data.get("metadata", {}),
                "metadata",
            ),
            pipeline=_build_section(
                PipelineConfig,
                data.get("pipeline", {}),
                "pipeline",
            ),
        )
        config.validate()
        return config


def _require_mapping(value: object, label: str) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a mapping")
    return value


def _reject_unknown_fields(data: dict, config_type: type, label: str) -> None:
    allowed = {item.name for item in fields(config_type)}
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"Unknown {label} fields: {', '.join(unknown)}")


def _build_section(config_type: type, value: object, label: str):
    data = _require_mapping(value, label)
    _reject_unknown_fields(data, config_type, label)
    return config_type(**data)


def _require_bool(value: object, label: str) -> None:
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be a boolean")


def _require_int(value: object, label: str, *, allow_zero: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    if value < 0 or (value == 0 and not allow_zero):
        operator = ">= 0" if allow_zero else "> 0"
        raise ValueError(f"{label} must be {operator}")


def _require_number(value: object, label: str, *, allow_zero: bool = False) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")
    if value < 0 or (value == 0 and not allow_zero):
        operator = ">= 0" if allow_zero else "> 0"
        raise ValueError(f"{label} must be {operator}")


def _require_signed_number(value: object, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")


def _require_ratio(value: object, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")
    if not 0 <= value <= 1:
        raise ValueError(f"{label} must be between 0 and 1")


def _require_text(value: object, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
