import os

from fpdf import FPDF
from utils.logger import log
from exceptions.validation import ValidationError
from exceptions.generation import GenerationError

def run(topic: str, mock: bool = False)-> None:
    """
    Generates a PDF from script.txt and saves to output/{topic}/script.pdf

     If mock=True, PDF generation is skipped, and output is simulated.
    """
    log(f"📄 [PDF] Generating PDF | Topic={topic} | Mock={mock}")

    # Validate topic
    if not topic or not topic.strip():
        raise ValidationError("Topic name is empty")

    output_dir = os.path.join("output", topic)
    script_path = os.path.join(output_dir, "script.txt")
    pdf_path = os.path.join(output_dir, "script.pdf")

    # Validate input existence
    if not os.path.exists(script_path):
        raise ValidationError(f"Missing script.txt for topic: {topic}")

    # Read script
    with open(script_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]

    if not lines:
        raise ValidationError("Script is empty, cannot generate PDF")

    # Mock mode
    if mock:
        generate_mock_pdf(pdf_path)
        log(f"⚠️ [PDF][MOCK] Placeholder PDF created | Lines={len(lines)}")
        return

    # Real PDF generation
    try:
        generate_pdf(topic, lines, pdf_path)
    except Exception as e:
        raise GenerationError(f"PDF generation failed: {e}")

    log(f"✅ [PDF] PDF generated | Lines={len(lines)} | Path={pdf_path}")


def generate_mock_pdf(path: str) -> None:
    """
    Creates a minimal placeholder PDF file for mock mode.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(
            b"%PDF-1.4\n"
            b"% MOCK PDF FILE\n"
            b"1 0 obj << /Type /Catalog >> endobj\n"
        )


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

    pdf.output(output_path)