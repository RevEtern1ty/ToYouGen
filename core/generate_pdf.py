import os
from fpdf import FPDF
from utils.loger import log

def run(topic: str):
    """
    Generates a PDF from script.txt and saves to output/{topic}/script.pdf
    """
    log(f"📄 Starting PDF generation for: {topic}")

    try:
        input_path = os.path.join("output", topic, "script.txt")
        output_path = os.path.join("output", topic, "script.pdf")

        if not os.path.exists(input_path):
            raise FileNotFoundError(f"Missing script.txt for topic: {topic}")

        with open(input_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        pdf = FPDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_font("Arial", size=12)

        for line in lines:
            pdf.multi_cell(0, 10, line.strip())

        pdf.output(output_path)
        log(f"✅ PDF saved to: {output_path}")

    except Exception as e:
        log(f"❌ Error during PDF generation: {e}")