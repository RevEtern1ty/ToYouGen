"""Start an isolated local workspace with one editable, key-free example."""

from __future__ import annotations

import argparse
import errno
import os
from pathlib import Path
import sys

from exceptions.validation import ValidationError


TOPIC_ID = "bicycle_hub"
TITLE = "How a bicycle hub works"
BRIEF = (
    "Imagine one full revolution: a dot on the rim travels 360 degrees around "
    "the hub while the axle stays fixed in the fork.\n"
    "Next, look inside the hub: bearings let the shell rotate around the "
    "axle and the spokes connect that shell to the rim.\n"
    "Finally, follow the dot on the rim: after one full revolution it returns "
    "to its starting point while the axle stays fixed in the fork."
)


def prepare_demo() -> None:
    # Storage paths are resolved at import time, after main selects the demo root.
    from core.application.operator import ReleaseService
    from core.application.production import ProductionCommand, ProductionCommandService
    from core.application.projects.project_service import ProjectService
    from core.application.sources import SourceService
    from core.infrastructure.storage.paths import TOPICS_FILE

    release = ReleaseService()
    if release.inspect()["status"] == "MIGRATION_REQUIRED":
        release.migrate()

    # An existing registry belongs to the visitor, even after deleting the sample.
    if TOPICS_FILE.exists():
        return
    ProjectService().create_project(
        topic_id=TOPIC_ID,
        title=TITLE,
        language="English",
        target_duration_sec=45,
        context=BRIEF,
    )
    SourceService().add_paste(
        TOPIC_ID,
        title="Bicycle hub example notes",
        content=BRIEF,
        notes="Illustrative demo material. Verify against independent sources before publishing.",
    )
    job = ProductionCommandService().execute(
        ProductionCommand(
            name="generation.regenerate_outline",
            topic_id=TOPIC_ID,
            payload={"mock": True, "execute": True},
        )
    ).payload
    if job["status"] != "SUCCEEDED":
        raise ValidationError(
            "The sample project was created. Open Write and generate the outline again."
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Print the local URL only.")
    parser.add_argument("--port", type=int, default=8766, help="Local port, or 0 for automatic selection.")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")

    root = Path.home() / ".toyougen-demo"
    os.environ["TOYOUGEN_RUNTIME_ROOT"] = str(root)
    os.environ["TOYOUGEN_DEMO_TOPIC"] = TOPIC_ID
    for key in ("OPENAI_API_KEY", "ELEVENLABS_API_KEY", "TOYOUGEN_REMOTE_HTTP_API_KEY"):
        os.environ.pop(key, None)

    from ui.backend.server import run_server

    try:
        prepare_demo()
        print(f"Demo data: {root}", flush=True)
        run_server("127.0.0.1", args.port, open_browser=not args.no_browser)
    except ValidationError as error:
        print(f"Could not prepare the demo: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Could not start the demo: {error}", file=sys.stderr)
        if error.errno == errno.EADDRINUSE:
            print("Close the other server or choose a free port with --port 0.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
