from dataclasses import dataclass, field
from typing import Callable,Dict

from core.pipeline.registry.products import (
    DEFAULT_PRODUCT,
    SUPPORTED_PRODUCTS,
    supported_pipeline_products,
)
from core.production.content.fact_check import run as fact_check
from core.production.content.generate_outline import run as generate_outline
from core.production.content.generate_scenes import run as generate_scenes
from core.production.content.generate_scene_scripts import run as generate_scene_scripts
from core.production.content.assemble_script import run as assemble_script
from core.production.content.validate_topic import run as validate_topic
from core.production.content.validate_script import run as validate_script
from core.production.content.fact_check_script import run as fact_check_script

from core.production.assets.tts_generate import run as tts_generate
from core.production.assets.generate_images import run as generate_images

from core.production.products.video.generate_video import run as generate_video
from core.production.products.video.generate_shorts import run as generate_shorts
from core.production.products.video.generate_metadata import run as generate_metadata

from core.production.products.etsy.generate_markdown import run as generate_markdown
from core.production.products.etsy.generate_pdf import run as generate_pdf

"""
Step registry for pipeline.
This module defines logical step groups used by the pipeline engine.
.
"""

StepFn = Callable[..., Dict[str, str] | None]

@dataclass(frozen=True)
class StepDefinition:

    """
    Declarative pipeline step definition.
    name:  Unique step name used in logs and result tracking.
    fn: Callable step implementation. Must follow the standard step interface.
    produces: Artifact keys expected to be produced by this step.
    requires: Artifact keys required before this step can run.
    rules:
        - must return produced artifacts
        - must respect requires / produces
        - must be idempotent (safe to re-run)
    """

    name: str
    fn: StepFn
    produces: list[str] = field(default_factory=list)
    requires: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)



# Base content preparation steps
BASE_STEPS: list[StepDefinition] = [
    StepDefinition(
        name="validate_topic",
        fn=validate_topic,
        produces=[],
        requires=[],),
    StepDefinition(
        name="fact_check",
        fn=fact_check,
        produces=["facts_path"],
        requires=[],),
    StepDefinition(
        name="generate_outline",
        fn=generate_outline,
        produces=["outline_path"],
        requires=["facts_path"],
        depends_on=["fact_check"],),
    StepDefinition(
        name="generate_scenes",
        fn=generate_scenes,
        produces=["scenes_path"],
        requires=["outline_path", "facts_path"],
        depends_on=["generate_outline"],),
    StepDefinition(
        name="generate_scene_scripts",
        fn=generate_scene_scripts,
        produces=["scene_scripts_path"],
        requires=["outline_path", "scenes_path", "facts_path"],
        depends_on=["generate_scenes"],),
    StepDefinition(
        name="assemble_script",
        fn=assemble_script,
        produces=["script_path"],
        requires=["outline_path", "scene_scripts_path"],
        depends_on=["generate_scene_scripts"],),
    StepDefinition(
        name="validate_script",
        fn=validate_script,
        produces=["script_validation_path"],
        requires=["script_path"],
        depends_on=["assemble_script"],),
    StepDefinition(
        name="fact_check_script",
        fn=fact_check_script,
        produces=["claims_path", "script_fact_report_path"],
        requires=["script_path", "script_validation_path", "facts_path"],
        depends_on=["validate_script"],),]

# Shared asset generation steps
ASSET_STEPS: list[StepDefinition] = [
    StepDefinition(
        name="tts_generate",
        fn=tts_generate,
        produces=["audio_path", "audio_meta_path"],
        requires=["script_path", "script_validation_path"],
        depends_on=["validate_script"],),
    StepDefinition(
        name="generate_images",
        fn=generate_images,
        produces=["images_dir"],
        requires=["script_path", "script_validation_path"],
        depends_on=["validate_script"],),]

# Video product steps

VIDEO_STEPS: list[StepDefinition] = [
    StepDefinition(
        name="generate_video",
        fn=generate_video,
        produces=["video_path"],
        requires=["audio_path", "audio_meta_path", "images_dir"],
        depends_on=["tts_generate", "generate_images"],),
    StepDefinition(
        name="generate_shorts",
        fn=generate_shorts,
        produces=["shorts_dir"],
        requires=["video_path"],
        depends_on=["generate_video"],),
    StepDefinition(
        name="generate_metadata",
        fn=generate_metadata,
        produces=["metadata_path"],
        requires=["script_path", "video_path"],
        depends_on=["generate_video"],),]

# Etsy document product steps
ETSY_STEPS: list[StepDefinition] = [
    StepDefinition(
        name="generate_markdown",
        fn=generate_markdown,
        produces=["markdown_path"],
        requires=["script_path", "script_validation_path"],
        depends_on=["validate_script"],),
    StepDefinition(
        name="generate_pdf",
        fn=generate_pdf,
        produces=["pdf_path"],
        requires=["script_path", "script_validation_path", "markdown_path"],
        depends_on=["generate_markdown"],),]

def build_pipeline_steps(product: str):
    """
    Build step sequence depending on product type.
    """

    steps: list[StepDefinition] = []
    steps.extend(BASE_STEPS)

    if product == DEFAULT_PRODUCT:
        pass

    elif product == "video":
        steps.extend(ASSET_STEPS)
        steps.extend(VIDEO_STEPS)

    elif product == "etsy":
        steps.extend(ETSY_STEPS)

    elif product == "all":
        steps.extend(ASSET_STEPS)
        steps.extend(VIDEO_STEPS)
        steps.extend(ETSY_STEPS)

    else:
        raise ValueError(f"Unknown product type: {product}")

    # remove duplicates while preserving order
    seen = set()
    unique_steps = []

    for step in steps:
        if step.name not in seen:
            unique_steps.append(step)
            seen.add(step.name)

    return unique_steps


def pipeline_step_names(product: str = "all") -> tuple[str, ...]:
    return tuple(step.name for step in build_pipeline_steps(product))


def pipeline_producer_step_names(product: str = "all") -> tuple[str, ...]:
    return tuple(
        step.name
        for step in build_pipeline_steps(product)
        if step.produces
    )


def pipeline_artifact_keys(product: str = DEFAULT_PRODUCT) -> tuple[str, ...]:
    return tuple(
        artifact_key
        for step in build_pipeline_steps(product)
        for artifact_key in step.produces
    )
