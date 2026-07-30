from pathlib import Path
from typing import Any, Dict, List

from core.application.config.generation_config_loader import load_generation_config
from core.application.topic.validation import resolve_topic_path, validate_topic_id
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.topic_registry import get_topic
from core.pipeline.artifacts import (
    AUDIO_META_PATH,
    AUDIO_PATH,
    CLAIMS_PATH,
    FACTS_PATH,
    IMAGES_DIR,
    MARKDOWN_PATH,
    METADATA_PATH,
    OUTLINE_PATH,
    PDF_PATH,
    SCENE_SCRIPTS_PATH,
    SCENES_PATH,
    SCRIPT_FACT_REPORT_PATH,
    SCRIPT_PATH,
    SCRIPT_VALIDATION_PATH,
    SHORTS_DIR,
    SUBTITLES_PATH,
    VIDEO_PATH,
    artifact_path,
)
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.planning.plan import build_pipeline_plan
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.pipeline.registry.step_registry import build_pipeline_steps
from core.pipeline.result import read_pipeline_product
from core.production.content.text_generation import read_json
from core.production.content.script_fact_check.report_writer import (
    read_fact_report_summary,
)


def analyze_artifacts(topic_dir: Path) -> Dict[str, Any]:
    discovered = discover_artifacts(topic_dir)
    scenes = Path(discovered[SCENES_PATH]) if SCENES_PATH in discovered else topic_dir / artifact_path(SCENES_PATH)
    images = Path(discovered[IMAGES_DIR]) if IMAGES_DIR in discovered else topic_dir / artifact_path(IMAGES_DIR)

    return {
        "outline": OUTLINE_PATH in discovered,
        "scenes": SCENES_PATH in discovered,
        "scene_scripts": SCENE_SCRIPTS_PATH in discovered,
        "script": SCRIPT_PATH in discovered,
        "script_validation": SCRIPT_VALIDATION_PATH in discovered,
        "audio": AUDIO_PATH in discovered,
        "audio_meta": AUDIO_META_PATH in discovered,
        "images_count": count_image_files(images),
        "video": VIDEO_PATH in discovered,
        "subtitles": SUBTITLES_PATH in discovered,
        "shorts": SHORTS_DIR in discovered,
        "metadata": METADATA_PATH in discovered,
        "markdown": MARKDOWN_PATH in discovered,
        "pdf": PDF_PATH in discovered,
        "facts": FACTS_PATH in discovered,
        "scene_count": count_scenes(scenes),
        "claims": CLAIMS_PATH in discovered,
        "script_fact_report": SCRIPT_FACT_REPORT_PATH in discovered,
        "fact_check_summary": read_fact_report_summary(
            discovered.get(SCRIPT_FACT_REPORT_PATH)
        ),
    }


def build_steps(
    artifacts: Dict[str, Any],
    plan: Dict[str, Any] | None,
    product: str = DEFAULT_PRODUCT,
) -> List[Dict[str, Any]]:
    steps: List[Dict[str, Any]] = []
    available = _available_artifact_keys(artifacts)

    for definition in build_pipeline_steps(product):
        if not definition.produces:
            steps.append(step(definition.name, "done"))
            continue

        if definition.name == "generate_images" and plan:
            current = artifacts["images_count"]
            total = plan["total_images"]
            if current == 0:
                status = "missing"
            elif current < total:
                status = "partial"
            else:
                status = "done"
            steps.append(step(definition.name, status, current, total))
            continue

        if all(key in available for key in definition.produces):
            steps.append(step(definition.name, "done"))
            continue

        missing_requirements = [
            key for key in definition.requires if key not in available
        ]
        if missing_requirements:
            steps.append(
                step(
                    definition.name,
                    "blocked",
                    reason="requires " + ", ".join(missing_requirements),
                )
            )
            continue

        steps.append(step(definition.name, "missing"))

    return steps


def _available_artifact_keys(artifacts: Dict[str, Any]) -> set[str]:
    field_by_key = {
        FACTS_PATH: "facts",
        OUTLINE_PATH: "outline",
        SCENES_PATH: "scenes",
        SCENE_SCRIPTS_PATH: "scene_scripts",
        SCRIPT_PATH: "script",
        SCRIPT_VALIDATION_PATH: "script_validation",
        CLAIMS_PATH: "claims",
        SCRIPT_FACT_REPORT_PATH: "script_fact_report",
        AUDIO_PATH: "audio",
        AUDIO_META_PATH: "audio_meta",
        IMAGES_DIR: "images_count",
        VIDEO_PATH: "video",
        SUBTITLES_PATH: "subtitles",
        SHORTS_DIR: "shorts",
        METADATA_PATH: "metadata",
        MARKDOWN_PATH: "markdown",
        PDF_PATH: "pdf",
    }
    return {
        key
        for key, field in field_by_key.items()
        if bool(artifacts.get(field))
    }


def step(
    name: str,
    status: str,
    current: int = 0,
    total: int = 0,
    reason: str = "",
):
    return {
        "name": name,
        "status": status,
        "current": current,
        "total": total,
        "reason": reason,
    }


def count_scenes(scenes_path: Path) -> int:
    if not scenes_path.exists() or not scenes_path.is_file():
        return 0

    try:
        data = read_json(scenes_path)
    except Exception:
        return 0

    scenes = data.get("scenes")
    if not isinstance(scenes, list):
        return 0
    return len(scenes)


def count_image_files(images_dir: Path) -> int:
    if not images_dir.exists() or not images_dir.is_dir():
        return 0
    patterns = ("*.png", "*.jpg", "*.jpeg", "*.webp")
    return sum(
        1
        for pattern in patterns
        for image_path in images_dir.glob(pattern)
        if image_path.is_file() and image_path.stat().st_size > 0
    )


def build_health_report(
    topic: str,
    product: str | None = None,
) -> Dict[str, Any]:
    topic = validate_topic_id(topic)
    topic_dir = resolve_topic_path(OUTPUT_DIR, topic)

    if not topic_dir.exists():
        get_topic(topic)
        return {
            "stage": "init",
            "topic": topic,
        }

    artifacts = analyze_artifacts(topic_dir)
    product = product or read_pipeline_product(topic_dir)

    discovered = discover_artifacts(topic_dir)
    script_path = discovered.get(SCRIPT_PATH)

    plan = None
    if script_path:
        config = load_generation_config(resolve_topic_path(DATA_DIR, topic))
        plan = build_pipeline_plan(
            script_path,
            config,
            product=product,
            scene_count=artifacts["scene_count"] or None,
        )

    steps = build_steps(artifacts, plan, product)

    return {
        "product": product,
        "plan": plan,
        "artifacts": artifacts,
        "steps": steps,
    }


def print_health(topic: str, product: str | None = None) -> None:
    data = build_health_report(topic, product=product)

    if data.get("stage") == "init":
        log("Topic exists but is not generated yet")
        log("Run pipeline:")
        log(f"python -m cli.main run {topic}")
        return

    log(f"HEALTH REPORT | {topic}\n")
    log(f"Product: {data['product']}\n")

    plan = data["plan"]

    if plan:
        log("PLAN")
        log(f"Scenes from script parser: {plan['scene_count']}")
        if data["product"] in {"video", "all"}:
            log(f"Images: {plan['total_images']}")
        log(f"Est time: {plan['estimated_time_sec']}s\n")

    log("ARTIFACTS")
    a = data["artifacts"]

    log(f"{_mark(a['outline'])} outline.json")
    log(f"{_mark(a['scenes'])} scenes.json ({a['scene_count']} scenes)")
    log(f"{_mark(a['scene_scripts'])} scene_scripts.json")
    log(f"{_mark(a['script'])} script.txt")
    log(f"{_mark(a['script_validation'])} script_validation.json")
    if data["product"] in {"video", "all"}:
        log(f"{_mark(a['audio'])} audio.mp3")
        log(f"{_mark(a['audio_meta'])} audio.json")
        log(f"{_mark(bool(a['images_count']))} images ({a['images_count']})")
        log(f"{_mark(a['video'])} video.mp4")
        log(f"{_mark(a['subtitles'])} subtitles.srt")
        log(f"{_mark(a['shorts'])} shorts")
        log(f"{_mark(a['metadata'])} metadata.json")
    if data["product"] in {"etsy", "all"}:
        log(f"{_mark(a['markdown'])} script.md")
        log(f"{_mark(a['pdf'])} script.pdf")
    log(f"{_mark(a['facts'])} facts.yaml")
    log(f"{_mark(a['claims'])} claims.json")
    log(f"{_mark(a['script_fact_report'])} script_fact_report.json")
    if a["fact_check_summary"]:
        summary = a["fact_check_summary"]
        log(
            "Fact-check scope: "
            f"{summary['verification_scope']} | "
            f"internet={summary['internet_verification_performed']}"
        )

    log("STEPS")

    completed = 0

    for s in data["steps"]:
        name = s["name"]
        status = s["status"]

        if status == "done":
            log(f"OK {name}")
            completed += 1

        elif status == "partial":
            log(f"PARTIAL {name} ({s['current']}/{s['total']})")

        elif status == "blocked":
            log(f"BLOCKED {name} ({s['reason']})")

        else:
            log(f"MISSING {name}")

    total = len(data["steps"])

    log("\nPROGRESS")
    log(f"{completed}/{total} steps")

    log("\nNEXT ACTION")

    for s in data["steps"]:
        if s["status"] != "done":
            step_name = s["name"]
            log(f"Resume from: {step_name}")
            log(
                f"python -m cli.main run {topic} --product {data['product']} "
                f"--resume-from {step_name}"
            )
            break


def _mark(ok: bool) -> str:
    return "OK" if ok else "--"

