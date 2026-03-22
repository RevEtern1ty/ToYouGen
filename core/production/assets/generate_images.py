import time
import json
from datetime import datetime, timezone

from core.infrastructure.logging.logger import log
from core.infrastructure.storage import OUTPUT_DIR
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

def run(topic: str,artifacts: dict | None = None, mock: bool = False)-> dict:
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
    topic_dir = OUTPUT_DIR / topic
    script_path = topic_dir / "script.txt"
    images_dir = topic_dir / "images"
    meta_path = images_dir / "image.json"

    images_dir.mkdir(parents=True, exist_ok=True)

    # Validate input topic name not empty
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")


     # Validate input script presence
    if not script_path.exists():
        raise ValidationError(f"Missing script.txt for topic: {topic}")

    # Read non-empty lines from script.txt
    lines = [
        line.strip()
        for line in script_path.read_text(encoding="utf-8").splitlines()
        if line.strip()]

    # Validate input script not blank
    if not lines:
        raise ValidationError("Script is empty, cannot generate images.")

    image_count = 0

    # Generate image for each line of script
    for i, line in enumerate(lines):
        if i >= MAX_IMAGE_COUNT:
            log(f"⚠️ Reached image generation limit of {MAX_IMAGE_COUNT}, skipping the rest.")
            break

        prompt = line[:100]  # Limit prompt for safety in real APIs

        # Use mock or real generator
        img_data = mock_image_gen(prompt) if mock else generate_image(prompt)

        if not img_data or len(img_data) < MIN_IMAGE_SIZE_BYTES:
            raise GenerationError(f"Generated image {i + 1} is invalid")

        image_path = images_dir / f"image_{i + 1:02}.png"
        image_path.write_bytes(img_data)

        image_count += 1

    elapsed = time.time() - start

    # Save metadata
    metadata = {
        "count": image_count,
        "duration_sec": round(elapsed, 2),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),}

    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    log(f"✅ [IMG] Generated {image_count} images | Time={elapsed:.2f}s")

    return {
        "script_path": str(script_path),
        "images_dir": str(images_dir),
        "images_count": image_count,
        "metadata_path": str(meta_path),
        "mock": mock,}