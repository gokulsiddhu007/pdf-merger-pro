"""Shared pytest fixtures creating real PDF and image files."""

from __future__ import annotations

from pathlib import Path

import fitz
import pytest
from PIL import Image, ImageDraw


@pytest.fixture
def sample_files(tmp_path: Path) -> dict[str, Path]:
    """Generate realistic multi-page PDFs and images for engine & UI tests."""
    # 3-page PDF with visible text and distinct accent bars
    pdf_a = tmp_path / "alpha_report.pdf"
    with fitz.open() as doc:
        for i, color in enumerate(((0.15, 0.39, 0.92), (0.05, 0.59, 0.41), (0.85, 0.30, 0.25)), start=1):
            page = doc.new_page(width=595, height=842)
            page.draw_rect(fitz.Rect(40, 40, 555, 110), fill=color, color=color)
            page.insert_text((62, 84), f"Alpha Report - Page {i}", fontsize=22, color=(1, 1, 1))
            page.insert_text((62, 160), f"Sample body content for page {i} of 3.", fontsize=13, color=(0.15, 0.15, 0.2))
            for row in range(6):
                y = 220 + row * 48
                page.draw_rect(fitz.Rect(62, y, 530, y + 26), fill=(0.94, 0.95, 0.97), color=(0.86, 0.88, 0.91))
        doc.save(str(pdf_a))

    # 2-page PDF
    pdf_b = tmp_path / "beta_invoice.pdf"
    with fitz.open() as doc:
        for i in range(1, 3):
            page = doc.new_page(width=612, height=792)
            page.draw_rect(fitz.Rect(40, 40, 572, 100), fill=(0.10, 0.13, 0.20), color=(0.10, 0.13, 0.20))
            page.insert_text((60, 78), f"Invoice #2048 - Sheet {i}", fontsize=20, color=(1, 1, 1))
            page.insert_text((60, 155), "Amount due: $1,250.00", fontsize=14, color=(0.12, 0.12, 0.15))
        doc.save(str(pdf_b))

    # PNG with alpha transparency (composited cleanly onto white)
    img_png = tmp_path / "diagram.png"
    im = Image.new("RGBA", (600, 420), (240, 246, 255, 255))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([30, 30, 570, 390], radius=24, fill=(255, 255, 255, 255), outline=(37, 99, 235, 255), width=6)
    d.ellipse([90, 130, 250, 290], fill=(59, 130, 246, 255))
    d.ellipse([230, 130, 390, 290], fill=(16, 185, 129, 220))
    d.ellipse([370, 130, 510, 270], fill=(245, 158, 11, 220))
    im.save(img_png)

    # JPG image
    img_jpg = tmp_path / "receipt_scan.jpg"
    jpg = Image.new("RGB", (500, 700), (255, 252, 245))
    jd = ImageDraw.Draw(jpg)
    jd.rectangle([30, 30, 470, 120], fill=(17, 24, 39))
    for y in range(160, 620, 44):
        jd.rectangle([50, y, 450, y + 18], fill=(215, 220, 230))
    jpg.save(img_jpg, quality=90)

    # Invalid/corrupt PDF
    corrupt_pdf = tmp_path / "broken.pdf"
    corrupt_pdf.write_bytes(b"not a valid pdf file at all")

    # Unsupported file
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("hello", encoding="utf-8")

    return {
        "pdf_a": pdf_a,
        "pdf_b": pdf_b,
        "png": img_png,
        "jpg": img_jpg,
        "corrupt": corrupt_pdf,
        "txt": txt_file,
    }
