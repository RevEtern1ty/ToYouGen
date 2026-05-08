from dataclasses import dataclass,field
from enum import Enum


class SceneMode(str, Enum):
    AUTO = "auto"
    FIXED = "fixed"

@dataclass
class ScriptGenerationConfig:
    provider: str = "mock"
    endpoint: str = "http://localhost:11434/api/generate"
    model: str = "llama3.1:8b"
    timeout_sec: float = 30
    temperature: float = 0.7

    def validate(self) -> None:
        if self.provider not in {"mock", "local_http"}:
            raise ValueError("script.generation.provider must be one of: mock, local_http")
        if not self.endpoint:
            raise ValueError("script.generation.endpoint must not be empty")
        if not self.model:
            raise ValueError("script.generation.model must not be empty")
        if self.timeout_sec <= 0:
            raise ValueError("script.generation.timeout_sec must be > 0")
        if not 0 <= self.temperature <= 2:
            raise ValueError("script.generation.temperature must be between 0 and 2")

    @classmethod
    def from_dict(cls, data: dict | None) -> "ScriptGenerationConfig":
        data = data or {}
        return cls(
            provider=data.get("provider", "mock"),
            endpoint=data.get("endpoint", "http://localhost:11434/api/generate"),
            model=data.get("model", "llama3.1:8b"),
            timeout_sec=data.get("timeout_sec", 30),
            temperature=data.get("temperature", 0.7),
        )


@dataclass
class ScriptConfig:
    scene_mode: str = "auto"
    fixed_scene_count: int | None = None
    max_scenes: int = 50
    generation: ScriptGenerationConfig = field(default_factory=ScriptGenerationConfig)

    def validate(self) -> None:
        if isinstance(self.generation, dict):
            self.generation = ScriptGenerationConfig.from_dict(self.generation)

        if self.scene_mode not in {"auto", "fixed"}:
            raise ValueError("script.scene_mode must be 'auto' or 'fixed'")

        if self.scene_mode == "fixed":
            if self.fixed_scene_count is None:
                raise ValueError("script.fixed_scene_count is required when scene_mode='fixed'")
            if self.fixed_scene_count <= 0:
                raise ValueError("script.fixed_scene_count must be > 0")

        if self.max_scenes <= 0:
            raise ValueError("script.max_scenes must be > 0")

        self.generation.validate()

    @classmethod
    def from_dict(cls, data: dict | None) -> "ScriptConfig":
        data = data or {}
        return cls(
            scene_mode=data.get("scene_mode", "auto"),
            fixed_scene_count=data.get("fixed_scene_count"),
            max_scenes=data.get("max_scenes", 50),
            generation=ScriptGenerationConfig.from_dict(data.get("generation")),
        )


@dataclass
class TextConfig:
    provider: str = "mock"
    local_model: str = "llama3.1:8b"
    local_endpoint: str = "http://localhost:11434/api/generate"
    temperature: float = 0.7
    max_tokens: int = 4000
    retries: int = 2
    require_json: bool = False

    def validate(self) -> None:
        if self.provider not in {"mock", "local_llm", "openai"}:
            raise ValueError("text.provider must be one of: mock, local_llm, openai")
        if not 0 <= self.temperature <= 2:
            raise ValueError("text.temperature must be between 0 and 2")
        if self.max_tokens <= 0:
            raise ValueError("text.max_tokens must be > 0")
        if self.retries < 0:
            raise ValueError("text.retries must be >= 0")
        if self.provider == "local_llm" and not self.local_endpoint:
            raise ValueError("text.local_endpoint must not be empty when provider is local_llm")


@dataclass
class TTSConfig:
    enabled: bool = True
    workers: int = 2
    voice: str = "default"
    speed: float = 1.0

    def validate(self) -> None:
        if self.workers <= 0:
            raise ValueError("tts.workers must be > 0")
        if self.speed <= 0:
            raise ValueError("tts.speed must be > 0")


@dataclass
class ImagesConfig:
    enabled: bool = True
    images_per_scene: int = 2
    workers: int = 4
    max_images: int = 300
    width: int = 1280
    height: int = 720

    def validate(self) -> None:
        if self.images_per_scene <= 0:
            raise ValueError("images.images_per_scene must be > 0")
        if self.workers <= 0:
            raise ValueError("images.workers must be > 0")
        if self.max_images <= 0:
            raise ValueError("images.max_images must be > 0")
        if self.width <= 0:
            raise ValueError("images.width must be > 0")
        if self.height <= 0:
            raise ValueError("images.height must be > 0")


@dataclass
class VideoConfig:
    enabled: bool = True
    fps: int = 30
    format: str = "mp4"
    max_duration_sec: int = 600

    def validate(self) -> None:
        if self.fps <= 0:
            raise ValueError("video.fps must be > 0")
        if self.max_duration_sec <= 0:
            raise ValueError("video.max_duration_sec must be > 0")
        if not self.format:
            raise ValueError("video.format must not be empty")


@dataclass
class ShortsConfig:
    enabled: bool = True
    count: int = 3
    duration_sec: int = 30

    def validate(self) -> None:
        if self.count < 0:
            raise ValueError("shorts.count must be >= 0")
        if self.duration_sec <= 0:
            raise ValueError("shorts.duration_sec must be > 0")


@dataclass
class MetadataConfig:
    enabled: bool = True

    def validate(self) -> None:
        pass


@dataclass
class PipelineConfig:
    show_progress: bool = True
    retry_count: int = 3
    step_timeout_sec: int = 120
    fail_fast: bool = True

    def validate(self) -> None:
        if self.retry_count <= 0:
            raise ValueError("pipeline.retry_count must be > 0")
        if self.step_timeout_sec <= 0:
            raise ValueError("pipeline.step_timeout_sec must be > 0")



@dataclass
class GenerationConfig:
    script: ScriptConfig = field(default_factory=ScriptConfig)
    text: TextConfig = field(default_factory=TextConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    images: ImagesConfig = field(default_factory=ImagesConfig)
    video: VideoConfig = field(default_factory=VideoConfig)
    shorts: ShortsConfig = field(default_factory=ShortsConfig)
    metadata: MetadataConfig = field(default_factory=MetadataConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)

    def validate(self) -> None:
        self.script.validate()
        self.text.validate()
        self.tts.validate()
        self.images.validate()
        self.video.validate()
        self.shorts.validate()
        self.metadata.validate()
        self.pipeline.validate()

    @classmethod
    def from_dict(cls, data: dict) -> "GenerationConfig":
        config = cls(
            script=ScriptConfig.from_dict(data.get("script", {})),
            text=TextConfig(**data.get("text", {})),
            tts=TTSConfig(**data.get("tts", {})),
            images=ImagesConfig(**data.get("images", {})),
            video=VideoConfig(**data.get("video", {})),
            shorts=ShortsConfig(**data.get("shorts", {})),
            metadata=MetadataConfig(**data.get("metadata", {})),
            pipeline=PipelineConfig(**data.get("pipeline", {})),
        )
        config.validate()
        return config
