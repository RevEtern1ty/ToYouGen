import os
import time
import json
from datetime import datetime, timezone

from utils.logger import log
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

MIN_IMAGE_SIZE_BYTES = 64
# Maximum number of images to generate (safety limit for large scripts)
MAX_IMAGE_COUNT = 50

# Placeholder image generation function
def mock_image_gen(prompt: str) -> bytes:
    """
    Generates dummy image data (simulated PNG byte content).
    Intended as a mock/stub for a real image generation API (e.g., OpenAI, DALL·E).
    """
    payload = f"FAKE_IMAGE:{len(prompt)}".encode("utf-8")
    return payload * 10

def generate_image(prompt: str)-> bytes:
    """
      Real image generation entry point.
      To be implemented with an external API (e.g. OpenAI, Stable Diffusion).
      """
    raise NotImplementedError("Real image generation not implemented")

def save_metadata(topic: str, count: int, duration: float, mock: bool):
    """
    Saves image generation metadata to output/{topic}/images/image.json
    Includes total number of images, generation duration (in seconds), UTC timestamp, and mock mode flag.
    """
    metadata = {
        "count": count,
        "duration_sec": round(duration, 2),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    out_path = os.path.join("output", topic, "images", "image.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

def run(topic: str, mock: bool = False)-> None:
    """
    Reads script.txt for the given topic, and generates an image per line.
    - In mock mode: produces fake binary content for each image.
    - In real mode: placeholder for integrating with real image generation API.

    Each image is saved as output/{topic}/images/image_##.png
    Metadata is saved to output/{topic}/images/image.json
    """
    log(f"🖼️ Starting image generation | Topic={topic} | Mock={mock}")

    start = time.time()

    # Resolve input (script) and output (image) paths
    input_path = os.path.join("output", topic, "script.txt")
    output_dir = os.path.join("output", topic, "images")
    os.makedirs(output_dir, exist_ok=True)

    # Validate input topic name not empty
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")


     # Validate input script presence
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Missing script.txt for topic: {topic}")

    # Read non-empty lines from script.txt
    with open(input_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]

    # Validate input script not blank
    if not lines:
        raise ValueError("Script is empty, cannot generate images.")

    image_count = 0

    # Generate image for each line of script

    for i, line in enumerate(lines):
        if i >= MAX_IMAGE_COUNT:
            log(f"⚠️ Reached image generation limit of {MAX_IMAGE_COUNT}, skipping the rest.")
            break

        prompt = line[:100]  # Limit prompt for safety in real APIs

        # Use mock or real generator
        try:
            if mock:
                img_data = mock_image_gen(prompt)
            else:
                img_data = generate_image(prompt)
        except Exception as e:
            raise GenerationError(f"Image generation failed at index {i}: {e}")

        if not img_data or len(img_data) < MIN_IMAGE_SIZE_BYTES:
            raise GenerationError(f"Generated image {i + 1} is invalid or too small")

        filename = f"image_{i + 1:02}.png"
        file_path = os.path.join(output_dir, filename)

        try:
            with open(file_path, "wb") as f:
                f.write(img_data)
        except OSError as e:
            raise GenerationError(f"Failed to write image file {filename}: {e}")

        image_count += 1

    elapsed = time.time() - start
    save_metadata(topic, count=image_count, duration=elapsed, mock=mock)

    log(f"✅ [IMG] Generated {image_count} images | Time={elapsed:.2f}s")