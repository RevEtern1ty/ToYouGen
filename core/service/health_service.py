from pathlib import Path
from core.storage.paths import OUTPUT_DIR
from core.pipeline.plan import build_pipeline_plan
from core.config.config import load_generation_config
from core.utils.script_parser import extract_scenes
from core.utils.logger import log

def analyze_artifacts(topic_dir: Path):
    data = {}

    script = topic_dir / "script.txt"
    audio = topic_dir / "audio.mp3"
    images = topic_dir / "images"
    video = topic_dir / "video.mp4"

    data["script"] = script.exists()
    data["audio"] = audio.exists()

    if images.exists():
        count = len(list(images.glob("*")))
        data["images"] = count
    else:
        data["images"] = 0

    data["video"] = video.exists()

    return data

def build_health_report(topic: str):
    topic_dir = OUTPUT_DIR / topic

    if not topic_dir.exists():
        return {"error": "Topic output not found"}

    artifacts = analyze_artifacts(topic_dir)

    script_path = topic_dir / "script.txt"

    plan = None
    if script_path.exists():
        config = load_generation_config(topic_dir)
        plan = build_pipeline_plan(script_path, config)

    steps = []

    # TEXT
    steps.append(("generate_text", artifacts["script"]))

    # TTS
    steps.append(("tts_generate", artifacts["audio"]))

    # IMAGES
    if plan:
        total = plan["total_images"]
        current = artifacts["images"]
        steps.append(("generate_images", current == total, current, total))
    else:
        steps.append(("generate_images", False))

    # VIDEO
    steps.append(("generate_video", artifacts["video"]))

    # SHORTS
    if not artifacts["video"]:
        steps.append(("generate_shorts", False, "blocked"))
    else:
        steps.append(("generate_shorts", True))

    return {
        "plan": plan,
        "artifacts": artifacts,
        "steps": steps,
    }


def print_health(topic: str) -> None:
    data = build_health_report(topic)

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

    log("📦 ARTIFACTS")
    a = data["artifacts"]
    log(f"{'✔' if a['script'] else '✖'} script.txt")
    log(f"{'✔' if a['audio'] else '✖'} audio.mp3")
    log(f"{'✔' if a['images'] else '✖'} images ({a['images']})")
    log(f"{'✔' if a['video'] else '✖'} video.mp4\n")

    log("⚙ STEPS")

    completed = 0

    for step in data["steps"]:
        if len(step) == 2:
            name, ok = step
            log(f"{'✔' if ok else '✖'} {name}")
            if ok:
                completed += 1

        elif len(step) == 4:
            name, ok, cur, total = step
            log(f"{'✔' if ok else '✖'} {name} ({cur}/{total})")
            if ok:
                completed += 1

        elif len(step) == 3:
            name, ok, reason = step
            log(f"✖ {name} ({reason})")

    total = len(data["steps"])

    log("\n📉 PROGRESS")
    log(f"{completed}/{total} steps")

    log("\n👉 NEXT ACTION")

    for step in data["steps"]:
        if not step[1]:
            log(f"Resume from: {step[0]}")
            log(f"python -m cli.main run {topic} --resume-from {step[0]}")
            break