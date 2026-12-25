"""Persistent user preferences stored as JSON in the user's home directory."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

VALID_THEMES = ("light", "dark")
VALID_VIEW_MODES = ("grid", "list")


def detect_system_theme() -> str:
    """Best-effort OS dark-mode detection, defaulting to light."""
    if sys.platform == "win32":
        try:
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return "light" if value else "dark"
        except Exception:
            return "light"
    return "light"


def default_config_path() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "PDFMergerPro" / "settings.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "pdf-merger-pro" / "settings.json"


@dataclass
class AppSettings:
    """User-configurable preferences persisted across sessions."""

    theme: str = "light"
    view_mode: str = "grid"
    last_open_dir: str = ""
    last_save_dir: str = ""
    window_geometry: str = "1080x740"

    def normalized(self) -> "AppSettings":
        if self.theme not in VALID_THEMES:
            self.theme = detect_system_theme()
        if self.view_mode not in VALID_VIEW_MODES:
            self.view_mode = "grid"
        if not self.window_geometry or "x" not in self.window_geometry:
            self.window_geometry = "1080x740"
        return self


def load_settings(path: Path | None = None) -> AppSettings:
    """Load settings from JSON, safely falling back to defaults on errors."""
    target = path or default_config_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Settings root must be an object")
        return AppSettings(
            theme=str(raw.get("theme", detect_system_theme())),
            view_mode=str(raw.get("view_mode", "grid")),
            last_open_dir=str(raw.get("last_open_dir", "")),
            last_save_dir=str(raw.get("last_save_dir", "")),
            window_geometry=str(raw.get("window_geometry", "1080x740")),
        ).normalized()
    except Exception:
        return AppSettings(theme=detect_system_theme()).normalized()


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    """Atomically save settings JSON to disk, ignoring write errors gracefully."""
    target = path or default_config_path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(settings.normalized()), indent=2), encoding="utf-8")
        os.replace(tmp, target)
    except OSError:
        pass
