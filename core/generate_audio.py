import os
import json
import time
from datetime import datetime, timezone
from utils.logger import log

# Synthesizes speech from text using ElevenLabs API (stub for now)
def synthesize_with_elevenlabs(text: str) -> bytes:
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
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

# Entry point for audio generation from topic script
def run(topic: str, mock: bool = False):
    """
    Generates an audio file (MP3) from script.txt using ElevenLabs.
    Saves the result to output/{topic}/audio.mp3 and writes metadata to audio.json.
    """
    log(f"🎷 Starting audio generation for: {topic} | Mock: {mock}")

    try:
        start_time = time.time()

        # Define input/output paths
        input_path = os.path.join("output", topic, "script.txt")
        output_path = os.path.join("output", topic, "audio.mp3")

        # Check if script.txt exists
        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Missing script.txt for topic: {topic}")

        # Read full script content
        with open(input_path, "r", encoding="utf-8") as f:
            script_text = f.read()

        # Generate fake or real audio depending on mock flag
        if mock:
            log(f"🔹 Mock mode: generating dummy audio for {len(script_text)} characters")
            fake_audio = b"FAKE_MP3_CONTENT"
            with open(output_path, "wb") as out:
                out.write(fake_audio)
        else:
            audio_data = synthesize_with_elevenlabs(script_text)
            if not audio_data or len(audio_data) < 100:
                raise ValueError("No audio data returned or content too small.")
            with open(output_path, "wb") as out:
                out.write(audio_data)

        # Measure time and save metadata
        elapsed = time.time() - start_time
        save_metadata(topic, duration=elapsed, chars=len(script_text), mock=mock)

        log(f"✅ Audio saved to: {output_path} | Time: {elapsed:.2f}s")

    except Exception as e:
        log(f"❌ Error during audio generation: {e}")
