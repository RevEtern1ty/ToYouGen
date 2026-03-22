import time
import json
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

# Minimum size (in bytes) for a valid audio file
MIN_AUDIO_SIZE_BYTES = 100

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
    log(f"🔊 [TTS] Start audio generation | Topic={topic} | Mock={mock}")

    artifacts = artifacts or {}

    script_path = artifacts.get("script_path")

    script_path = Path(script_path)

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    audio_path = topic_dir / "audio.mp3"
    meta_path = topic_dir / "audio.json"

    topic_dir.mkdir(parents=True, exist_ok=True)

    if not script_path:
        raise ValidationError("script_path artifact missing")

    # Validate input
    if not script_path.exists():
        raise ValidationError(f"Script not found: {script_path}")

    script_text = script_path.read_text(encoding="utf-8").strip()
    if not script_text:
        raise ValidationError("Script file is empty")

    # Generate audio
    start = time.time()

    if mock:
        audio_data = b"MOCK_AUDIO_DATA" * 50
    else:
        raise GenerationError("Real TTS generation is not implemented")

    if not audio_data or len(audio_data) < MIN_AUDIO_SIZE_BYTES:
        raise GenerationError("Generated audio is invalid or too small")

    # Save audio
    audio_path.write_bytes(audio_data)

    elapsed = time.time() - start

    # Save metadata
    metadata = {
        "duration_sec": round(elapsed, 2),
        "char_count": len(script_text),
        "size_bytes": audio_path.stat().st_size,
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),}

    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    log(f"✅ [TTS] Audio generated | Path={audio_path} | Time={elapsed:.2f}s")

    return {
        "script_path": str(script_path),
        "audio_path": str(audio_path),
        "audio_meta_path": str(meta_path),
        "audio_size_bytes": audio_path.stat().st_size,
        "char_count": len(script_text),
        "duration_sec": round(elapsed, 2),
        "mock": mock,}