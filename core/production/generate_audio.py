import os
import json
import time
from datetime import datetime, timezone

from utils.logger import log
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
        return b"FAKE_AUDIO_DATA"


def save_metadata(topic: str, duration: float, chars: int, mock: bool):
    """
    Save audio generation metadata to audio.json for analysis/debug/UI.
    Includes duration, character count, mock flag, and UTC timestamp.
    """
    metadata = {
        "duration_sec": round(duration, 2),
        "char_count": chars,
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    out_path = os.path.join("output", topic, "audio.json")

    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)
    except OSError as e:
        raise GenerationError(f"Failed to write audio metadata: {e}")

# Entry point for audio generation from topic script
def run(topic: str, mock: bool = False)-> None:
    """
    Generates an audio file (MP3) from script.txt using ElevenLabs.
    Saves the result to output/{topic}/audio.mp3 and writes metadata to audio.json.
    """

    log(f"🎷 Starting audio generation for: {topic} | Mock: {mock}")

    # Define input/output paths
    output_dir = os.path.join("output", topic)
    script_path = os.path.join(output_dir, "script.txt")
    audio_path = os.path.join(output_dir, "audio.mp3")


    start_time = time.time()

    # Check if script.txt exists
    if not os.path.exists(script_path):
        raise ValidationError(f"Missing script.txt for topic: {topic}")

     # Read full script content
    with open(script_path, "r", encoding="utf-8") as f:
        script_text = f.read().strip()

    if not script_text:
        raise ValidationError("Script file is empty")

    # Generate audio
    try:
        if mock:
            log(f"🔹 Mock mode: generating dummy audio for {len(script_text)} characters")
            fake_audio = b"FAKE_MP3_CONTENT"*10
            if len(fake_audio) < MIN_AUDIO_SIZE_BYTES:
                raise GenerationError("Generated mock audio is too small to be valid.")
            audio_data = fake_audio
        else:
            engine = ElevenLabsEngine()
            audio_data = engine.synthesize(script_text)

    except Exception as e:
        raise GenerationError(f"TTS engine failed: {e}")

    if not audio_data or len(audio_data) < MIN_AUDIO_SIZE_BYTES:
        raise GenerationError("No audio data returned or content too small.")

    try:
        with open(audio_path, "wb") as f:
            f.write(audio_data)
    except OSError as e:
        raise GenerationError(f"Failed to write audio file: {e}")

    # Measure time and save metadata
    elapsed = time.time() - start_time
    save_metadata(topic, duration=elapsed, chars=len(script_text), mock=mock)

    log(f"✅ Audio generated | Path={audio_path} | Time={elapsed:.2f}s")
