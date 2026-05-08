from pathlib import Path
from typing import Any, Dict, List

from core.application.config.generation_config_loader import load_generation_config
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.topic_registry import get_topic
from core.pipeline.planning.plan import build_pipeline_plan
from core.production.content.text_generation import read_json


def analyze_artifacts(topic_dir: Path) -> Dict[str, Any]:
    script = topic_dir / "script.txt"
    audio = topic_dir / "audio.mp3"
    images = topic_dir / "images"
    video = topic_dir / "video.mp4"
    metadata = topic_dir / "metadata.json"
    facts = topic_dir / "facts.yaml"
    outline = topic_dir / "outline.json"
    scenes = topic_dir / "scenes.json"
    scene_scripts = topic_dir / "scene_scripts.json"
    script_validation = topic_dir / "script_validation.json"
    claims = topic_dir / "claims.json"
    script_fact_report = topic_dir / "script_fact_report.json"

    return {
        "outline": outline.exists(),
        "scenes": scenes.exists(),
        "scene_scripts": scene_scripts.exists(),
        "script": script.exists(),
        "script_validation": script_validation.exists(),
        "audio": audio.exists(),
        "images_count": count_image_files(images),
        "video": video.exists(),
        "metadata": metadata.exists(),
        "facts": facts.exists(),
        "scene_count": count_scenes(scenes),
        "claims": claims.exists(),
        "script_fact_report": script_fact_report.exists(),
    }


def build_steps(
    artifacts: Dict[str, Any],
    plan: Dict[str, Any] | None,
) -> List[Dict[str, Any]]:
    steps: List[Dict[str, Any]] = []

    steps.append(step("validate_topic", "done"))
    steps.append(step("fact_check", "done" if artifacts["facts"] else "missing"))

    steps.append(step("generate_outline", "done" if artifacts["outline"] else "missing"))
    if not artifacts["outline"]:
        steps.append(step("generate_scenes", "blocked", reason="requires outline"))
    else:
        steps.append(step("generate_scenes", "done" if artifacts["scenes"] else "missing"))

    if not artifacts["scenes"]:
        steps.append(
            step("generate_scene_scripts", "blocked", reason="requires scenes")
        )
    else:
        steps.append(
            step(
                "generate_scene_scripts",
                "done" if artifacts["scene_scripts"] else "missing",
            )
        )

    if not artifacts["scene_scripts"]:
        steps.append(step("assemble_script", "blocked", reason="requires scene scripts"))
    else:
        steps.append(step("assemble_script", "done" if artifacts["script"] else "missing"))

    if not artifacts["script"]:
        steps.append(step("validate_script", "blocked", reason="requires script"))
    else:
        steps.append(
            step(
                "validate_script",
                "done" if artifacts["script_validation"] else "missing",
            )
        )

    if not artifacts["script"]:
        steps.append(step("fact_check_script", "blocked", reason="requires script"))
    elif not artifacts["script_validation"]:
        steps.append(
            step("fact_check_script", "blocked", reason="requires script validation")
        )
    elif not artifacts["facts"]:
        steps.append(step("fact_check_script", "blocked", reason="requires facts"))
    else:
        report_done = artifacts["claims"] and artifacts["script_fact_report"]
        steps.append(step("fact_check_script", "done" if report_done else "missing"))

    steps.append(step("tts_generate", "done" if artifacts["audio"] else "missing"))

    if plan:
        total = plan["total_images"]
        current = artifacts["images_count"]
        if current == 0:
            status = "missing"
        elif current < total:
            status = "partial"
        else:
            status = "done"
        steps.append(step("generate_images", status, current, total))
    else:
        steps.append(step("generate_images", "missing"))

    video_ok = artifacts["video"]
    steps.append(step("generate_video", "done" if video_ok else "missing"))

    if not video_ok:
        steps.append(step("generate_shorts", "blocked", reason="requires video"))
    else:
        steps.append(step("generate_shorts", "done"))

    steps.append(step("generate_metadata", "done" if artifacts["metadata"] else "missing"))

    return steps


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
    return sum(len(list(images_dir.glob(pattern))) for pattern in patterns)


def build_health_report(topic: str) -> Dict[str, Any]:
    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        try:
            get_topic(topic)
            return {
                "stage": "init",
                "topic": topic,
            }
        except Exception:
            return {"error": f"Topic not found: {topic}"}

    artifacts = analyze_artifacts(topic_dir)

    script_path = topic_dir / "script.txt"

    plan = None
    if script_path.exists():
        config = load_generation_config(topic_dir)
        plan = build_pipeline_plan(script_path, config)

    steps = build_steps(artifacts, plan)

    return {
        "plan": plan,
        "artifacts": artifacts,
        "steps": steps,
    }


def print_health(topic: str) -> None:
    data = build_health_report(topic)

    if data.get("stage") == "init":
        log("Topic exists but is not generated yet")
        log("Run pipeline:")
        log(f"python -m cli.main run {topic}")
        return

    if "error" in data:
        log(f"ERROR: {data['error']}")
        return

    log(f"HEALTH REPORT | {topic}\n")

    plan = data["plan"]

    if plan:
        log("PLAN")
        log(f"Scenes from script parser: {plan['scene_count']}")
        log(f"Images: {plan['total_images']}")
        log(f"Est time: {plan['estimated_time_sec']}s\n")

    log("ARTIFACTS")
    a = data["artifacts"]

    log(f"{_mark(a['outline'])} outline.json")
    log(f"{_mark(a['scenes'])} scenes.json ({a['scene_count']} scenes)")
    log(f"{_mark(a['scene_scripts'])} scene_scripts.json")
    log(f"{_mark(a['script'])} script.txt")
    log(f"{_mark(a['script_validation'])} script_validation.json")
    log(f"{_mark(a['audio'])} audio.mp3")
    log(f"{_mark(bool(a['images_count']))} images ({a['images_count']})")
    log(f"{_mark(a['video'])} video.mp4\n")
    log(f"{_mark(a['metadata'])} metadata.json")
    log(f"{_mark(a['facts'])} facts.yaml")
    log(f"{_mark(a['claims'])} claims.json")
    log(f"{_mark(a['script_fact_report'])} script_fact_report.json")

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
            log(f"python -m cli.main run {topic} --resume-from {step_name}")
            break


def _mark(ok: bool) -> str:
    return "OK" if ok else "--"
