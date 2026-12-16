"""Render a script PDF and record the source and output digests."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_publish_files
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.script_integrity import calculate_file_sha256
from core.production.products.etsy.generate_markdown import build_markdown
from exceptions.validation import ValidationError

MOCK_PDF_BYTES = (
    b"%PDF-1.4\n"
    b"% MOCK PDF FILE\n"
    b"1 0 obj << /Type /Catalog >> endobj\n"
)


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
) -> dict:
    """Render script.txt as PDF and publish it with an integrity sidecar."""
    log(f"[PDF] Generating PDF | Topic={topic} | Mock={mock}")

    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    artifacts = artifacts or {}
    topic_dir = OUTPUT_DIR / topic
    script_path = Path(artifacts.get("script_path") or topic_dir / "script.txt")
    markdown_path = Path(
        artifacts.get("markdown_path") or topic_dir / "script.md"
    )
    pdf_path = topic_dir / "script.pdf"
    metadata_path = topic_dir / "script.pdf.json"
    if not script_path.exists() or not script_path.is_file():
        raise ValidationError(f"Missing script.txt for topic: {topic}")
    if not markdown_path.exists() or not markdown_path.is_file():
        raise ValidationError(f"Missing script.md for topic: {topic}")
    _validate_canonical_script_validation(topic_dir, script_path)

    script_text = script_path.read_text(encoding="utf-8").strip()
    lines = [line.strip() for line in script_text.splitlines() if line.strip()]
    if not lines:
        raise ValidationError("Script is empty, cannot generate PDF")
    expected_markdown = build_markdown(topic, script_text)
    actual_markdown = markdown_path.read_text(encoding="utf-8")
    if actual_markdown != expected_markdown:
        raise ValidationError("script.md does not match current script input")

    pdf_data = MOCK_PDF_BYTES if mock else generate_pdf(topic, lines)
    metadata = {
        "script_sha256": calculate_file_sha256(script_path),
        "markdown_sha256": calculate_file_sha256(markdown_path),
        "pdf_sha256": hashlib.sha256(pdf_data).hexdigest(),
        "size_bytes": len(pdf_data),
        "line_count": len(lines),
        "mock": mock,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    metadata_payload = json.dumps(metadata, indent=2, ensure_ascii=False)
    atomic_publish_files(
        {
            pdf_path: generate_mock_pdf if mock else lambda path: path.write_bytes(pdf_data),
            metadata_path: lambda path: path.write_text(
                metadata_payload,
                encoding="utf-8",
            ),
        }
    )

    log(f"[OK] PDF generated | Lines={len(lines)} | Path={pdf_path}")
    return {
        "input_script": str(script_path),
        "input_markdown": str(markdown_path),
        "pdf_path": str(pdf_path),
        "pdf_meta_path": str(metadata_path),
        "lines": len(lines),
        "mock": mock,
    }


def generate_mock_pdf(path: str | Path) -> None:
    """Compatibility helper for callers that need a standalone mock PDF."""
    Path(path).write_bytes(MOCK_PDF_BYTES)


def generate_pdf(topic: str, lines: list[str]) -> bytes:
    """Render a real PDF payload using fpdf2."""
    try:
        from fpdf import FPDF, XPos, YPos
    except ImportError as exc:
        raise ValidationError("Real PDF generation requires fpdf2 and Pillow") from exc

    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_font("helvetica", "B", size=16)
    pdf.cell(
        0,
        10,
        topic.replace("_", " ").title(),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(5)
    pdf.set_font("helvetica", size=12)
    for line in lines:
        pdf.multi_cell(0, 8, line)
        pdf.ln(1)

    payload = pdf.output()
    if isinstance(payload, str):
        return payload.encode("latin-1")
    return bytes(payload)


def _validate_canonical_script_validation(topic_dir: Path, script_path: Path) -> None:
    if script_path.resolve() != (topic_dir / "script.txt").resolve():
        return

    from core.pipeline.artifacts.artifacts import SCRIPT_VALIDATION_PATH
    from core.pipeline.artifacts.validation import validate_artifact

    validate_artifact(SCRIPT_VALIDATION_PATH, topic_dir / "script_validation.json")
