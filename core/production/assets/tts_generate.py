import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_publish_files
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

# Minimum size (in bytes) for a valid audio file
MIN_AUDIO_SIZE_BYTES = 100
MEDIA_METADATA_SCHEMA_VERSION = 1

# Abstraction for TTS synthesis engine to allow easy provider extension
class TTSEngine:
    def synthesize(self, text: str) -> bytes:
        raise NotImplementedError("TTS engine must implement 'synthesize' method")

# ElevenLabs-specific implementation of the TTS engine
class ElevenLabsEngine(TTSEngine):
    def synthesize(self, text: str) -> bytes:
        """
        Placeholder for ElevenLabs API call.
        Would normally return MP3 binary data synthesized from input text.
        """
        return b"FAKE_AUDIO_DATA"*10


def run(topic: str,artifacts: dict | None = None, mock: bool = False)-> dict:
    """
    Generate TTS audio for a topic.

    - Reads script from output/{topic}/script.txt
    - Writes audio to output/{topic}/audio.mp3
    - Handles mock mode internally
    """
    log(f"[TTS] Start audio generation | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}

    script_path_value = artifacts.get("script_path")
    if not script_path_value:
        raise ValidationError("script_path artifact missing")
    script_path = Path(script_path_value)

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    audio_path = topic_dir / "audio.mp3"
    meta_path = topic_dir / "audio.json"

    topic_dir.mkdir(parents=True, exist_ok=True)

    # Validate input
    if not script_path.exists():
        raise ValidationError(f"Script not found: {script_path}")

    script_text = script_path.read_text(encoding="utf-8").strip()
    if not script_text:
        raise ValidationError("Script file is empty")

    # Generate audio
    start = time.time()

    if not mock:
        raise GenerationError("Real TTS generation is not implemented")
    audio_data = b"MOCK_AUDIO_DATA" * 50

    if not audio_data or len(audio_data) < MIN_AUDIO_SIZE_BYTES:
        raise GenerationError("Generated audio is invalid or too small")

    elapsed = time.time() - start

    metadata = {
        "schema_version": MEDIA_METADATA_SCHEMA_VERSION,
        "duration_sec": round(elapsed, 2),
        "char_count": len(script_text),
        "size_bytes": len(audio_data),
        "script_sha256": calculate_file_sha256(script_path),
        "audio_sha256": hashlib.sha256(audio_data).hexdigest(),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),}
    metadata_payload = json.dumps(metadata, indent=2, ensure_ascii=False)
    atomic_publish_files(
        {
            audio_path: lambda path: path.write_bytes(audio_data),
            meta_path: lambda path: path.write_text(
                metadata_payload,
                encoding="utf-8",
            ),
        }
    )

    log(f"[OK] [TTS] Audio generated | Path={audio_path} | Time={elapsed:.2f}s")

    return {
        "script_path": str(script_path),
        "audio_path": str(audio_path),
        "audio_meta_path": str(meta_path),
        "audio_size_bytes": len(audio_data),
        "char_count": len(script_text),
        "duration_sec": round(elapsed, 2),
        "mock": mock,}
