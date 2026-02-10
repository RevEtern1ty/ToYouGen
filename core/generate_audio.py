import os
from utils.logger import log

# Synthesizes speech from text using ElevenLabs API (stub for now)
def synthesize_with_elevenlabs(text: str, voice: str = "default") -> bytes:
    """
    Placeholder for ElevenLabs API call.
    Would normally return MP3 binary data synthesized from input text.
    """
    return b"FAKE_AUDIO_DATA"

# Entry point for audio generation from topic script

def run(topic: str, mock: bool = False):
    """
    Generates an audio file (MP3) from script.txt using ElevenLabs.
    Saves the result to output/{topic}/audio.mp3
    """
    log(f"🎷 Starting audio generation for: {topic} | Mock: {mock}")

    try:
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
            log(f"🔹 Mock mode: pretending to synthesize audio for {len(script_text.splitlines())} lines")
            with open(output_path, "wb") as out:
                out.write(b"FAKE_MP3_CONTENT")
        else:
            audio_data = synthesize_with_elevenlabs(script_text)
            with open(output_path, "wb") as out:
                out.write(audio_data)

        log(f"✅ Audio saved to: {output_path}")

    except Exception as e:
        log(f"❌ Error during audio generation: {e}")