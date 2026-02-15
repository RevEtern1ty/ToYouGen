import os
import time
import json
from datetime import datetime, timezone
from utils.logger import log

MIN_AUDIO_SIZE_BYTES = 64

def save_metadata(topic: str, duration: float, size: int, mock: bool) -> None:
    metadata = {
        "duration_sec": round(duration, 2),
        "size_bytes": size,
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }

    path = os.path.join("output", topic, "audio.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)


def run(topic: str, mock: bool = False)-> None:
    """
    Generate TTS audio for a topic.

    - Reads script from output/{topic}/script.txt
    - Writes audio to output/{topic}/audio.mp3
    - Handles mock mode internally
    """
    log(f"🔊 [TTS] Start audio generation | Topic={topic} | Mock={mock}")

    output_dir = os.path.join("output", topic)
    script_path = os.path.join(output_dir, "script.txt")
    audio_path = os.path.join(output_dir, "audio.mp3")

    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Script not found: {script_path}")

    os.makedirs(output_dir, exist_ok=True)

    start = time.time()

    if mock:
        log("🧪 [TTS] Mock mode enabled")

        # Simulate processing time
        time.sleep(0.3)

        # Write non-trivial dummy audio
        dummy_audio = b"MOCK_AUDIO_DATA" * 50
        with open(audio_path, "wb") as f:
            f.write(dummy_audio)

    else:
        log("🚧 [TTS] Real TTS not implemented yet")
        raise NotImplementedError("Real TTS generation is not implemented yet")

    elapsed = time.time() - start
    size = os.path.getsize(audio_path)

    if size < MIN_AUDIO_SIZE_BYTES:
        raise ValueError("Generated audio file is too small to be valid")

    save_metadata(topic, duration=elapsed, size=size, mock=mock)

    log(f"✅ [TTS] Audio generated | Path={audio_path} | Time={elapsed:.2f}s")