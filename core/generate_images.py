import os
import time
from utils.logger import log

# Placeholder image generation function
def mock_image_gen(prompt: str) -> bytes:
    """
    Generates dummy image data (PNG bytes).
    Replace with actual image API (e.g., OpenAI, DALL-E, etc.)
    """
    return b"FAKE_IMAGE_DATA"

def run(topic: str, mock: bool = False):
    """
    Generates image(s) from script lines for the given topic.
    In mock mode, generates fake binary data for images.
    Saves outputs to output/{topic}/images/
    """
    log(f"🌇 Starting image generation for: {topic} | Mock: {mock}")

    try:
        start = time.time()

        input_path = os.path.join("output", topic, "script.txt")
        output_dir = os.path.join("output", topic, "images")
        os.makedirs(output_dir, exist_ok=True)

        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Missing script.txt for topic: {topic}")

        with open(input_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f.readlines() if line.strip()]

        for i, line in enumerate(lines):
            prompt = line[:100]  # Limit length for safety
            img_data = mock_image_gen(prompt) if mock else mock_image_gen(prompt)  # Replace later

            img_path = os.path.join(output_dir, f"img_{i+1:02}.png")
            with open(img_path, "wb") as out:
                out.write(img_data)

        elapsed = time.time() - start
        log(f"✅ Generated {len(lines)} images in {elapsed:.2f}s")

    except Exception as e:
        log(f"❌ Error during image generation: {e}")
