from __future__ import annotations

from pathlib import Path
import pdfplumber
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def extract_text_from_pdf(pdf_path: str | Path) -> str:
    """Extract text from all pages of a PDF bill using pdfplumber."""
    path = Path(pdf_path)
    pages_text: list[str] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages_text.append(text.strip())
    return "\n".join(pages_text)


def write_text_to_pdf(text: str, output_path: str | Path) -> Path:
    """Render a synthetic bill text string into a PDF file using reportlab."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out), pagesize=A4)
    width, height = A4
    y = height - 50
    c.setFont("Helvetica", 11)
    for line in text.splitlines():
        if y < 50:
            c.showPage()
            c.setFont("Helvetica", 11)
            y = height - 50
        # Standard Helvetica PDF font lacks Unicode Rupee (₹); render as "Rs. " so pdfplumber reads cleanly
        safe_line = line.replace("₹", "Rs. ")
        c.drawString(50, y, safe_line[:100])
        y -= 18
    c.save()
    return out
