import os
import time
from utils.logger import log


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

    if mock:
        log("🧪 [TTS] Mock mode enabled — generating placeholder audio")
        time.sleep(0.3)  # simulate work

        os.makedirs(output_dir, exist_ok=True)
        with open(audio_path, "wb") as f:
            f.write(b"MOCK_AUDIO_DATA")

        log(f"✅ [TTS] Mock audio written to {audio_path}")
        return

    # Real TTS will be implemented here
    log("🚧 [TTS] Real TTS not implemented yet")
    raise NotImplementedError("Real TTS generation is not implemented yet")