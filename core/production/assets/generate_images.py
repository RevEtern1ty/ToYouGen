import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import (
    atomic_publish_directory,
    atomic_write_bytes,
    atomic_write_json,
)
from core.infrastructure.storage import OUTPUT_DIR
from core.production.content.script_integrity import calculate_file_sha256
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

MIN_IMAGE_SIZE_BYTES = 64
# Maximum number of images to generate (safety limit for large scripts)
MAX_IMAGE_COUNT = 50
IMAGE_METADATA_SCHEMA_VERSION = 1

# Placeholder image generation function
def mock_image_gen(prompt: str) -> bytes:
    """
    Generates dummy image data (simulated PNG byte content).
    Intended as a mock/stub for a real image generation API (e.g., OpenAI, DALL-E).
    """
    payload = f"FAKE_IMAGE:{len(prompt)}".encode("utf-8")
    return payload * 10

def generate_image(prompt: str)-> bytes:
    """
      Real image generation entry point.
      To be implemented with an external API (e.g. OpenAI, Stable Diffusion).
      """
    raise NotImplementedError("Real image generation not implemented")

def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    """
    Reads script.txt for the given topic and generates configured image variants.
    - In mock mode: produces fake binary content for each image.
    - In real mode: placeholder for integrating with real image generation API.

    Each image is saved as output/{topic}/images/image_##.png
    Metadata is saved to output/{topic}/images/image.json
    """
    log(f"[IMAGE] Starting image generation | Topic={topic} | Mock={mock}")

    start = time.time()
    artifacts = artifacts or {}

    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    # Resolve input (script) and output (image) paths
    topic_dir = OUTPUT_DIR / topic
    script_path_value = artifacts.get("script_path")
    if not script_path_value:
        raise ValidationError("script_path artifact missing")
    script_path = Path(script_path_value)
    images_dir = topic_dir / "images"
    meta_path = images_dir / "image.json"

    if not script_path.exists():
        raise ValidationError(f"Script not found: {script_path}")
    if not script_path.is_file():
        raise ValidationError(f"script_path is not a file: {script_path}")

    # Read non-empty lines from script.txt
    lines = [
        line.strip()
        for line in script_path.read_text(encoding="utf-8").splitlines()
        if line.strip()]

    # Validate input script not blank
    if not lines:
        raise ValidationError("Script is empty, cannot generate images.")

    if not mock:
        raise GenerationError("Real image generation is not implemented")

    config = (context or {}).get("config")
    images_config = getattr(config, "images", None)
    images_per_scene = getattr(images_config, "images_per_scene", 1)
    max_images = getattr(images_config, "max_images", MAX_IMAGE_COUNT)
    requested_count = len(lines) * images_per_scene

    if requested_count > max_images:
        raise ValidationError(
            f"Too many images requested: {requested_count}. Max allowed: {max_images}"
        )

    prompts = [
        f"{line} [variant {variant_index}]"
        for line in lines
        for variant_index in range(1, images_per_scene + 1)
    ]
    image_count = 0
    image_manifest: list[dict] = []
    script_sha256 = calculate_file_sha256(script_path)

    def build_images(staging_dir: Path) -> None:
        nonlocal image_count
        for index, line in enumerate(prompts, start=1):
            prompt = line[:100]
            image_data = mock_image_gen(prompt)
            if not image_data or len(image_data) < MIN_IMAGE_SIZE_BYTES:
                raise GenerationError(f"Generated image {index} is invalid")
            image_name = f"image_{index:02}.png"
            atomic_write_bytes(staging_dir / image_name, image_data)
            image_manifest.append(
                {
                    "name": image_name,
                    "size_bytes": len(image_data),
                    "sha256": hashlib.sha256(image_data).hexdigest(),
                }
            )
            image_count += 1

        elapsed = time.time() - start
        metadata = {
            "schema_version": IMAGE_METADATA_SCHEMA_VERSION,
            "count": image_count,
            "scene_count": len(lines),
            "images_per_scene": images_per_scene,
            "requested_count": requested_count,
            "script_sha256": script_sha256,
            "files": image_manifest,
            "duration_sec": round(elapsed, 2),
            "mock": mock,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        atomic_write_json(staging_dir / "image.json", metadata)

    atomic_publish_directory(images_dir, build_images)
    elapsed = time.time() - start

    log(f"[OK] [IMG] Generated {image_count} images | Time={elapsed:.2f}s")

    return {
        "script_path": str(script_path),
        "images_dir": str(images_dir),
        "images_count": image_count,
        "image_meta_path": str(meta_path),
        "mock": mock,}
