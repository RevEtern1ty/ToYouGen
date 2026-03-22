from fpdf import FPDF
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR

from exceptions.validation import ValidationError

def run(topic: str, mock: bool = False)-> dict:
    """
    Generates a PDF from script.txt and saves to output/{topic}/script.pdf

     If mock=True, PDF generation is skipped, and output is simulated.
    """
    log(f"📄 [PDF] Generating PDF | Topic={topic} | Mock={mock}")

    # Resolve topic output directory
    topic_dir = OUTPUT_DIR / topic
    script_path = topic_dir / "script.txt"
    pdf_path = topic_dir / "script.pdf"

    topic_dir.mkdir(parents=True, exist_ok=True)

    # Validate topic
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    # Validate input existence
    if not script_path.exists():
        raise ValidationError(f"Missing script.txt for topic: {topic}")

    # Read script
    lines = [
        line.strip()
        for line in script_path.read_text(encoding="utf-8").splitlines()
        if line.strip()]

    if not lines:
        raise ValidationError("Script is empty, cannot generate PDF")

    # Mock mode
    if mock:
        generate_mock_pdf(pdf_path)
        log(f"⚠️ [PDF][MOCK] Placeholder PDF created | Lines={len(lines)}")


    # Real PDF generation
    generate_pdf(topic, lines, pdf_path)

    log(f"✅ [PDF] PDF generated | Lines={len(lines)} | Path={pdf_path}")

    return {
        "input_script": str(script_path),
        "pdf_path": str(pdf_path),
        "lines": len(lines),
        "mock": mock,}


def generate_mock_pdf(path) -> None:
    """
    Creates a minimal placeholder PDF file for mock mode.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
            b"%PDF-1.4\n"
            b"% MOCK PDF FILE\n"
            b"1 0 obj << /Type /Catalog >> endobj\n")


def generate_pdf(topic: str, lines: list[str], output_path: str) -> None:
    """
    Generates a real PDF using FPDF.
    """
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # Title
    pdf.set_font("Arial", "B", size=16)
    pdf.cell(0, 10, topic.replace("_", " ").title(), ln=True)
    pdf.ln(5)

    # Body
    pdf.set_font("Arial", size=12)
    for line in lines:
        pdf.multi_cell(0, 8, line)
        pdf.ln(1)

    pdf.output(str(output_path))