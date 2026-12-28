"""Pure PDF and image inspection, thumbnail rendering, and atomic merge engine."""

from __future__ import annotations

import io
import os
import tempfile
import threading
from dataclasses import dataclass
from typing import Callable, Sequence

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover
    Image = ImageOps = None

from pdf_merger.models import FileItem

# PyMuPDF (MuPDF) shares internal C state that is not safe for concurrent
# multi-threaded calls (can hard-crash Windows builds without a traceback).
_FITZ_LOCK = threading.RLock()


class PdfEngineError(RuntimeError):
    """Raised when an operation fails due to missing dependencies or invalid files."""


class MergeCancelledError(RuntimeError):
    """Raised when a running merge job is cancelled by the user."""


@dataclass(frozen=True)
class MergeProgress:
    """Snapshot reported by ``merge_files`` on each file/page milestone."""

    current_file_index: int
    total_files: int
    current_file_name: str
    pages_merged: int
    total_estimated_pages: int
    fraction: float
    message: str


@dataclass(frozen=True)
class MergeResult:
    """Summary returned after a merge completes cleanly."""

    output_path: str
    total_pages: int
    total_files: int
    output_size_bytes: int


@dataclass(frozen=True)
class InspectionResult:
    """Metadata and optional thumbnail PNG bytes collected for a FileItem."""

    item_id: str
    size_bytes: int | None
    page_count: int | None
    width: int | None
    height: int | None
    thumbnail_png: bytes | None
    error: str | None = None


def ensure_dependencies() -> None:
    if fitz is None:
        raise PdfEngineError("PyMuPDF (fitz) is not installed. Run: pip install -r requirements.txt")


def _open_normalized_image(path: str) -> "Image.Image":
    if Image is None:
        raise PdfEngineError("Pillow is not installed. Run: pip install -r requirements.txt")
    with Image.open(path) as img:
        normalized = ImageOps.exif_transpose(img) if ImageOps is not None else img
        if normalized.mode in ("RGBA", "LA", "P"):
            rgba = normalized.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            return bg
        return normalized.convert("RGB")


def inspect_file(item: FileItem, thumb_size: tuple[int, int] = (140, 176)) -> InspectionResult:
    """Read page count, dimensions, and render a first-page thumbnail off the UI thread."""
    size_bytes = None
    try:
        size_bytes = os.path.getsize(item.path)
    except OSError as exc:
        return InspectionResult(
            item_id=item.item_id,
            size_bytes=None,
            page_count=None,
            width=None,
            height=None,
            thumbnail_png=None,
            error=f"File not accessible: {exc.strerror or exc}",
        )

    if not os.path.isfile(item.path):
        return InspectionResult(
            item_id=item.item_id,
            size_bytes=size_bytes,
            page_count=None,
            width=None,
            height=None,
            thumbnail_png=None,
            error="File no longer exists",
        )

    try:
        if item.is_pdf:
            ensure_dependencies()
            with _FITZ_LOCK:
                with fitz.open(item.path) as doc:
                    if doc.needs_pass:
                        return InspectionResult(
                            item_id=item.item_id,
                            size_bytes=size_bytes,
                            page_count=None,
                            width=None,
                            height=None,
                            thumbnail_png=None,
                            error="Password-protected PDF",
                        )
                    page_count = doc.page_count
                    if page_count == 0:
                        return InspectionResult(
                            item_id=item.item_id,
                            size_bytes=size_bytes,
                            page_count=0,
                            width=None,
                            height=None,
                            thumbnail_png=None,
                            error="Empty PDF (0 pages)",
                        )
                    page = doc[0]
                    rect = page.rect
                    width, height = int(rect.width), int(rect.height)
                    thumb_png = None
                    if Image is not None:
                        scale = min(thumb_size[0] / max(rect.width, 1), thumb_size[1] / max(rect.height, 1))
                        scale = max(0.05, min(scale, 2.0))
                        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                        thumb_png = pix.tobytes("png")
                return InspectionResult(
                    item_id=item.item_id,
                    size_bytes=size_bytes,
                    page_count=page_count,
                    width=width,
                    height=height,
                    thumbnail_png=thumb_png,
                )

        img = _open_normalized_image(item.path)
        width, height = img.size
        img.thumbnail(thumb_size, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return InspectionResult(
            item_id=item.item_id,
            size_bytes=size_bytes,
            page_count=1,
            width=width,
            height=height,
            thumbnail_png=buf.getvalue(),
        )
    except Exception as exc:
        return InspectionResult(
            item_id=item.item_id,
            size_bytes=size_bytes,
            page_count=None,
            width=None,
            height=None,
            thumbnail_png=None,
            error=str(exc) or "Could not read file",
        )


def render_preview_page(
    item: FileItem,
    page_index: int = 0,
    zoom: float = 1.0,
    rotation: int = 0,
) -> tuple["Image.Image", int]:
    """Render a document page or image as a PIL Image along with total page count."""
    if Image is None:
        raise PdfEngineError("Pillow is required for document preview.")

    if item.is_pdf:
        ensure_dependencies()
        with _FITZ_LOCK:
            with fitz.open(item.path) as doc:
                if doc.needs_pass:
                    raise PdfEngineError("This PDF is password-protected.")
                total = doc.page_count
                if total == 0:
                    raise PdfEngineError("This PDF has no pages.")
                idx = max(0, min(page_index, total - 1))
                page = doc[idx]
                scale = max(0.15, min(zoom * 1.4, 5.0))
                matrix = fitz.Matrix(scale, scale).prerotate(rotation % 360)
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                png_bytes = pix.tobytes("png")
        return Image.open(io.BytesIO(png_bytes)).convert("RGB"), total

    img = _open_normalized_image(item.path)
    rot = rotation % 360
    if rot:
        # PIL rotates counter-clockwise; negate to match clockwise PDF rotation
        img = img.rotate(-rot, expand=True)
    w = max(1, int(img.width * zoom))
    h = max(1, int(img.height * zoom))
    if (w, h) != img.size:
        img = img.resize((w, h), Image.Resampling.LANCZOS)
    return img, 1


def _image_to_pdf_bytes(path: str) -> bytes:
    """Convert an image file to single-page PDF bytes preserving EXIF orientation."""
    if Image is not None:
        img = _open_normalized_image(path)
        buf = io.BytesIO()
        # Use PNG inside PDF container for lossless quality on screenshots/graphics,
        # or JPEG for natural RGB photos when original was JPEG to keep output lean.
        ext = os.path.splitext(path)[1].lower()
        if ext in (".jpg", ".jpeg"):
            img.save(buf, format="JPEG", quality=92, optimize=True)
        else:
            img.save(buf, format="PNG")
        with _FITZ_LOCK:
            with fitz.open(stream=buf.getvalue(), filetype="jpeg" if ext in (".jpg", ".jpeg") else "png") as fitz_img:
                return fitz_img.convert_to_pdf()

    with _FITZ_LOCK:
        with fitz.open(path) as fitz_img:
            return fitz_img.convert_to_pdf()


def merge_files(
    items: Sequence[FileItem],
    output_path: str,
    *,
    cancel_event: threading.Event | None = None,
    progress_cb: Callable[[MergeProgress], None] | None = None,
) -> MergeResult:
    """Merge PDF and image files atomically with page-level cancellation & progress."""
    ensure_dependencies()
    if not items:
        raise PdfEngineError("No files to combine.")

    out_abs = os.path.abspath(output_path)
    out_dir = os.path.dirname(out_abs) or "."
    os.makedirs(out_dir, exist_ok=True)

    total_files = len(items)
    total_estimated = sum(item.page_count or 1 for item in items)
    total_estimated = max(1, total_estimated)

    tmp_fd, tmp_path = tempfile.mkstemp(prefix=".pdf_merger_", suffix=".tmp", dir=out_dir)
    os.close(tmp_fd)

    with _FITZ_LOCK:
        merged_doc = fitz.open()
    pages_merged = 0
    try:
        for file_idx, item in enumerate(items):
            if cancel_event and cancel_event.is_set():
                raise MergeCancelledError("Merge cancelled by user.")

            if progress_cb:
                progress_cb(
                    MergeProgress(
                        current_file_index=file_idx + 1,
                        total_files=total_files,
                        current_file_name=item.name,
                        pages_merged=pages_merged,
                        total_estimated_pages=total_estimated,
                        fraction=min(0.95, pages_merged / total_estimated),
                        message=f"Processing {file_idx + 1} of {total_files}: {item.name}",
                    )
                )

            if not os.path.isfile(item.path):
                raise PdfEngineError(f"File not found: {item.name}")

            try:
                if item.is_pdf:
                    with _FITZ_LOCK:
                        src = fitz.open(item.path)
                        if src.needs_pass:
                            src.close()
                            raise PdfEngineError(f"Password-protected PDF cannot be merged: {item.name}")
                        src_count = src.page_count
                    try:
                        for p in range(src_count):
                            if cancel_event and cancel_event.is_set():
                                raise MergeCancelledError("Merge cancelled by user.")
                            with _FITZ_LOCK:
                                merged_doc.insert_pdf(src, from_page=p, to_page=p)
                            pages_merged += 1
                            if progress_cb and src_count > 1 and (p + 1) % 5 == 0:
                                denom = max(total_estimated, pages_merged)
                                progress_cb(
                                    MergeProgress(
                                        current_file_index=file_idx + 1,
                                        total_files=total_files,
                                        current_file_name=item.name,
                                        pages_merged=pages_merged,
                                        total_estimated_pages=denom,
                                        fraction=min(0.95, pages_merged / denom),
                                        message=f"Merging {item.name} (page {p + 1}/{src_count})",
                                    )
                                )
                    finally:
                        with _FITZ_LOCK:
                            src.close()
                else:
                    pdf_bytes = _image_to_pdf_bytes(item.path)
                    with _FITZ_LOCK:
                        with fitz.open(stream=pdf_bytes, filetype="pdf") as src:
                            merged_doc.insert_pdf(src)
                            pages_merged += src.page_count
            except MergeCancelledError:
                raise
            except PdfEngineError:
                raise
            except Exception as exc:
                raise PdfEngineError(f"Failed to read '{item.name}': {exc}") from exc

        if cancel_event and cancel_event.is_set():
            raise MergeCancelledError("Merge cancelled by user.")

        if progress_cb:
            progress_cb(
                MergeProgress(
                    current_file_index=total_files,
                    total_files=total_files,
                    current_file_name=os.path.basename(out_abs),
                    pages_merged=pages_merged,
                    total_estimated_pages=max(1, pages_merged),
                    fraction=0.96,
                    message="Optimizing and saving merged PDF…",
                )
            )

        with _FITZ_LOCK:
            page_count = merged_doc.page_count
            merged_doc.save(tmp_path, garbage=4, deflate=True)
            merged_doc.close()
            merged_doc = None

        if cancel_event and cancel_event.is_set():
            raise MergeCancelledError("Merge cancelled by user.")

        os.replace(tmp_path, out_abs)
        tmp_path = None
        size_bytes = os.path.getsize(out_abs)

        if progress_cb:
            progress_cb(
                MergeProgress(
                    current_file_index=total_files,
                    total_files=total_files,
                    current_file_name=os.path.basename(out_abs),
                    pages_merged=page_count,
                    total_estimated_pages=max(1, page_count),
                    fraction=1.0,
                    message="Complete",
                )
            )

        return MergeResult(
            output_path=out_abs,
            total_pages=page_count,
            total_files=total_files,
            output_size_bytes=size_bytes,
        )
    finally:
        if merged_doc is not None:
            with _FITZ_LOCK:
                merged_doc.close()
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
