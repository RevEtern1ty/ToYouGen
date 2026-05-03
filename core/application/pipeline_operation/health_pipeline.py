from pathlib import Path
from typing import Dict, Any, List

from core.infrastructure.storage.paths import OUTPUT_DIR
from core.pipeline.planning.plan import build_pipeline_plan
from core.application.config.generation_config_loader import load_generation_config
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import get_topic

def analyze_artifacts(topic_dir: Path) -> Dict[str, Any]:
    script = topic_dir / "script.txt"
    audio = topic_dir / "audio.mp3"
    images = topic_dir / "images"
    video = topic_dir / "video.mp4"
    metadata = topic_dir / "metadata.json"
    facts = topic_dir / "facts.yaml"
    claims = topic_dir / "claims.json"
    script_fact_report = topic_dir / "script_fact_report.json"

    return {
        "script": script.exists(),
        "audio": audio.exists(),
        "images_count": len(list(images.glob("*"))) if images.exists() else 0,
        "video": video.exists(),
        "metadata": metadata.exists(),
        "facts": facts.exists(),
        "claims": claims.exists(),
        "script_fact_report": script_fact_report.exists(),}

def build_steps(artifacts: Dict[str, Any], plan: Dict[str, Any] | None) -> List[Dict[str, Any]]:
    steps: List[Dict[str, Any]] = []

    # VALIDATION
    steps.append(step("validate_topic", "done"))
    # FACTS
    steps.append(step("fact_check", "done" if artifacts["facts"] else "missing"))
    # TEXT
    steps.append(step("generate_text", "done" if artifacts["script"] else "missing"))
    # SCRIPT FACT COVERAGE
    if not artifacts["script"]:
        steps.append(step("fact_check_script", "blocked", reason="requires script"))
    elif not artifacts["facts"]:
        steps.append(step("fact_check_script", "blocked", reason="requires facts"))
    else:
        report_done = artifacts["claims"] and artifacts["script_fact_report"]
        steps.append(step("fact_check_script", "done" if report_done else "missing"))
    # AUDIO
    steps.append(step("tts_generate", "done" if artifacts["audio"] else "missing"))

    # IMAGES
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

    # VIDEO
    video_ok = artifacts["video"]
    steps.append(step("generate_video", "done" if video_ok else "missing"))

    # SHORTS
    if not video_ok:
        steps.append(step("generate_shorts", "blocked", reason="requires video"))
    else:
        steps.append(step("generate_shorts", "done"))

    # METADATA
    steps.append(step("generate_metadata", "done" if artifacts["metadata"] else "missing"))

    return steps

def step(name: str, status: str, current: int = 0, total: int = 0, reason: str = ""):
    return {
        "name": name,
        "status": status,
        "current": current,
        "total": total,
        "reason": reason,}

def build_health_report(topic: str) -> Dict[str, Any]:
    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        try:
            get_topic(topic)
            return {
                "stage": "init",
                "topic": topic,}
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
        "steps": steps,}


def print_health(topic: str) -> None:
    data = build_health_report(topic)

    if data.get("stage") == "init":
        log("🟡 Topic exists but not generated yet")
        log("👉 Run pipeline:")
        log(f"python -m cli.main run {topic}")
        return

    if "error" in data:
        log(f"❌ {data['error']}")
        return

    log(f"🩺 HEALTH REPORT | {topic}\n")

    plan = data["plan"]

    if plan:
        log("📊 PLAN")
        log(f"Scenes: {plan['scene_count']}")
        log(f"Images: {plan['total_images']}")
        log(f"Est time: {plan['estimated_time_sec']}s\n")

    # ARTIFACTS
    log("📦 ARTIFACTS")
    a = data["artifacts"]

    log(f"{'✔' if a['script'] else '✖'} script.txt")
    log(f"{'✔' if a['audio'] else '✖'} audio.mp3")
    log(f"{'✔' if a['images_count'] else '✖'} images ({a['images_count']})")
    log(f"{'✔' if a['video'] else '✖'} video.mp4\n")
    log(f"{'✔' if a['metadata'] else '✖'} metadata.json")
    log(f"{'✔' if a['facts'] else '✖'} facts.yaml")
    log(f"{'✔' if a['claims'] else '✖'} claims.json")
    log(f"{'✔' if a['script_fact_report'] else '✖'} script_fact_report.json")

    # STEPS
    log("⚙ STEPS")

    completed = 0

    for s in data["steps"]:
        name = s["name"]
        status = s["status"]

        if status == "done":
            log(f"✔ {name}")
            completed += 1

        elif status == "partial":
            log(f"✖ {name} ({s['current']}/{s['total']})")

        elif status == "blocked":
            log(f"✖ {name} (blocked: {s['reason']})")

        else:
            log(f"✖ {name}")

    total = len(data["steps"])

    log("\n📉 PROGRESS")
    log(f"{completed}/{total} steps")

    # NEXT ACTION
    log("\n👉 NEXT ACTION")

    for s in data["steps"]:
        if s["status"] != "done":
            step_name = s["name"]
            log(f"Resume from: {step_name}")
            log(f"python -m cli.main run {topic} --resume-from {step_name}")
            break
