"""Crisp, theme-aware vector-style icons rendered via Pillow supersampling."""

from __future__ import annotations

import math

try:
    from PIL import Image, ImageDraw, ImageTk
except Exception:  # pragma: no cover
    Image = ImageDraw = ImageTk = None

SCALE = 4


def _canvas(size: int) -> tuple["Image.Image", "ImageDraw.ImageDraw"]:
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _finish(img: "Image.Image", size: int) -> "ImageTk.PhotoImage":
    resized = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(resized)


def _draw_icon(name: str, color: str, size: int) -> "Image.Image":
    img, d = _canvas(size)
    s = size * SCALE
    w = max(2, int(s * 0.085))
    pad = s * 0.16

    if name == "plus":
        m = s * 0.5
        d.line([(m, pad), (m, s - pad)], fill=color, width=w)
        d.line([(pad, m), (s - pad, m)], fill=color, width=w)
    elif name == "folder":
        d.rounded_rectangle([s * 0.12, s * 0.28, s * 0.88, s * 0.82], radius=s * 0.08, outline=color, width=w)
        d.polygon(
            [(s * 0.12, s * 0.34), (s * 0.12, s * 0.2), (s * 0.40, s * 0.2), (s * 0.48, s * 0.30)],
            fill=color,
        )
    elif name == "undo":
        d.arc([s * 0.20, s * 0.26, s * 0.84, s * 0.88], start=210, end=30, fill=color, width=w)
        d.line([(s * 0.22, s * 0.38), (s * 0.44, s * 0.38)], fill=color, width=w)
        d.line([(s * 0.22, s * 0.38), (s * 0.22, s * 0.16)], fill=color, width=w)
        d.line([(s * 0.22, s * 0.38), (s * 0.38, s * 0.24)], fill=color, width=w)
    elif name == "redo":
        d.arc([s * 0.16, s * 0.26, s * 0.80, s * 0.88], start=150, end=330, fill=color, width=w)
        d.line([(s * 0.78, s * 0.38), (s * 0.56, s * 0.38)], fill=color, width=w)
        d.line([(s * 0.78, s * 0.38), (s * 0.78, s * 0.16)], fill=color, width=w)
        d.line([(s * 0.78, s * 0.38), (s * 0.62, s * 0.24)], fill=color, width=w)
    elif name == "trash":
        d.line([(s * 0.18, s * 0.28), (s * 0.82, s * 0.28)], fill=color, width=w)
        d.line([(s * 0.38, s * 0.16), (s * 0.62, s * 0.16)], fill=color, width=w)
        d.rounded_rectangle([s * 0.26, s * 0.28, s * 0.74, s * 0.84], radius=s * 0.06, outline=color, width=w)
        d.line([(s * 0.42, s * 0.42), (s * 0.42, s * 0.70)], fill=color, width=max(2, w - 1))
        d.line([(s * 0.58, s * 0.42), (s * 0.58, s * 0.70)], fill=color, width=max(2, w - 1))
    elif name == "grid":
        gap = s * 0.10
        cell = (s - 2 * pad - gap) / 2
        for r in range(2):
            for c in range(2):
                x0 = pad + c * (cell + gap)
                y0 = pad + r * (cell + gap)
                d.rounded_rectangle([x0, y0, x0 + cell, y0 + cell], radius=s * 0.05, outline=color, width=w)
    elif name == "list":
        for y in (s * 0.26, s * 0.50, s * 0.74):
            d.ellipse([s * 0.14, y - w * 0.65, s * 0.14 + w * 1.3, y + w * 0.65], fill=color)
            d.line([(s * 0.34, y), (s * 0.86, y)], fill=color, width=w)
    elif name == "sun":
        cx = cy = s * 0.5
        r = s * 0.18
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=w)
        for k in range(8):
            ang = k * math.pi / 4
            r0, r1 = s * 0.28, s * 0.40
            d.line(
                [
                    (cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)),
                    (cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)),
                ],
                fill=color,
                width=w,
            )
    elif name == "moon":
        d.ellipse([s * 0.18, s * 0.16, s * 0.82, s * 0.82], fill=color)
        d.ellipse([s * 0.36, s * 0.10, s * 0.94, s * 0.68], fill=(0, 0, 0, 0))
    elif name == "eye":
        d.arc([s * 0.10, s * 0.26, s * 0.90, s * 0.92], start=205, end=335, fill=color, width=w)
        d.arc([s * 0.10, s * 0.08, s * 0.90, s * 0.74], start=25, end=155, fill=color, width=w)
        r = s * 0.12
        d.ellipse([s * 0.5 - r, s * 0.5 - r, s * 0.5 + r, s * 0.5 + r], fill=color)
    elif name == "up":
        d.line([(s * 0.5, s * 0.22), (s * 0.5, s * 0.78)], fill=color, width=w)
        d.line([(s * 0.26, s * 0.44), (s * 0.5, s * 0.20), (s * 0.74, s * 0.44)], fill=color, width=w)
    elif name == "down":
        d.line([(s * 0.5, s * 0.22), (s * 0.5, s * 0.78)], fill=color, width=w)
        d.line([(s * 0.26, s * 0.56), (s * 0.5, s * 0.80), (s * 0.74, s * 0.56)], fill=color, width=w)
    elif name == "left":
        d.line([(s * 0.64, s * 0.22), (s * 0.36, s * 0.50), (s * 0.64, s * 0.78)], fill=color, width=w)
    elif name == "right":
        d.line([(s * 0.36, s * 0.22), (s * 0.64, s * 0.50), (s * 0.36, s * 0.78)], fill=color, width=w)
    elif name == "first":
        d.line([(s * 0.28, s * 0.24), (s * 0.28, s * 0.76)], fill=color, width=w)
        d.line([(s * 0.70, s * 0.24), (s * 0.44, s * 0.50), (s * 0.70, s * 0.76)], fill=color, width=w)
    elif name == "last":
        d.line([(s * 0.72, s * 0.24), (s * 0.72, s * 0.76)], fill=color, width=w)
        d.line([(s * 0.30, s * 0.24), (s * 0.56, s * 0.50), (s * 0.30, s * 0.76)], fill=color, width=w)
    elif name == "close":
        d.line([(s * 0.26, s * 0.26), (s * 0.74, s * 0.74)], fill=color, width=w)
        d.line([(s * 0.74, s * 0.26), (s * 0.26, s * 0.74)], fill=color, width=w)
    elif name == "merge":
        d.rounded_rectangle([s * 0.14, s * 0.20, s * 0.58, s * 0.80], radius=s * 0.06, outline=color, width=w)
        d.rounded_rectangle([s * 0.42, s * 0.20, s * 0.86, s * 0.80], radius=s * 0.06, outline=color, width=w)
        d.line([(s * 0.50, s * 0.36), (s * 0.50, s * 0.64)], fill=color, width=w)
        d.line([(s * 0.36, s * 0.50), (s * 0.64, s * 0.50)], fill=color, width=w)
    elif name == "sort":
        d.line([(s * 0.28, s * 0.24), (s * 0.28, s * 0.78)], fill=color, width=w)
        d.line([(s * 0.14, s * 0.64), (s * 0.28, s * 0.78), (s * 0.42, s * 0.64)], fill=color, width=w)
        d.line([(s * 0.54, s * 0.30), (s * 0.86, s * 0.30)], fill=color, width=w)
        d.line([(s * 0.54, s * 0.50), (s * 0.78, s * 0.50)], fill=color, width=w)
        d.line([(s * 0.54, s * 0.70), (s * 0.68, s * 0.70)], fill=color, width=w)
    elif name == "keyboard":
        d.rounded_rectangle([s * 0.10, s * 0.24, s * 0.90, s * 0.76], radius=s * 0.08, outline=color, width=w)
        for x in (0.26, 0.42, 0.58, 0.74):
            d.rectangle([s * (x - 0.04), s * 0.38, s * (x + 0.04), s * 0.46], fill=color)
        d.line([(s * 0.28, s * 0.60), (s * 0.72, s * 0.60)], fill=color, width=w)
    elif name == "doc":
        d.polygon(
            [(s * 0.22, s * 0.12), (s * 0.60, s * 0.12), (s * 0.78, s * 0.30), (s * 0.78, s * 0.88), (s * 0.22, s * 0.88)],
            outline=color,
            width=w,
        )
        d.line([(s * 0.58, s * 0.12), (s * 0.58, s * 0.32), (s * 0.78, s * 0.32)], fill=color, width=w)
        d.line([(s * 0.34, s * 0.48), (s * 0.66, s * 0.48)], fill=color, width=max(2, w - 1))
        d.line([(s * 0.34, s * 0.62), (s * 0.66, s * 0.62)], fill=color, width=max(2, w - 1))
        d.line([(s * 0.34, s * 0.74), (s * 0.54, s * 0.74)], fill=color, width=max(2, w - 1))
    elif name == "warning":
        d.polygon([(s * 0.50, s * 0.14), (s * 0.88, s * 0.82), (s * 0.12, s * 0.82)], outline=color, width=w)
        d.line([(s * 0.50, s * 0.38), (s * 0.50, s * 0.60)], fill=color, width=w)
        d.ellipse([s * 0.46, s * 0.66, s * 0.54, s * 0.74], fill=color)
    elif name == "zoom_in":
        d.ellipse([s * 0.16, s * 0.16, s * 0.68, s * 0.68], outline=color, width=w)
        d.line([(s * 0.60, s * 0.60), (s * 0.84, s * 0.84)], fill=color, width=w)
        d.line([(s * 0.42, s * 0.28), (s * 0.42, s * 0.56)], fill=color, width=w)
        d.line([(s * 0.28, s * 0.42), (s * 0.56, s * 0.42)], fill=color, width=w)
    elif name == "zoom_out":
        d.ellipse([s * 0.16, s * 0.16, s * 0.68, s * 0.68], outline=color, width=w)
        d.line([(s * 0.60, s * 0.60), (s * 0.84, s * 0.84)], fill=color, width=w)
        d.line([(s * 0.28, s * 0.42), (s * 0.56, s * 0.42)], fill=color, width=w)
    elif name == "rotate":
        d.arc([s * 0.20, s * 0.20, s * 0.80, s * 0.80], start=300, end=230, fill=color, width=w)
        d.polygon([(s * 0.70, s * 0.12), (s * 0.86, s * 0.34), (s * 0.62, s * 0.34)], fill=color)
    elif name == "logo":
        # Rounded gradient-ish cobalt tile with crisp stacked white document glyph
        d.rounded_rectangle([s * 0.04, s * 0.04, s * 0.96, s * 0.96], radius=s * 0.22, fill=color)
        d.rounded_rectangle([s * 0.22, s * 0.18, s * 0.64, s * 0.72], radius=s * 0.06, fill="#93C5FD")
        d.rounded_rectangle([s * 0.34, s * 0.28, s * 0.78, s * 0.82], radius=s * 0.06, fill="#FFFFFF")
        d.line([(s * 0.44, s * 0.46), (s * 0.68, s * 0.46)], fill=color, width=max(2, w))
        d.line([(s * 0.44, s * 0.58), (s * 0.68, s * 0.58)], fill=color, width=max(2, w))
        d.line([(s * 0.44, s * 0.70), (s * 0.58, s * 0.70)], fill=color, width=max(2, w))

    return img


class IconCache:
    """Caches PhotoImage icons per (name, color, size) so Tk never garbage-collects them."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, int], "ImageTk.PhotoImage"] = {}

    def get(self, name: str, color: str, size: int = 16) -> "ImageTk.PhotoImage | None":
        if Image is None or ImageTk is None:
            return None
        key = (name, color, size)
        if key not in self._cache:
            raw = _draw_icon(name, color, size)
            self._cache[key] = _finish(raw, size)
        return self._cache[key]

    def clear(self) -> None:
        self._cache.clear()
