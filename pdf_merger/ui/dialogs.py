"""Modal dialogs: Progress with Cancel, Merge Complete, Keyboard Shortcuts, and About."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk
from typing import Callable

from pdf_merger import APP_AUTHOR, APP_NAME, APP_REPO_URL, APP_VERSION
from pdf_merger.models import format_bytes, format_duration
from pdf_merger.pdf_engine import MergeProgress, MergeResult
from pdf_merger.theme import Theme, apply_windows_titlebar_theme
from pdf_merger.ui.widgets import FlatButton


def _center_on_parent(win: tk.Toplevel, parent: tk.Misc, width: int, height: int) -> None:
    win.update_idletasks()
    try:
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = max(parent.winfo_width(), width), max(parent.winfo_height(), height)
        x = max(0, px + (pw - width) // 2)
        y = max(0, py + (ph - height) // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")
    except Exception:
        win.geometry(f"{width}x{height}")


def open_path_in_os(path: str) -> None:
    """Open a file or folder using the platform default application."""
    target = os.path.abspath(path)
    try:
        if sys.platform == "win32":
            os.startfile(target)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except Exception:
        pass


class ProgressModal(tk.Toplevel):
    """Non-blocking modal showing determinate merge progress, elapsed time, and Cancel."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        theme: Theme,
        font_family: str,
        total_files: int,
        on_cancel: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        self._font_family = font_family
        self._on_cancel = on_cancel
        self._cancelled = False
        self._start_time = time.monotonic()
        self._timer_id: str | None = None

        self.title(f"Combining Files — {APP_NAME}")
        self.resizable(False, False)
        self.configure(bg=theme.bg_surface)
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        apply_windows_titlebar_theme(self, theme.is_dark)

        self.protocol("WM_DELETE_WINDOW", self.request_cancel)
        self.bind("<Escape>", lambda _e: self.request_cancel())

        body = tk.Frame(self, bg=theme.bg_surface, padx=26, pady=22)
        body.pack(fill="both", expand=True)

        tk.Label(
            body,
            text="Combining documents…",
            font=(font_family, 13, "bold"),
            fg=theme.text,
            bg=theme.bg_surface,
            anchor="w",
        ).pack(fill="x")

        self._step_label = tk.Label(
            body,
            text=f"Preparing {total_files} file(s)…",
            font=(font_family, 9),
            fg=theme.text_secondary,
            bg=theme.bg_surface,
            anchor="w",
        )
        self._step_label.pack(fill="x", pady=(6, 12))

        self._progress_var = tk.DoubleVar(value=0.0)
        self._bar = ttk.Progressbar(
            body,
            variable=self._progress_var,
            maximum=100.0,
            mode="determinate",
            style="Accent.Horizontal.TProgressbar",
        )
        self._bar.pack(fill="x")

        meta_row = tk.Frame(body, bg=theme.bg_surface)
        meta_row.pack(fill="x", pady=(8, 18))

        self._percent_label = tk.Label(
            meta_row,
            text="0%",
            font=(font_family, 9, "bold"),
            fg=theme.accent,
            bg=theme.bg_surface,
        )
        self._percent_label.pack(side="left")

        self._pages_label = tk.Label(
            meta_row,
            text="0 pages merged",
            font=(font_family, 9),
            fg=theme.text_muted,
            bg=theme.bg_surface,
        )
        self._pages_label.pack(side="left", padx=(12, 0))

        self._elapsed_label = tk.Label(
            meta_row,
            text="0.0s",
            font=(font_family, 9),
            fg=theme.text_muted,
            bg=theme.bg_surface,
        )
        self._elapsed_label.pack(side="right")

        btn_row = tk.Frame(body, bg=theme.bg_surface)
        btn_row.pack(fill="x")
        self._cancel_btn = FlatButton(
            btn_row,
            text="Cancel",
            command=self.request_cancel,
            font=(font_family, 9, "bold"),
            padx=18,
            pady=6,
            bg=theme.bg_subtle,
            fg=theme.danger,
            hover_bg=theme.danger_soft,
            disabled_fg=theme.text_muted,
            border_color=theme.border,
        )
        self._cancel_btn.pack(side="right")

        self.update_idletasks()
        _center_on_parent(self, parent, max(460, self.winfo_reqwidth()), self.winfo_reqheight())
        self._tick_elapsed()

    def _tick_elapsed(self) -> None:
        if not self.winfo_exists():
            return
        elapsed = time.monotonic() - self._start_time
        self._elapsed_label.configure(text=format_duration(elapsed))
        self._timer_id = self.after(200, self._tick_elapsed)

    def update_progress(self, progress: MergeProgress) -> None:
        if not self.winfo_exists() or self._cancelled:
            return
        pct = max(0.0, min(100.0, progress.fraction * 100.0))
        self._progress_var.set(pct)
        self._percent_label.configure(text=f"{int(round(pct))}%")
        self._step_label.configure(text=progress.message)
        self._pages_label.configure(
            text=f"{progress.pages_merged} page{'s' if progress.pages_merged != 1 else ''} merged"
        )

    def request_cancel(self) -> None:
        if self._cancelled:
            return
        self._cancelled = True
        self._step_label.configure(text="Cancelling and cleaning up temporary file…")
        self._cancel_btn.configure_appearance(text="Cancelling…")
        self._cancel_btn.set_enabled(False)
        self._on_cancel()

    def close(self) -> None:
        if self._timer_id is not None:
            try:
                self.after_cancel(self._timer_id)
            except Exception:
                pass
            self._timer_id = None
        if self.winfo_exists():
            try:
                self.grab_release()
            except Exception:
                pass
            self.destroy()


class MergeCompleteDialog(tk.Toplevel):
    """Polished summary dialog shown when PDF combination succeeds."""

    def __init__(self, parent: tk.Misc, *, theme: Theme, font_family: str, result: MergeResult) -> None:
        super().__init__(parent)
        self.title(f"Merge Complete — {APP_NAME}")
        self.resizable(False, False)
        self.configure(bg=theme.bg_surface)
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        apply_windows_titlebar_theme(self, theme.is_dark)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", lambda _e: self.destroy())

        body = tk.Frame(self, bg=theme.bg_surface, padx=26, pady=22)
        body.pack(fill="both", expand=True)

        badge = tk.Label(
            body,
            text="  SUCCESS  ",
            font=(font_family, 8, "bold"),
            fg=theme.success,
            bg=theme.success_soft,
            padx=6,
            pady=3,
        )
        badge.pack(anchor="w")

        tk.Label(
            body,
            text="Your combined PDF is ready",
            font=(font_family, 14, "bold"),
            fg=theme.text,
            bg=theme.bg_surface,
            anchor="w",
        ).pack(fill="x", pady=(10, 4))

        stats = (
            f"{result.total_files} file{'s' if result.total_files != 1 else ''}  •  "
            f"{result.total_pages} page{'s' if result.total_pages != 1 else ''}  •  "
            f"{format_bytes(result.output_size_bytes)}"
        )
        tk.Label(
            body,
            text=stats,
            font=(font_family, 10),
            fg=theme.text_secondary,
            bg=theme.bg_surface,
            anchor="w",
        ).pack(fill="x")

        path_box = tk.Frame(
            body,
            bg=theme.bg_subtle,
            highlightbackground=theme.border,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        path_box.pack(fill="x", pady=(14, 18))
        tk.Label(
            path_box,
            text=result.output_path,
            font=(font_family, 9),
            fg=theme.text_secondary,
            bg=theme.bg_subtle,
            wraplength=400,
            justify="left",
            anchor="w",
        ).pack(fill="x")

        btns = tk.Frame(body, bg=theme.bg_surface)
        btns.pack(fill="x")

        FlatButton(
            btns,
            text="Open PDF",
            command=lambda: open_path_in_os(result.output_path),
            font=(font_family, 9, "bold"),
            padx=16,
            pady=7,
            bg=theme.accent,
            fg=theme.accent_text,
            hover_bg=theme.accent_hover,
            border_color=theme.accent,
        ).pack(side="left")

        FlatButton(
            btns,
            text="Open Folder",
            command=lambda: open_path_in_os(os.path.dirname(result.output_path)),
            font=(font_family, 9, "bold"),
            padx=14,
            pady=7,
            bg=theme.bg_subtle,
            fg=theme.text,
            hover_bg=theme.bg_hover,
            border_color=theme.border,
        ).pack(side="left", padx=(8, 0))

        FlatButton(
            btns,
            text="Done",
            command=self.destroy,
            font=(font_family, 9, "bold"),
            padx=16,
            pady=7,
            bg=theme.bg_surface,
            fg=theme.text_secondary,
            hover_bg=theme.bg_hover,
            border_color=theme.border,
        ).pack(side="right")

        self.update_idletasks()
        _center_on_parent(self, parent, max(470, self.winfo_reqwidth()), self.winfo_reqheight())


SHORTCUT_SECTIONS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Files & Export",
        [
            ("Ctrl + O", "Add PDF or image files"),
            ("Ctrl + Shift + O", "Add all supported files from a folder"),
            ("Ctrl + M  /  Ctrl + S", "Combine queued files into one PDF"),
            ("Enter  /  Space", "Preview selected file"),
        ],
    ),
    (
        "Editing & Order",
        [
            ("Ctrl + Z", "Undo last change"),
            ("Ctrl + Y  /  Ctrl + Shift + Z", "Redo change"),
            ("Ctrl + A", "Select all items"),
            ("Delete  /  Backspace", "Remove selected item(s)"),
            ("Alt + ↑  /  Alt + ←", "Move selected item earlier"),
            ("Alt + ↓  /  Alt + →", "Move selected item later"),
            ("Alt + Home  /  Alt + End", "Move selected item to start / end"),
            ("Ctrl + Shift + X", "Clear all items"),
        ],
    ),
    (
        "View & Navigation",
        [
            ("Arrow keys", "Navigate selection"),
            ("Ctrl + 1  /  Ctrl + 2", "Switch Grid / List view"),
            ("Ctrl + T", "Toggle Light / Dark theme"),
            ("F1  /  Ctrl + /", "Open keyboard shortcuts"),
            ("Esc", "Clear selection or cancel active drag"),
        ],
    ),
]


class ShortcutsDialog(tk.Toplevel):
    """Clean categorized keyboard shortcut reference."""

    def __init__(self, parent: tk.Misc, *, theme: Theme, font_family: str) -> None:
        super().__init__(parent)
        self.title(f"Keyboard Shortcuts — {APP_NAME}")
        self.resizable(False, False)
        self.configure(bg=theme.bg_surface)
        self.transient(parent)
        apply_windows_titlebar_theme(self, theme.is_dark)
        self.bind("<Escape>", lambda _e: self.destroy())

        body = tk.Frame(self, bg=theme.bg_surface, padx=26, pady=20)
        body.pack(fill="both", expand=True)

        tk.Label(
            body,
            text="Keyboard Shortcuts",
            font=(font_family, 15, "bold"),
            fg=theme.text,
            bg=theme.bg_surface,
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        for section_title, rows in SHORTCUT_SECTIONS:
            tk.Label(
                body,
                text=section_title.upper(),
                font=(font_family, 8, "bold"),
                fg=theme.accent,
                bg=theme.bg_surface,
                anchor="w",
            ).pack(fill="x", pady=(8, 3))

            box = tk.Frame(body, bg=theme.bg_subtle, highlightbackground=theme.border, highlightthickness=1)
            box.pack(fill="x")
            for idx, (keys, desc) in enumerate(rows):
                row = tk.Frame(box, bg=theme.bg_subtle, padx=12, pady=4)
                row.pack(fill="x")
                tk.Label(row, text=desc, font=(font_family, 9), fg=theme.text, bg=theme.bg_subtle, anchor="w").pack(side="left")
                tk.Label(
                    row,
                    text=keys,
                    font=(font_family, 8, "bold"),
                    fg=theme.text_secondary,
                    bg=theme.bg_surface,
                    highlightbackground=theme.border,
                    highlightthickness=1,
                    padx=7,
                    pady=1,
                ).pack(side="right")
                if idx < len(rows) - 1:
                    tk.Frame(box, bg=theme.border, height=1).pack(fill="x")

        btns = tk.Frame(body, bg=theme.bg_surface)
        btns.pack(fill="x", pady=(14, 0))
        FlatButton(
            btns,
            text="Close",
            command=self.destroy,
            font=(font_family, 9, "bold"),
            padx=18,
            pady=6,
            bg=theme.accent,
            fg=theme.accent_text,
            hover_bg=theme.accent_hover,
            border_color=theme.accent,
        ).pack(side="right")

        self.update_idletasks()
        _center_on_parent(self, parent, max(520, self.winfo_reqwidth()), self.winfo_reqheight())


class AboutDialog(tk.Toplevel):
    """Minimal About dialog with version, license, and offline privacy note."""

    def __init__(self, parent: tk.Misc, *, theme: Theme, font_family: str) -> None:
        super().__init__(parent)
        self.title(f"About {APP_NAME}")
        self.resizable(False, False)
        self.configure(bg=theme.bg_surface)
        self.transient(parent)
        apply_windows_titlebar_theme(self, theme.is_dark)
        self.bind("<Escape>", lambda _e: self.destroy())

        body = tk.Frame(self, bg=theme.bg_surface, padx=26, pady=24)
        body.pack(fill="both", expand=True)

        tk.Label(body, text=APP_NAME, font=(font_family, 16, "bold"), fg=theme.text, bg=theme.bg_surface).pack(anchor="w")
        tk.Label(body, text=f"Version {APP_VERSION}  •  MIT License", font=(font_family, 9), fg=theme.accent, bg=theme.bg_surface).pack(anchor="w", pady=(2, 12))
        tk.Label(
            body,
            text=(
                "A fast, offline desktop utility to organize and combine PDF and image "
                "files into a single optimized PDF. All processing stays locally on your device."
            ),
            font=(font_family, 9),
            fg=theme.text_secondary,
            bg=theme.bg_surface,
            wraplength=360,
            justify="left",
        ).pack(anchor="w")
        tk.Label(
            body,
            text=f"Created by {APP_AUTHOR}\n{APP_REPO_URL}",
            font=(font_family, 9),
            fg=theme.text_muted,
            bg=theme.bg_surface,
            justify="left",
        ).pack(anchor="w", pady=(14, 18))

        FlatButton(
            body,
            text="Close",
            command=self.destroy,
            font=(font_family, 9, "bold"),
            padx=18,
            pady=6,
            bg=theme.accent,
            fg=theme.accent_text,
            hover_bg=theme.accent_hover,
            border_color=theme.accent,
        ).pack(anchor="e")

        self.update_idletasks()
        _center_on_parent(self, parent, max(420, self.winfo_reqwidth()), self.winfo_reqheight())
