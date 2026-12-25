"""Smoke tests for PdfMergerApp covering undo/redo, theme/view toggle, and async merge."""

from __future__ import annotations

import os
import time
import tkinter as tk
from pathlib import Path

import pytest

from pdf_merger.ui.app import PdfMergerApp


def _pump(root: tk.Tk, duration: float = 0.25) -> None:
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        root.update()
        time.sleep(0.015)


@pytest.fixture
def app(tmp_path: Path):
    if os.name != "nt" and not os.environ.get("DISPLAY"):
        pytest.skip("No DISPLAY available for Tkinter smoke test")
    root = tk.Tk()
    root.withdraw()
    instance = PdfMergerApp(root=root, settings_path=tmp_path / "settings.json", enable_persistence=True)
    yield instance
    instance.shutdown()
    if root.winfo_exists():
        root.destroy()


def test_app_add_reorder_undo_redo_theme_and_merge(app: PdfMergerApp, sample_files: dict[str, Path], tmp_path: Path):
    added = app.add_paths(
        [
            str(sample_files["pdf_a"]),
            str(sample_files["png"]),
            str(sample_files["pdf_b"]),
            str(sample_files["txt"]),  # ignored unsupported file
            str(sample_files["pdf_a"]),  # duplicate ignored
        ]
    )
    assert added == 3
    assert [it.name for it in app.items] == ["alpha_report.pdf", "diagram.png", "beta_invoice.pdf"]

    # Wait for background thumbnail/page inspection
    _pump(app.root, 0.8)
    assert all(it.inspected for it in app.items)
    assert app.items[0].page_count == 3

    # Reorder & undo/redo
    app.move_item(2, 0)
    assert app.items[0].name == "beta_invoice.pdf"
    app.undo()
    assert app.items[0].name == "alpha_report.pdf"
    app.redo()
    assert app.items[0].name == "beta_invoice.pdf"

    # Multi-select & remove & undo
    app.select_all()
    assert len(app.selected_ids) == 3
    app.remove_selected()
    assert len(app.items) == 0
    app.undo()
    assert len(app.items) == 3

    # Sort
    app.sort_items("name_asc")
    assert [it.name for it in app.items] == ["alpha_report.pdf", "beta_invoice.pdf", "diagram.png"]

    # Toggle theme & view mode
    assert app.theme.name == "light"
    app.toggle_theme()
    assert app.theme.name == "dark"
    app.set_view_mode("list")
    _pump(app.root, 0.15)
    assert app.settings.view_mode == "list"
    app.set_view_mode("grid")
    _pump(app.root, 0.15)

    # Background merge completes cleanly
    out = tmp_path / "ui_combined.pdf"
    app.run_merge_to(str(out))
    deadline = time.monotonic() + 8.0
    while app._merging and time.monotonic() < deadline:
        app.root.update()
        time.sleep(0.02)
    assert not app._merging
    assert out.is_file()
    assert app.last_output_path == str(out)
