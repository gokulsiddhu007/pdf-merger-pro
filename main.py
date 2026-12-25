"""Entry point for PDF Merger Pro."""

from __future__ import annotations

import sys


def _enable_windows_dpi_awareness() -> None:
    """Keep text and icons sharp on high-DPI Windows displays."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    _enable_windows_dpi_awareness()
    from pdf_merger.ui.app import PdfMergerApp

    app = PdfMergerApp()
    app.run()


if __name__ == "__main__":
    main()
