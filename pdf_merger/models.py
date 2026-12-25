"""Data models and formatting helpers for queued documents."""

from __future__ import annotations

import os
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from pdf_merger import SUPPORTED_EXTENSIONS


def is_supported_file(path: str) -> bool:
    """Return True if path points to a file with a supported extension."""
    ext = os.path.splitext(path)[1].lower()
    return ext in SUPPORTED_EXTENSIONS


def format_bytes(num_bytes: int | None) -> str:
    """Format byte count into a compact human-readable string."""
    if num_bytes is None or num_bytes < 0:
        return "—"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB"):
        value /= 1024.0
        if value < 1024.0 or unit == "GB":
            return f"{value:.1f} {unit}" if value < 100 else f"{value:.0f} {unit}"
    return f"{num_bytes} B"


def format_duration(seconds: float) -> str:
    """Format elapsed seconds for progress dialogs."""
    total = max(0, int(seconds))
    mins, secs = divmod(total, 60)
    if mins:
        return f"{mins}m {secs:02d}s"
    return f"{seconds:.1f}s" if seconds < 10 else f"{secs}s"


def resource_path(relative_path: str) -> Path:
    """Resolve a bundled resource path in both dev and PyInstaller builds."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative_path


def truncate_middle(text: str, max_len: int = 26) -> str:
    """Truncate long filenames in the middle while preserving extension."""
    if len(text) <= max_len:
        return text
    stem, ext = os.path.splitext(text)
    if len(ext) >= max_len - 5:
        return text[: max_len - 1] + "…"
    keep = max_len - len(ext) - 1
    head = max(4, keep // 2 + 1)
    tail = max(2, keep - head)
    return f"{stem[:head]}…{stem[-tail:]}{ext}"


@dataclass
class FileItem:
    """Represents a single PDF or image document queued for merging."""

    path: str
    item_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    size_bytes: int | None = None
    page_count: int | None = None
    error: str | None = None
    inspected: bool = False
    width: int | None = None
    height: int | None = None

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def ext(self) -> str:
        return os.path.splitext(self.path)[1].lower()

    @property
    def is_pdf(self) -> bool:
        return self.ext == ".pdf"

    @property
    def kind_label(self) -> str:
        return "PDF" if self.is_pdf else self.ext.lstrip(".").upper() or "FILE"

    @property
    def size_label(self) -> str:
        return format_bytes(self.size_bytes)

    @property
    def pages_label(self) -> str:
        if self.error:
            return "Error"
        if self.page_count is None:
            return "…"
        if self.page_count == 1:
            return "1 page"
        return f"{self.page_count} pages"

    @property
    def meta_summary(self) -> str:
        if self.error:
            return f"Unreadable • {self.size_label}"
        if self.is_pdf:
            return f"{self.pages_label} • {self.size_label}"
        return f"{self.kind_label} • {self.size_label}"

    @classmethod
    def from_path(cls, path: str) -> "FileItem":
        normalized = os.path.abspath(path)
        size = None
        try:
            size = os.path.getsize(normalized)
        except OSError:
            pass
        return cls(path=normalized, size_bytes=size)
