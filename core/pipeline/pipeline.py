"""Execute the selected step range and verify each input and output."""

import inspect
from pathlib import Path
from uuid import uuid4

from core.application.pipeline_operation.auto_resume import resolve_auto_resume_step
from core.application.topic.lifecycle import validate_topic_lifecycle
from core.application.topic.validation import validate_topic_id
from core.infrastructure.logging.logger import log
from exceptions.base import ToYouGenError
from exceptions.validation import ValidationError

from time import time
from core.infrastructure.storage.paths import OUTPUT_DIR,DATA_DIR

from core.infrastructure.storage.topic_registry import update_status
from core.pipeline.result import StepResult, PipelineResult
from core.pipeline.registry.step_registry import StepDefinition,build_pipeline_steps
from core.pipeline.registry.products import DEFAULT_PRODUCT
from core.pipeline.planning.plan import (
    build_pipeline_plan,
    read_structured_scene_count,
)
from core.pipeline.provenance import (
    build_execution_provenance,
    read_execution_fingerprint,
)
from core.pipeline.readiness import validate_pipeline_readiness
from core.application.config.generation_config_loader import load_generation_config
from core.pipeline.artifacts.artifact_discovery import discover_artifacts
from core.pipeline.artifacts.validation import validate_artifact
from core.application.common.retry import retry_call
from core.application.common.timeout import StepTimeout, run_with_timeout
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

def select_steps(
    steps: list[StepDefinition],
    resume_from: str | None,
    until_step: str | None = None,
) -> list[StepDefinition]:
    """
    Select step subset for resume mode.
    """
    step_names = [step.name for step in steps]
    if until_step is not None and until_step not in step_names:
        raise ValidationError(
            f"Unknown until step '{until_step}'. Allowed: {step_names}"
        )
    start_index = 0
    if not resume_from:
        selected = steps
    else:
        if resume_from not in step_names:
            raise ValidationError(
                f"Unknown resume step '{resume_from}'. Allowed: {step_names}"
            )
        start_index = step_names.index(resume_from)
        selected = steps[start_index:]

    if until_step is None:
        return selected
    end_index = step_names.index(until_step)
    if end_index < start_index:
        raise ValidationError(
            f"until step '{until_step}' is before resume step '{resume_from}'"
        )
    return steps[start_index : end_index + 1]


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

    config = result.get_context("config")

    retry_count = 3
    timeout_sec = 120

    if config:
        retry_count = config.pipeline.retry_count
        timeout_sec = config.pipeline.step_timeout_sec

    try:
        validate_step_requirements(step, result)

        artifacts = retry_call(
            lambda: run_with_timeout(
                lambda: call_step(
                    step,
                    topic=topic,
                    mock=mock,
                    result=result,),
                timeout_sec=timeout_sec,),
            retries= retry_count,
            step_name=step.name,
            should_retry=is_retryable_step_error,)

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

        log(f"[OK] Step OK | {step.name} | {duration:.2f}s")

    except StepTimeout as e:
        duration = time() - start
        result.add(
            StepResult(
                name=name,
                success=False,
                duration_sec=duration,
                error=str(e),
                message="step timeout",
            )
        )
        log(f"Step TIMEOUT | {name} | {duration:.2f}s | {e}")
        raise

    except ToYouGenError as e:
        duration = time() - start
        result.add(
            StepResult(
                name=name,
                success=False,
                duration_sec=duration,
                error=str(e),
                message="controlled error",))
        log(f"[ERROR] Step FAIL | {name} | {duration:.2f}s | {e}")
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
        log(f"[CRASH] Step CRASH | {name} | {duration:.2f}s | {e}")
        if fail_fast:
            raise



def finalize_pipeline_result(topic: str, result: PipelineResult) -> PipelineResult:
    result.finished_at = time()
    result.outcome = "succeeded" if all(step.success for step in result.steps) else "failed"

    result_path = result.save(OUTPUT_DIR / topic)
    log(f"[ARTIFACT] Pipeline result saved | Path={result_path}")

    if result.is_success():
        update_status(topic, "done")
    else:
        update_status(topic, "error")

    log(
        f"[OK] Pipeline finished | Success={result.is_success()} | "
        f"Total={result.total_duration_sec():.2f}s"
    )
    for line in result.summary_lines():
        log(f"[TOPIC] {line}")

    return result


def is_retryable_step_error(error: Exception) -> bool:
    """Retry transport failures, but never overlap a soft-timed-out step."""
    current: BaseException | None = error
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, (ConnectionError, TimeoutError)):
            return True
        current = current.__cause__ or current.__context__
    return False


def run(topic: str, mock: bool = False, *, fail_fast: bool | None = None,
        product: str = DEFAULT_PRODUCT,dry_run: bool = False, resume_from: str | None = None, until_step: str | None = None,) -> PipelineResult:
    """
    Main orchestration pipeline.
    Executes all generation steps in correct order.
    """
    topic = validate_topic_id(topic)
    mode = "MOCK" if mock else "REAL"
    steps = build_pipeline_steps(product)
    pr = PipelineResult(topic=topic, mode=mode, product=product)
    pr.artifacts = {}
    pr.set_context("generation_run_id", f"run_{uuid4().hex}")

    log(f"[RUN] Pipeline started | Topic={topic} | Product={product} | Mock={mock}")

    data_topic_dir = DATA_DIR / topic
    topic_dir = OUTPUT_DIR / topic

    if is_topic_locked(topic):
        log(f"[LOCKED] TOPIC | {topic} | pipeline execution skipped")
        pr.outcome = "topic_locked"
        return pr

    config = load_generation_config(data_topic_dir)
    pr.set_context("config", config)

    execution_profile = validate_pipeline_readiness(
        config,
        mock=mock,
        product=product,
    )
    pr.text_provider = execution_profile.text_provider
    pr.fail_fast = config.pipeline.fail_fast if fail_fast is None else fail_fast
    pr.topic_status_at_start = validate_topic_lifecycle(
        topic,
        mock=mock,
        dry_run=dry_run,
        resume_from=resume_from,
    )
    pr.provenance = build_execution_provenance(
        data_topic_dir,
        config,
        mode=mode,
        product=product,
        text_provider=pr.text_provider,
    )

    log("[CONFIG] Config loaded")
    log(f"   Text provider: {pr.text_provider}")
    for notice in execution_profile.deprecation_notices:
        log(f"[WARN] {notice['message']}")
    if pr.topic_status_at_start:
        log(f"   Topic status at start: {pr.topic_status_at_start}")
    log(f"   Fail fast: {pr.fail_fast}")
    log(f"   Retry count: {config.pipeline.retry_count}")
    log(f"   Step timeout: {config.pipeline.step_timeout_sec}s")
    log(f"   Images per scene: {config.images.images_per_scene}")
    log(f"   Image workers: {config.images.workers}")


    discovered_artifacts = discover_artifacts(topic_dir)
    previous_fingerprint = read_execution_fingerprint(topic_dir)
    current_fingerprint = pr.provenance["fingerprint"]
    provenance_matches = previous_fingerprint == current_fingerprint

    if dry_run:
        pr.merge_artifacts(discovered_artifacts)
    elif discovered_artifacts and not provenance_matches:
        log(
            "Artifact provenance is missing or stale; "
            "existing outputs will be rebuilt"
        )
        if resume_from is not None:
            log(f"Ignoring stale resume request: {resume_from}")
            resume_from = None
    else:
        pr.merge_artifacts(discovered_artifacts)

    # Remove invalid artifacts from artifact store.
    # Only complete files/directories stay in result.artifacts.
    cleaned = {}

    for key, value in pr.artifacts.items():
        if isinstance(value, (str, Path)):
            try:
                validate_artifact(key, value)
            except Exception:
                continue
            cleaned[key] = value

    pr.artifacts = cleaned

    if pr.artifacts:
        log(f"[ARTIFACT] Discovered artifacts | {list(discovered_artifacts.keys())}")

    script_path = pr.artifacts.get("script_path")

    if script_path:
        plan = build_pipeline_plan(
            script_path,
            config,
            product=product,
            scene_count=read_structured_scene_count(
                pr.artifacts.get("scenes_path", "")
            ),
        )
        pr.set_context("pipeline_plan", plan)

        log("[PLAN] Pipeline plan")
        log(f"Scenes: {plan['scene_count']}")
        if product in {"video", "all"}:
            log(f"Images: {plan['total_images']}")
        log(f"Est time: {plan['estimated_time_sec']}s")

    if resume_from == "auto":
        auto_step = resolve_auto_resume_step(topic, product=product)

        if auto_step:
            log(f"[AUTO] AUTO RESUME -> {auto_step}")
            resume_from = auto_step
        else:
            log("[OK] Nothing to resume")
            pr.outcome = "nothing_to_resume"
            return pr

    steps = select_steps(steps, resume_from, until_step)
    if until_step:
        log(f"[PLAN] Stop after step | {until_step}")

    if resume_from:
        log(f"[RESUME] Resume from step | {resume_from}")

    if dry_run:
        log("[DRY-RUN] No execution")
        pr.outcome = "dry_run"

        plan = pr.get_context("pipeline_plan")

        if plan:
            log(f"Scenes: {plan['scene_count']}")
            if product in {"video", "all"}:
                log(f"Images: {plan['total_images']}")
            log(f"Estimated time: {plan['estimated_time_sec']}s")
        else:
            log("[WARN] No pipeline plan available yet. Run assemble_script first or provide script.txt.")

        return pr

    update_status(topic, "processing")

    try:
        for step in steps:
            log(f"[RUN] Starting step: {step.name}")
            run_step(
                step,
                topic=topic,
                mock=mock,
                fail_fast=pr.fail_fast,
                result=pr,)
    except Exception:
        finalize_pipeline_result(topic, pr)
        raise

    return finalize_pipeline_result(topic, pr)

