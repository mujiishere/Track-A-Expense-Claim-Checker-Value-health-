from pathlib import Path

from scripts.evaluate import majority_label
from src.pdf_extractor import extract_text_from_pdf, write_text_to_pdf


def test_majority_label_tie_breaking():
    assert majority_label(["reject", "approve", "reject", "approve"]) == "approve"
    assert majority_label(["reject", "reject", "approve"]) == "reject"


def test_pdf_roundtrip(tmp_path: Path):
    pdf_file = tmp_path / "sample_bill.pdf"
    write_text_to_pdf("Vendor: Udupi Sagar\nBill No: PDF-1\nTotal: Rs. 500.00", pdf_file)
    extracted = extract_text_from_pdf(pdf_file)
    assert "Udupi Sagar" in extracted
    assert "PDF-1" in extracted
