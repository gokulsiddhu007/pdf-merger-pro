"""Entry point for PDF Merger Pro with HiDPI awareness and crash logging."""

from __future__ import annotations

import datetime
import faulthandler
import sys
import traceback
from pathlib import Path
from tkinter import messagebox

from pdf_merger import APP_NAME
from pdf_merger.config import default_config_path

_CRASH_LOG_FH = None


def _get_crash_log_path() -> Path:
    return default_config_path().parent / "crash.log"


def _log_exception(prefix: str, exc_type, exc_value, exc_tb) -> Path | None:
    log_path = _get_crash_log_path()
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.datetime.now().isoformat()}] {prefix}\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=fh)
        return log_path
    except OSError:
        return None


def _install_crash_handlers() -> None:
    global _CRASH_LOG_FH
    log_path = _get_crash_log_path()
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        _CRASH_LOG_FH = log_path.open("a", encoding="utf-8")
        # Pass an explicit file handle because sys.stderr is None in --windowed EXEs.
        faulthandler.enable(file=_CRASH_LOG_FH, all_threads=True)
    except Exception:
        _CRASH_LOG_FH = None

    def _excepthook(exc_type, exc_value, exc_tb) -> None:
        saved = _log_exception("Uncaught exception", exc_type, exc_value, exc_tb)
        detail = f"\n\nDetails saved to:\n{saved}" if saved else ""
        try:
            messagebox.showerror(
                APP_NAME,
                f"An unexpected error occurred:\n\n{exc_value}{detail}",
            )
        except Exception:
            pass

    sys.excepthook = _excepthook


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
    _install_crash_handlers()
    _enable_windows_dpi_awareness()
    from pdf_merger.ui.app import PdfMergerApp

    app = PdfMergerApp()

    def _tk_excepthook(exc_type, exc_value, exc_tb) -> None:
        saved = _log_exception("Tk callback error", exc_type, exc_value, exc_tb)
        detail = f"\n\nDetails saved to:\n{saved}" if saved else ""
        try:
            messagebox.showerror(
                APP_NAME,
                f"Something went wrong during that action:\n\n{exc_value}{detail}",
                parent=app.root,
            )
        except Exception:
            pass

    app.root.report_callback_exception = _tk_excepthook
    app.run()


if __name__ == "__main__":
    main()
