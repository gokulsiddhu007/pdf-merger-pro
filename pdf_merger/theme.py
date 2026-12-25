"""Light and Dark design tokens, typography helpers, and ttk styling."""

from __future__ import annotations

import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk


@dataclass(frozen=True)
class Theme:
    """Semantic color palette for the entire desktop application."""

    name: str
    is_dark: bool
    bg_app: str
    bg_surface: str
    bg_header: str
    bg_subtle: str
    bg_hover: str
    bg_selected: str
    border: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_text: str
    accent_soft: str
    danger: str
    danger_hover: str
    danger_soft: str
    success: str
    success_soft: str
    badge_pdf_bg: str
    badge_pdf_fg: str
    badge_img_bg: str
    badge_img_fg: str
    shadow: str
    toast_bg: str
    toast_fg: str
    scrollbar_bg: str
    scrollbar_thumb: str
    scrollbar_active: str
    drop_active_bg: str


LIGHT_THEME = Theme(
    name="light",
    is_dark=False,
    bg_app="#F3F4F6",
    bg_surface="#FFFFFF",
    bg_header="#FFFFFF",
    bg_subtle="#F8F9FB",
    bg_hover="#EDF2F7",
    bg_selected="#E8F0FE",
    border="#E0E4EA",
    border_strong="#C3C9D4",
    text="#1F2328",
    text_secondary="#57606A",
    text_muted="#7A828C",
    accent="#1A73E8",
    accent_hover="#1558B0",
    accent_text="#FFFFFF",
    accent_soft="#E8F0FE",
    danger="#D93025",
    danger_hover="#B3261E",
    danger_soft="#FCE8E6",
    success="#137333",
    success_soft="#E6F4EA",
    badge_pdf_bg="#FDECEE",
    badge_pdf_fg="#C5221F",
    badge_img_bg="#E8F0FE",
    badge_img_fg="#1967D2",
    shadow="#E5E9F0",
    toast_bg="#1F2328",
    toast_fg="#FFFFFF",
    scrollbar_bg="#FFFFFF",
    scrollbar_thumb="#CFD5DF",
    scrollbar_active="#A8B2C1",
    drop_active_bg="#EEF4FE",
)

DARK_THEME = Theme(
    name="dark",
    is_dark=True,
    bg_app="#14161B",
    bg_surface="#1D2027",
    bg_header="#191C22",
    bg_subtle="#232730",
    bg_hover="#2B303B",
    bg_selected="#1B2E48",
    border="#2E3340",
    border_strong="#454D5E",
    text="#ECEFF4",
    text_secondary="#A6AFBD",
    text_muted="#7C8594",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_text="#FFFFFF",
    accent_soft="#1B2E48",
    danger="#F28B82",
    danger_hover="#E57373",
    danger_soft="#3A1E20",
    success="#81C995",
    success_soft="#1A3324",
    badge_pdf_bg="#3A1F23",
    badge_pdf_fg="#F49791",
    badge_img_bg="#1A2E4B",
    badge_img_fg="#8BB8FA",
    shadow="#0F1115",
    toast_bg="#2F3542",
    toast_fg="#F3F4F6",
    scrollbar_bg="#1D2027",
    scrollbar_thumb="#3A4150",
    scrollbar_active="#525C70",
    drop_active_bg="#19283E",
)

THEMES: dict[str, Theme] = {
    "light": LIGHT_THEME,
    "dark": DARK_THEME,
}


def get_theme(name: str) -> Theme:
    return THEMES.get(name, LIGHT_THEME)


def pick_font_family(root: tk.Misc) -> str:
    """Choose the sharpest available sans-serif UI font on this platform."""
    try:
        available = set(tkfont.families(root))
    except Exception:
        return "Segoe UI" if sys.platform == "win32" else "TkDefaultFont"

    candidates = (
        ["Segoe UI Variable Text", "Segoe UI", "Calibri"]
        if sys.platform == "win32"
        else ["SF Pro Text", "Helvetica Neue"]
        if sys.platform == "darwin"
        else ["Inter", "Noto Sans", "Ubuntu", "DejaVu Sans", "Liberation Sans"]
    )
    for name in candidates:
        if name in available:
            return name
    return "TkDefaultFont"


def apply_ttk_theme(style: ttk.Style, theme: Theme, font_family: str) -> None:
    """Configure ttk widgets (scrollbars, progressbar, separator) for the active theme."""
    style.theme_use("clam")

    style.configure(
        "App.Vertical.TScrollbar",
        gripcount=0,
        background=theme.scrollbar_thumb,
        darkcolor=theme.scrollbar_thumb,
        lightcolor=theme.scrollbar_thumb,
        troughcolor=theme.scrollbar_bg,
        bordercolor=theme.scrollbar_bg,
        arrowcolor=theme.text_muted,
        width=10,
        relief="flat",
    )
    style.map(
        "App.Vertical.TScrollbar",
        background=[("active", theme.scrollbar_active), ("pressed", theme.accent)],
    )

    style.configure(
        "App.Horizontal.TScrollbar",
        gripcount=0,
        background=theme.scrollbar_thumb,
        darkcolor=theme.scrollbar_thumb,
        lightcolor=theme.scrollbar_thumb,
        troughcolor=theme.scrollbar_bg,
        bordercolor=theme.scrollbar_bg,
        arrowcolor=theme.text_muted,
        width=10,
        relief="flat",
    )
    style.map(
        "App.Horizontal.TScrollbar",
        background=[("active", theme.scrollbar_active), ("pressed", theme.accent)],
    )

    style.configure(
        "Accent.Horizontal.TProgressbar",
        troughcolor=theme.bg_subtle,
        background=theme.accent,
        bordercolor=theme.border,
        lightcolor=theme.accent,
        darkcolor=theme.accent,
        thickness=10,
    )

    style.configure(
        "App.TCombobox",
        fieldbackground=theme.bg_surface,
        background=theme.bg_subtle,
        foreground=theme.text,
        bordercolor=theme.border,
        font=(font_family, 9),
    )


def apply_windows_titlebar_theme(window: tk.Wm, is_dark: bool) -> None:
    """Use native dark/light title bar on Windows 10/11 when supported."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1 if is_dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20 on Win10 2004+/Win11, 19 on older Win10)
        for attr in (20, 19):
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)
            )
            if res == 0:
                break
    except Exception:
        pass
