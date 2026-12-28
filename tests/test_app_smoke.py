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


@pytest.fixture(scope="module")
def tk_root():
    if os.name != "nt" and not os.environ.get("DISPLAY"):
        pytest.skip("No DISPLAY available for Tkinter smoke test")
    root = tk.Tk()
    root.withdraw()
    yield root
    if root.winfo_exists():
        root.destroy()


@pytest.fixture
def app(tk_root: tk.Tk, tmp_path: Path):
    for child in list(tk_root.winfo_children()):
        child.destroy()
    instance = PdfMergerApp(root=tk_root, settings_path=tmp_path / "settings.json", enable_persistence=True)
    yield instance
    instance.shutdown()
    for child in list(tk_root.winfo_children()):
        try:
            child.destroy()
        except tk.TclError:
            pass
    tk_root.withdraw()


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


def test_drag_while_inspection_completes_does_not_crash(app: PdfMergerApp, sample_files: dict[str, Path]):
    """Regression test: inspected events arriving mid-press must not destroy _drag_card."""
    from types import SimpleNamespace

    from pdf_merger.pdf_engine import inspect_file

    app.root.deiconify()
    app.root.geometry("1120x740+0+0")
    app.root.update()

    # Pause polling briefly so we deterministically deliver inspection events mid-press
    if app._poll_id is not None:
        app.root.after_cancel(app._poll_id)
        app._poll_id = None

    app.add_paths(
        [
            str(sample_files["pdf_a"]),
            str(sample_files["pdf_b"]),
            str(sample_files["png"]),
            str(sample_files["jpg"]),
        ]
    )
    app.root.update_idletasks()
    app.root.update()

    cards = [c for c in app._grid_container.winfo_children() if hasattr(c, "card_index")]
    card0, card1 = cards[0], cards[1]
    ev_down = SimpleNamespace(x_root=card0.winfo_rootx() + 20, y_root=card0.winfo_rooty() + 20, state=0)
    target_x = card1.winfo_rootx() + card1.winfo_width() // 2
    app._start_drag(ev_down, 0, card0)

    # Deliver inspection results deterministically while mouse is pressed (before 6px drag)
    for it in app.items:
        app.events.post("inspected", inspect_file(it))
    app._poll_events()

    # Card must survive while pressed, and drag/drop must reorder cleanly
    assert card0.winfo_exists()
    assert app._pending_render

    ev_move = SimpleNamespace(x_root=target_x, y_root=ev_down.y_root + 10, state=0)
    app._drag_motion(ev_move)
    assert app._dragging

    ev_up = SimpleNamespace(x_root=ev_move.x_root, y_root=ev_move.y_root, state=0)
    app._end_drag(ev_up, 0)
    _pump(app.root, 0.15)
    assert not app._dragging
    assert not app._pending_render
    assert all(it.inspected for it in app.items)
    assert app.items[0].name == "beta_invoice.pdf"
    assert app.items[1].name == "alpha_report.pdf"


def test_os_drop_returns_copy_and_defers_add(app: PdfMergerApp, sample_files: dict[str, Path], tmp_path: Path):
    """Regression test: <<Drop>> returns COPY, handles braces/spaces, and adds asynchronously."""
    from types import SimpleNamespace

    spaced = tmp_path / "my folder with spaces"
    spaced.mkdir()
    pdf_copy = spaced / "doc with spaces.pdf"
    pdf_copy.write_bytes(sample_files["pdf_a"].read_bytes())

    ev = SimpleNamespace(data=f"{{{pdf_copy}}} {{{sample_files['txt']}}}")
    action = app._on_os_drop(ev)
    assert action == "copy"
    # Deferred via root.after(0, ...)
    assert len(app.items) == 0
    _pump(app.root, 0.3)
    assert [it.name for it in app.items] == ["doc with spaces.pdf"]


def test_drag_cancel_on_mutation_and_drop_hover(app: PdfMergerApp, sample_files: dict[str, Path]):
    """Cancelling or mutating items while a card is pressed must not leave stale drag state."""
    from types import SimpleNamespace

    app.root.deiconify()
    app.root.geometry("1120x740+0+0")
    app.root.update()

    # Hover toggling on empty state must not destroy CTA widgets
    app._set_drop_hover(True)
    cta = app._empty_cta_frame
    assert cta is not None and cta.winfo_exists()
    app._set_drop_hover(False)
    assert cta.winfo_exists()

    app.add_paths([str(sample_files["pdf_a"]), str(sample_files["pdf_b"])])
    app.root.update()
    cards = [c for c in app._grid_container.winfo_children() if hasattr(c, "card_index")]
    app._start_drag(SimpleNamespace(x_root=10, y_root=10, state=0), 0, cards[0])
    app.move_item(1, 0)
    assert app._drag_index is None
    assert app._drag_card is None
    _pump(app.root, 0.4)

