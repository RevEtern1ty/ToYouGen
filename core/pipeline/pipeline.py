import inspect
from pathlib import Path

from core.application.pipeline_operation.auto_resume import resolve_auto_resume_step
from core.infrastructure.logging.logger import log
from exceptions.base import ToYouGenError
from exceptions.validation import ValidationError

from time import time
from core.infrastructure.storage.paths import OUTPUT_DIR,DATA_DIR

from core.infrastructure.storage.topic_registry import update_status
from core.pipeline.result import StepResult, PipelineResult
from core.pipeline.registry.step_registry import StepDefinition,build_pipeline_steps
from core.pipeline.planning.plan import build_pipeline_plan
from core.application.config.generation_config_loader import load_generation_config
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.artifacts.validation import validate_artifact
from core.application.common.retry import retry_call
from core.application.common.timeout import run_with_timeout
from core.infrastructure.storage.lock_store import is_step_locked,is_topic_locked


def validate_step_requirements(step: StepDefinition, result: PipelineResult) -> None:
    """
    Ensure all required artifacts for a step are present before execution.
    """
    missing = [key for key in step.requires if key not in result.artifacts]

    if missing:
        raise ValidationError(
            f"Step '{step.name}' missing required artifacts: {missing}")

def validate_step_outputs(step: StepDefinition, artifacts: dict) -> None:
    """
    Ensure that step produced all declared artifacts.
    """

    missing_outputs = [
        key for key in step.produces
        if key not in artifacts]

    if missing_outputs:
        raise ValidationError(
            f"Step '{step.name}' did not produce expected artifacts: {missing_outputs}")

    for key in step.produces:
        value = artifacts.get(key)
        if isinstance(value, (str, Path)):
            validate_artifact(key, value)

def select_steps(steps: list[StepDefinition],resume_from: str | None,) -> list[StepDefinition]:
    """
    Select step subset for resume mode.
    """
    if not resume_from:
        return steps

    step_names = [step.name for step in steps]

    if resume_from not in step_names:
        raise ValidationError(
            f"Unknown resume step '{resume_from}'. Allowed: {step_names}"
        )

    start_index = step_names.index(resume_from)
    return steps[start_index:]


def should_skip_step(step: StepDefinition, result: PipelineResult) -> bool:
    """
    Decide whether a step can be skipped.

    A step is skipped only if:
    - it declares produced artifacts
    - all declared produced artifacts already exist in the pipeline artifact store
    - none of its direct dependencies were rebuilt in this run
    """
    if not step.produces:
        return False

    rebuilt_dependencies = {
        item.name
        for item in result.steps
        if item.success and item.message == "done"
    }

    if any(dependency in rebuilt_dependencies for dependency in step.depends_on):
        return False

    for key in step.produces:
        value = result.artifacts.get(key)

        if value is None:
            return False

        if isinstance(value, (str, Path)):
            path = Path(value)

            try:
                validate_artifact(key, path)
            except Exception:
                result.artifacts.pop(key, None)
                return False

    return True

def call_step(step: StepDefinition,*,topic: str,
              mock: bool,result: PipelineResult,) -> dict[str, str] | dict:
    signature = inspect.signature(step.fn)

    kwargs = {}

    if "topic" in signature.parameters:
        kwargs["topic"] = topic

    if "artifacts" in signature.parameters:
        kwargs["artifacts"] = result.artifacts

    if "mock" in signature.parameters:
        kwargs["mock"] = mock

    if "context" in signature.parameters:
        kwargs["context"] = result.context

    return step.fn(**kwargs) or {}



def run_step(step: StepDefinition,*,topic: str,
              mock: bool,fail_fast: bool,result: PipelineResult,) -> None:

    """
    Execute one pipeline step and capture result metadata.
    """

    name = step.name
    start = time()

    if is_step_locked(topic, step.name):
        log(f"[LOCKED] {step.name} | step is locked")

        try:
            locked_artifacts = {}
            for key in step.produces:
                value = result.artifacts.get(key)
                if value is None:
                    raise ValidationError(
                        f"Locked step '{step.name}' is missing output: {key}"
                    )
                if isinstance(value, (str, Path)):
                    validate_artifact(key, value)
                locked_artifacts[key] = value

            result.add(
                StepResult(
                    name=name,
                    success=True,
                    duration_sec=0.0,
                    message="locked",
                    artifacts=locked_artifacts,))
        except ValidationError as exc:
            log(f"LOCKED STEP INCOMPLETE | {step.name} | {exc}")
            result.add(
                StepResult(
                    name=name,
                    success=False,
                    duration_sec=0.0,
                    message="locked outputs incomplete",
                    error=str(exc),
                    artifacts={},))
            if fail_fast:
                raise
        return

    if should_skip_step(step, result):
        log(f"[SKIP] {step.name} | artifacts already exist")

        result.add(
            StepResult(
                name=name,
                success=True,
                duration_sec=0.0,
                message="skipped",
                artifacts={key: result.artifacts[key] for key in step.produces if key in result.artifacts}, ))
        return

    validate_step_requirements(step, result)

    config = result.get_context("config")

    retry_count = 3
    timeout_sec = 120

    if config:
        retry_count = config.pipeline.retry_count
        timeout_sec = config.pipeline.step_timeout_sec

    try:
        artifacts = retry_call(
            lambda: run_with_timeout(
                lambda: call_step(
                    step,
                    topic=topic,
                    mock=mock,
                    result=result,),
                timeout_sec=timeout_sec,),
            retries= retry_count,
            step_name=step.name,)

        validate_step_outputs(step, artifacts)

        produced_artifacts = {
            key: artifacts[key]
            for key in step.produces
            if key in artifacts}

        duration = time() - start

        result.add(
            StepResult(
                name=name,
                success=True,
                duration_sec=duration,
                message="done",
                artifacts=produced_artifacts,))

        result.merge_artifacts(produced_artifacts)

        log(f"✅ Step OK | {step.name} | {duration:.2f}s")

    except ToYouGenError as e:
        duration = time() - start
        result.add(
            StepResult(
                name=name,
                success=False,
                duration_sec=duration,
                error=str(e),
                message="controlled error",))
        log(f"❌ Step FAIL | {name} | {duration:.2f}s | {e}")
        if fail_fast:
            raise

    except Exception as e:
        duration = time() - start
        result.add(
            StepResult(
                name=name,
                success=False,
                duration_sec=duration,
                error=str(e),
                message="unexpected error",))
        log(f"💥 Step CRASH | {name} | {duration:.2f}s | {e}")
        if fail_fast:
            raise



def run(topic: str, mock: bool = False, *, fail_fast: bool = True,
        product: str = "video",dry_run: bool = False,resume_from: str | None = None,) -> PipelineResult:
    """
    Main orchestration pipeline.
    Executes all generation steps in correct order.
    """
    mode = "MOCK" if mock else "REAL"
    pr = PipelineResult(topic=topic, mode=mode)
    pr.artifacts = {}

    log(f"🚀 Pipeline started | Topic={topic} | Product={product} | Mock={mock}")

    data_topic_dir = DATA_DIR / topic
    topic_dir = OUTPUT_DIR / topic

    if is_topic_locked(topic):
        log(f"🔒 TOPIC LOCKED | {topic} | pipeline execution skipped")
        return pr

    config = load_generation_config(data_topic_dir)
    pr.set_context("config", config)

    log("⚙ Config loaded")
    log(f"   Retry count: {config.pipeline.retry_count}")
    log(f"   Step timeout: {config.pipeline.step_timeout_sec}s")
    log(f"   Images per scene: {config.images.images_per_scene}")
    log(f"   Image workers: {config.images.workers}")


    if not dry_run:
        update_status(topic, "processing")

    discovered_artifacts = discover_artifacts(topic_dir)
    pr.merge_artifacts(discovered_artifacts)

    # Remove invalid artifacts from artifact store.
    # Only existing files/directories stay in result.artifacts.
    cleaned = {}

    for key, value in pr.artifacts.items():
        if isinstance(value, (str, Path)) and Path(value).exists():
            cleaned[key] = value

    pr.artifacts = cleaned

    if pr.artifacts:
        log(f"📦 Discovered artifacts | {list(discovered_artifacts.keys())}")

    script_path = pr.artifacts.get("script_path")

    if script_path:
        config = load_generation_config(topic_dir)
        pr.set_context("config", config)

        plan = build_pipeline_plan(script_path, config)
        pr.set_context("pipeline_plan", plan)

        log("📊 Pipeline plan")
        log(f"Scenes: {plan['scene_count']}")
        log(f"Images: {plan['total_images']}")
        log(f"Est time: {plan['estimated_time_sec']}s")

    if resume_from == "auto":
        auto_step = resolve_auto_resume_step(topic)

        if auto_step:
            log(f"🤖 AUTO RESUME → {auto_step}")
            resume_from = auto_step
        else:
            log("✅ Nothing to resume")
            return pr

    steps = build_pipeline_steps(product)
    steps = select_steps(steps, resume_from)

    if resume_from:
        log(f"🔁 Resume from step | {resume_from}")

    if dry_run:
        log("🧪 DRY RUN - no execution")

        plan = pr.get_context("pipeline_plan")

        if plan:
            log(f"Scenes: {plan['scene_count']}")
            log(f"Images: {plan['total_images']}")
            log(f"Estimated time: {plan['estimated_time_sec']}s")
        else:
            log("⚠ No pipeline plan available yet. Run assemble_script first or provide script.txt.")

        return pr

    for step in steps:
        log(f"▶ Starting step: {step.name}")
        run_step(
            step,
            topic=topic,
            mock=mock,
            fail_fast=fail_fast,
            result=pr,)

    pr.finished_at = time()

    result_path = pr.save(OUTPUT_DIR / topic)
    log(f"📦 Pipeline result saved | Path={result_path}")

    if pr.is_success():
        update_status(topic, "done")
    else:
        update_status(topic, "error")

    log(f"✅ Pipeline finished | Success={pr.is_success()} | Total={pr.total_duration_sec():.2f}s")
    for line in pr.summary_lines():
        log(f"📌 {line}")

    return pr

