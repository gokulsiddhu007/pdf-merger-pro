"""Tests for PyMuPDF/Pillow engine: inspection, previews, merging, and cancellation."""

import threading
from pathlib import Path

import fitz
import pytest

from pdf_merger.models import FileItem
from pdf_merger.pdf_engine import (
    MergeCancelledError,
    PdfEngineError,
    inspect_file,
    merge_files,
    render_preview_page,
)


def test_inspect_pdf_and_image(sample_files: dict[str, Path]):
    pdf_item = FileItem.from_path(str(sample_files["pdf_a"]))
    res = inspect_file(pdf_item)
    assert res.error is None
    assert res.page_count == 3
    assert res.thumbnail_png is not None
    assert res.thumbnail_png.startswith(b"\x89PNG")

    img_item = FileItem.from_path(str(sample_files["png"]))
    res_img = inspect_file(img_item)
    assert res_img.error is None
    assert res_img.page_count == 1
    assert res_img.width == 600
    assert res_img.height == 420
    assert res_img.thumbnail_png is not None


def test_inspect_corrupt_and_missing(sample_files: dict[str, Path]):
    bad = inspect_file(FileItem.from_path(str(sample_files["corrupt"])))
    assert bad.error is not None

    missing = inspect_file(FileItem.from_path(str(sample_files["pdf_a"].parent / "nope.pdf")))
    assert missing.error is not None


def test_render_preview_page_zoom_and_rotation(sample_files: dict[str, Path]):
    pdf_item = FileItem.from_path(str(sample_files["pdf_a"]))
    img0, total = render_preview_page(pdf_item, page_index=0, zoom=1.0, rotation=0)
    assert total == 3
    img_rot, _ = render_preview_page(pdf_item, page_index=1, zoom=1.0, rotation=90)
    assert abs(img_rot.width - img0.height) <= 2
    assert abs(img_rot.height - img0.width) <= 2

    png_item = FileItem.from_path(str(sample_files["png"]))
    p_img, p_total = render_preview_page(png_item, zoom=0.5, rotation=90)
    assert p_total == 1
    assert p_img.size == (210, 300)


def test_merge_files_preserves_order_and_reports_progress(sample_files: dict[str, Path], tmp_path: Path):
    items = [
        FileItem.from_path(str(sample_files["pdf_a"])),
        FileItem.from_path(str(sample_files["png"])),
        FileItem.from_path(str(sample_files["pdf_b"])),
        FileItem.from_path(str(sample_files["jpg"])),
    ]
    out = tmp_path / "merged_output.pdf"
    progress_events = []

    result = merge_files(items, str(out), progress_cb=progress_events.append)
    assert out.is_file()
    assert result.total_files == 4
    assert result.total_pages == 3 + 1 + 2 + 1
    assert result.output_size_bytes > 0
    assert progress_events
    assert progress_events[-1].fraction == 1.0

    with fitz.open(str(out)) as doc:
        assert doc.page_count == 7
        assert "Alpha Report - Page 1" in doc[0].get_text()
        assert "Invoice #2048 - Sheet 1" in doc[4].get_text()


def test_merge_cancellation_cleans_temp_file(sample_files: dict[str, Path], tmp_path: Path):
    items = [FileItem.from_path(str(sample_files["pdf_a"]))]
    out = tmp_path / "should_not_exist.pdf"
    cancel = threading.Event()
    cancel.set()

    with pytest.raises(MergeCancelledError):
        merge_files(items, str(out), cancel_event=cancel)

    assert not out.exists()
    assert list(tmp_path.glob(".pdf_merger_*.tmp")) == []


def test_merge_empty_raises(tmp_path: Path):
    with pytest.raises(PdfEngineError):
        merge_files([], str(tmp_path / "empty.pdf"))


def test_concurrent_inspect_preview_and_merge_thread_safe(sample_files: dict[str, Path], tmp_path: Path):
    """Ensure concurrent callers serialize safely through _FITZ_LOCK without errors."""
    items = [
        FileItem.from_path(str(sample_files["pdf_a"])),
        FileItem.from_path(str(sample_files["pdf_b"])),
        FileItem.from_path(str(sample_files["png"])),
    ]
    errors: list[Exception] = []

    def do_inspect() -> None:
        try:
            for _ in range(5):
                for it in items:
                    res = inspect_file(it)
                    assert res.error is None
        except Exception as exc:
            errors.append(exc)

    def do_preview() -> None:
        try:
            for _ in range(5):
                img, total = render_preview_page(items[0], page_index=0, zoom=0.8)
                assert total == 3
                assert img.width > 0
        except Exception as exc:
            errors.append(exc)

    def do_merge(idx: int) -> None:
        try:
            out = tmp_path / f"concurrent_{idx}.pdf"
            res = merge_files(items, str(out))
            assert res.total_pages == 6
        except Exception as exc:
            errors.append(exc)

    threads = [
        threading.Thread(target=do_inspect),
        threading.Thread(target=do_inspect),
        threading.Thread(target=do_preview),
        threading.Thread(target=do_merge, args=(1,)),
        threading.Thread(target=do_merge, args=(2,)),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert not errors, f"Concurrent PyMuPDF errors: {errors}"

