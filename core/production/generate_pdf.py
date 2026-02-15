import os
from fpdf import FPDF
from utils.logger import log

def run(topic: str, mock: bool = False)-> None:
    """
    Generates a PDF from script.txt and saves to output/{topic}/script.pdf

     If mock=True, PDF generation is skipped, and output is simulated.
    """
    log(f"📄 Starting PDF generation for: {topic}| Mock: {mock}")

    try:
        # Input and output paths
        input_path = os.path.join("output", topic, "script.txt")
        output_path = os.path.join("output", topic, "script.pdf")

        # Validate input existence
        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Missing script.txt for topic: {topic}")

        # Read script and remove empty lines
        with open(input_path, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f.readlines() if line.strip()]

        # Script must not be empty
        if not lines:
            raise ValueError("Script is empty, cannot generate PDF.")

        # Mock behavior: create placeholder file instead of real PDF
        if mock:
            log(f"⚠️ [PDF][MOCK] Would generate PDF with {len(lines)} lines → {output_path}")
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            with open(output_path, "wb") as f:
                f.write(b"%PDF-1.4\n%MOCK PDF FILE\n")
            return

        # Create PDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)

        # Render document title
        pdf.set_font("Arial", "B", size=16)
        pdf.cell(0, 10, topic.title(), ln=True)
        pdf.ln(5)

        # Render script content
        pdf.set_font("Arial", size=12)
        for line in lines:
            pdf.multi_cell(0, 8, line)
            pdf.ln(1)

        # Save to file
        pdf.output(output_path)
        log(f"✅ [PDF] Saved | Lines={len(lines)} | Path={output_path}")

    except Exception as e:
        log(f"❌ [PDF] Generation failed: {e}")
        raise