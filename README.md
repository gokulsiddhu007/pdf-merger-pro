# PDF Merger Pro

A lightweight, fast, offline desktop app for Windows (and Linux/macOS from source) to organize and combine **PDF, JPG, JPEG, PNG, BMP, WEBP, and TIFF** files into a single optimized PDF.

Built as an upgraded, modular successor to [`pdf-merger-windows`](https://github.com/gokulsiddhu007/pdf-merger-windows) using **Tkinter + tkinterdnd2 + PyMuPDF + Pillow**.

## What's New in v2.0

- **Polished, Theme-Aware UI** — Instant **Light & Dark theme** toggle (`Ctrl+T`) with automatic Windows dark-mode detection, crisp supersampled vector icons, responsive **Card Grid** and **Compact List** views (`Ctrl+1` / `Ctrl+2`), and subtle toast notifications.
- **Undo & Redo** — Full bounded history (`Ctrl+Z` / `Ctrl+Y`) covering adds, removals, reordering, sorting, and clearing—with exact action labels in toolbar tooltips and undo links in toasts.
- **Keyboard-First Productivity** — Multi-select (`Ctrl+Click`, `Shift+Click`, `Ctrl+A`), arrow navigation, `Alt+Arrow` / `Alt+Home` / `Alt+End` reordering, `Enter` preview, and an in-app shortcuts cheatsheet (`F1` / `Ctrl+/`).
- **Non-Blocking Background Processing** — Thumbnails and page counts load asynchronously so large queues stay responsive. Combining runs in a background thread with a **progress modal, elapsed timer, Cancel button, and atomic temp-file writes** so cancelled jobs never leave corrupt files behind.
- **Enhanced Preview Viewer** — Multi-page PDF & image preview with page jump input, Zoom In / Out / Fit Width / 100%, clockwise 90° preview rotation, mouse wheel scrolling, and `Ctrl+Wheel` zoom.
- **Acrobat-Style Drag & Drop** — Drag files straight from File Explorer (or drop an entire folder), and drag cards smoothly with animated neighbor sliding and `Esc` cancel.
- **Clean Architecture & Automated Tests** — Separated data models, history stack, theme system, PDF engine, background workers, and UI modules with `pytest` coverage run on both Linux and Windows in CI.

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl + O` | Add PDF or image files |
| `Ctrl + Shift + O` | Add all supported files from a folder |
| `Ctrl + M` / `Ctrl + S` | Combine queued files into one PDF |
| `Ctrl + Z` | Undo last change |
| `Ctrl + Y` / `Ctrl + Shift + Z` | Redo |
| `Ctrl + A` | Select all items |
| `Delete` / `Backspace` | Remove selected item(s) |
| `Alt + ↑ / ← / ↓ / →` | Reorder selected item(s) |
| `Alt + Home / End` | Move selected item(s) to start or end |
| `Enter` / `Space` | Preview selected document |
| `Ctrl + 1` / `Ctrl + 2` | Switch Grid / List view |
| `Ctrl + T` | Toggle Light / Dark theme |
| `F1` / `Ctrl + /` | Open Keyboard Shortcuts dialog |
| `Esc` | Cancel drag or clear selection |

## Download (Windows)

Grab the latest `PDF-Merger-Pro.exe` from [Releases](https://github.com/gokulsiddhu007/pdf-merger-pro/releases). If Windows displays *"Windows protected your PC"* because the binary is unsigned, click **More info → Run anyway**.

## Running from Source

```bash
git clone https://github.com/gokulsiddhu007/pdf-merger-pro.git
cd pdf-merger-pro
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py
```

### Run Tests

```bash
pytest
# On headless Linux:
xvfb-run -a pytest
```

### Regenerate Icon Assets

```bash
python scripts/generate_icon.py
```

### Build Windows Executable Locally

```bash
pyinstaller --onefile --windowed --clean --noconfirm --name PDF-Merger-Pro \
  --icon assets/app_icon.ico --add-data "assets;assets" --collect-all tkinterdnd2 main.py
```

## Project Structure

```text
pdf-merger-pro/
├── main.py                    # Entry point with Windows HiDPI awareness
├── assets/                    # Multi-resolution ICO and PNG app icons
├── scripts/generate_icon.py   # Reproducible icon generator
├── pdf_merger/
│   ├── models.py              # FileItem model and formatting helpers
│   ├── history.py             # Bounded Undo/Redo stack
│   ├── config.py              # Persistent JSON settings + OS theme detection
│   ├── theme.py               # Light/Dark palettes and ttk styling
│   ├── icons.py               # Pillow-rendered anti-aliased UI icons
│   ├── pdf_engine.py          # PyMuPDF/Pillow inspection, preview, atomic merge
│   ├── workers.py             # ThreadPoolExecutor + Tk event queue
│   └── ui/
│       ├── app.py             # Main desktop window
│       ├── preview.py         # Multi-page preview viewer
│       ├── dialogs.py         # Progress/Cancel, Complete, Shortcuts, About
│       └── widgets.py         # FlatButton, Tooltip, ToastBanner
├── tests/                     # Unit and headless Tkinter smoke tests
└── .github/workflows/build.yml
```

## License

Open source under the [MIT License](LICENSE). Copyright © 2026 Gokul Charan.
