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

        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Missing script.txt for topic: {topic}")

        # Read script lines
        with open(input_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        if mock:
            log(f"⚠️ [MOCK] Would generate PDF with {len(lines)} lines → {output_path}")
            return

        # Create PDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_font("Arial", size=12)

        for line in lines:
            pdf.multi_cell(0, 10, line.strip())

        # Save to file
        pdf.output(output_path)
        log(f"✅ PDF saved to: {output_path}")

    except Exception as e:
        log(f"❌ Error during PDF generation: {e}")
        raise