"""Unit tests for models, formatting helpers, config persistence, and themes."""

from pathlib import Path

from pdf_merger.config import AppSettings, load_settings, save_settings
from pdf_merger.models import FileItem, format_bytes, format_duration, is_supported_file, truncate_middle
from pdf_merger.theme import DARK_THEME, LIGHT_THEME, get_theme


def test_format_helpers():
    assert format_bytes(None) == "—"
    assert format_bytes(512) == "512 B"
    assert format_bytes(2048) == "2.0 KB"
    assert format_bytes(3 * 1024 * 1024) == "3.0 MB"
    assert format_duration(2.34) == "2.3s"
    assert format_duration(65) == "1m 05s"


def test_supported_extensions():
    assert is_supported_file("doc.pdf")
    assert is_supported_file("photo.JPG")
    assert is_supported_file("scan.webp")
    assert is_supported_file("page.tiff")
    assert not is_supported_file("notes.txt")
    assert not is_supported_file("archive.zip")


def test_truncate_middle_preserves_extension():
    short = "invoice.pdf"
    assert truncate_middle(short, 20) == short
    long_name = "super_long_quarterly_financial_report_2026.pdf"
    out = truncate_middle(long_name, 22)
    assert out.endswith(".pdf")
    assert "…" in out
    assert len(out) <= 22


def test_file_item_labels():
    pdf = FileItem(path="/tmp/test.pdf", size_bytes=1024, page_count=4)
    assert pdf.kind_label == "PDF"
    assert pdf.pages_label == "4 pages"
    assert "4 pages" in pdf.meta_summary

    img = FileItem(path="/tmp/pic.png", size_bytes=2048, page_count=1)
    assert img.kind_label == "PNG"
    assert img.meta_summary.startswith("PNG • ")

    err = FileItem(path="/tmp/bad.pdf", size_bytes=100, error="Corrupt")
    assert err.pages_label == "Error"
    assert "Unreadable" in err.meta_summary


def test_settings_persistence_and_corrupt_recovery(tmp_path: Path):
    cfg = tmp_path / "settings.json"
    save_settings(AppSettings(theme="dark", view_mode="list", last_open_dir="/docs"), cfg)
    loaded = load_settings(cfg)
    assert loaded.theme == "dark"
    assert loaded.view_mode == "list"
    assert loaded.last_open_dir == "/docs"

    cfg.write_text("{not valid json", encoding="utf-8")
    fallback = load_settings(cfg)
    assert fallback.theme in ("light", "dark")
    assert fallback.view_mode == "grid"


def test_themes_lookup():
    assert get_theme("light") is LIGHT_THEME
    assert get_theme("dark") is DARK_THEME
    assert get_theme("unknown") is LIGHT_THEME
