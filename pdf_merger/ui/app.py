"""Main application window for PDF Merger Pro (Tkinter + tkinterdnd2)."""

from __future__ import annotations

import datetime
import io
import os
import threading
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Callable

try:
    from PIL import Image, ImageTk
except Exception:  # pragma: no cover
    Image = ImageTk = None

try:
    from tkinterdnd2 import COPY, DND_FILES, TkinterDnD

    _HAS_DND = True
except Exception:  # pragma: no cover
    COPY = "copy"
    DND_FILES = None
    TkinterDnD = None
    _HAS_DND = False

from pdf_merger import APP_NAME, APP_VERSION, FILE_DIALOG_TYPES
from pdf_merger.config import AppSettings, load_settings, save_settings
from pdf_merger.history import UndoHistory
from pdf_merger.icons import IconCache
from pdf_merger.models import (
    FileItem,
    format_bytes,
    is_supported_file,
    resource_path,
    truncate_middle,
)
from pdf_merger.pdf_engine import (
    InspectionResult,
    MergeCancelledError,
    MergeProgress,
    MergeResult,
    inspect_file,
    merge_files,
)
from pdf_merger.theme import (
    Theme,
    apply_ttk_theme,
    apply_windows_titlebar_theme,
    get_theme,
    pick_font_family,
)
from pdf_merger.ui.dialogs import (
    AboutDialog,
    MergeCompleteDialog,
    ProgressModal,
    ShortcutsDialog,
    open_path_in_os,
)
from pdf_merger.ui.preview import PreviewViewer
from pdf_merger.ui.widgets import FlatButton, ToastBanner, Tooltip
from pdf_merger.workers import BackgroundTasks, UiEventQueue

CARD_WIDTH = 198
CARD_HEIGHT = 250
CARD_GAP = 14
THUMB_BOX = (138, 134)
LIST_THUMB_BOX = (28, 34)


def _create_base_tk() -> tuple[tk.Tk, bool]:
    """Instantiate TkinterDnD.Tk when available, otherwise fall back to tk.Tk."""
    if _HAS_DND and TkinterDnD is not None:
        try:
            return TkinterDnD.Tk(), True
        except Exception:
            pass
    return tk.Tk(), False


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    **kwargs,
) -> int:
    r = min(radius, (x2 - x1) / 2, (y2 - y1) / 2)
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)


class PdfMergerApp:
    """Controller and view for the PDF Merger Pro desktop application."""

    def __init__(self, root: tk.Tk | None = None, *, settings_path=None, enable_persistence: bool = True) -> None:
        if root is None:
            self.root, self.dnd_available = _create_base_tk()
        else:
            self.root = root
            self.dnd_available = False

        self._settings_path = settings_path
        self._enable_persistence = enable_persistence
        self.settings: AppSettings = load_settings(settings_path) if enable_persistence else AppSettings()
        self.theme: Theme = get_theme(self.settings.theme)
        self.font_family: str = pick_font_family(self.root)
        self.style = ttk.Style(self.root)
        self.icons = IconCache()

        # Document & undo/redo state
        self.items: list[FileItem] = []
        self.history: UndoHistory[FileItem] = UndoHistory(max_depth=50)
        self.selected_ids: set[str] = set()
        self._anchor_id: str | None = None
        self.last_output_path: str | None = None

        # Image caches keyed by item_id so theme/view toggles are instantaneous
        self._thumb_png_cache: dict[str, bytes] = {}
        self._thumb_photo_cache: dict[tuple[str, str], "ImageTk.PhotoImage"] = {}
        self._app_icon_photo: "ImageTk.PhotoImage | None" = None

        # Background worker infrastructure (single worker keeps PyMuPDF strictly serialized)
        self.workers = BackgroundTasks(max_workers=1)
        self.events: UiEventQueue = UiEventQueue()
        self._merging = False
        self._cancel_event: threading.Event | None = None
        self._progress_modal: ProgressModal | None = None
        self._poll_id: str | None = None
        self._resize_job: str | None = None
        self._last_cols = 4
        self._drop_hover = False
        self._pending_render = False
        self._in_render = False
        self._batch_dirty = False
        self._empty_size: tuple[int, int] = (0, 0)
        self._empty_cta_frame: tk.Frame | None = None
        self._card_name_font = tkfont.Font(root=self.root, family=self.font_family, size=9, weight="bold")

        # Drag-and-drop reorder state (grid view)
        self._drag_index: int | None = None
        self._drag_card: tk.Widget | None = None
        self._drag_start: tuple[int, int] = (0, 0)
        self._dragging = False
        self._insert_at = 0
        self._slots: list[tuple[int, int, int, int]] = []
        self._drag_cards: list[tk.Widget] = []
        self._grab: tuple[int, int] = (0, 0)
        self._anim: dict[tk.Widget, object] = {}
        self._anim_jobs: dict[tk.Widget, str] = {}

        self._configure_window()
        self._build_menu()
        self._build_shell()
        self._bind_shortcuts()
        self._setup_os_drop()
        self._apply_theme()
        self._render_workspace()
        self._poll_events()

    # ------------------------------------------------------------------
    # Window setup & shell construction
    # ------------------------------------------------------------------
    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.geometry(self.settings.window_geometry)
        self.root.minsize(720, 520)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        try:
            ico = resource_path("assets/app_icon.ico")
            if ico.exists() and os.name == "nt":
                self.root.iconbitmap(str(ico))
        except Exception:
            pass
        try:
            png = resource_path("assets/app_icon.png")
            if png.exists() and Image is not None and ImageTk is not None:
                self._app_icon_photo = ImageTk.PhotoImage(Image.open(png).resize((32, 32), Image.Resampling.LANCZOS))
                self.root.iconphoto(True, self._app_icon_photo)
        except Exception:
            pass

    def _build_menu(self) -> None:
        self.menubar = tk.Menu(self.root, tearoff=0)

        self.file_menu = tk.Menu(self.menubar, tearoff=0)
        self.file_menu.add_command(label="Add Files…", accelerator="Ctrl+O", command=self.add_files_dialog)
        self.file_menu.add_command(label="Add Folder…", accelerator="Ctrl+Shift+O", command=self.add_folder_dialog)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Combine & Save PDF…", accelerator="Ctrl+M", command=self.start_merge)
        self.file_menu.add_command(label="Open Last Merged PDF", command=self._open_last_output)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="Exit", command=self._on_close)
        self.menubar.add_cascade(label="File", menu=self.file_menu)

        self.edit_menu = tk.Menu(self.menubar, tearoff=0)
        self.edit_menu.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        self.edit_menu.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Select All", accelerator="Ctrl+A", command=self.select_all)
        self.edit_menu.add_command(label="Remove Selected", accelerator="Delete", command=self.remove_selected)
        self.edit_menu.add_separator()
        self.sort_menu = tk.Menu(self.edit_menu, tearoff=0)
        self.sort_menu.add_command(label="Name (A → Z)", command=lambda: self.sort_items("name_asc"))
        self.sort_menu.add_command(label="Name (Z → A)", command=lambda: self.sort_items("name_desc"))
        self.sort_menu.add_command(label="Pages (Most First)", command=lambda: self.sort_items("pages_desc"))
        self.sort_menu.add_command(label="File Size (Largest First)", command=lambda: self.sort_items("size_desc"))
        self.sort_menu.add_command(label="File Type", command=lambda: self.sort_items("type"))
        self.sort_menu.add_separator()
        self.sort_menu.add_command(label="Reverse Order", command=lambda: self.sort_items("reverse"))
        self.edit_menu.add_cascade(label="Sort By", menu=self.sort_menu)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="Clear All", accelerator="Ctrl+Shift+X", command=self.clear_all)
        self.menubar.add_cascade(label="Edit", menu=self.edit_menu)

        self.view_menu = tk.Menu(self.menubar, tearoff=0)
        self.view_menu.add_command(label="Card Grid View", accelerator="Ctrl+1", command=lambda: self.set_view_mode("grid"))
        self.view_menu.add_command(label="Compact List View", accelerator="Ctrl+2", command=lambda: self.set_view_mode("list"))
        self.view_menu.add_separator()
        self.view_menu.add_command(label="Preview Selected", accelerator="Enter", command=self.preview_selected)
        self.view_menu.add_separator()
        self.view_menu.add_command(label="Toggle Light / Dark Theme", accelerator="Ctrl+T", command=self.toggle_theme)
        self.menubar.add_cascade(label="View", menu=self.view_menu)

        self.help_menu = tk.Menu(self.menubar, tearoff=0)
        self.help_menu.add_command(label="Keyboard Shortcuts", accelerator="F1", command=self.show_shortcuts)
        self.help_menu.add_separator()
        self.help_menu.add_command(label=f"About {APP_NAME}", command=self.show_about)
        self.menubar.add_cascade(label="Help", menu=self.help_menu)

        self.root.configure(menu=self.menubar)

    def _build_shell(self) -> None:
        # 1. Header bar
        self.header = tk.Frame(self.root, height=62)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)

        brand = tk.Frame(self.header)
        brand.pack(side="left", padx=20, pady=10)
        self.brand_frame = brand

        self.logo_label = tk.Label(brand)
        self.logo_label.pack(side="left", padx=(0, 10))

        title_stack = tk.Frame(brand)
        title_stack.pack(side="left")
        self.title_stack = title_stack

        title_line = tk.Frame(title_stack)
        title_line.pack(anchor="w")
        self.title_line = title_line

        self.title_label = tk.Label(title_line, text=APP_NAME, font=(self.font_family, 14, "bold"))
        self.title_label.pack(side="left")
        self.version_pill = tk.Label(title_line, text=f"v{APP_VERSION}", font=(self.font_family, 7, "bold"), padx=6, pady=1)
        self.version_pill.pack(side="left", padx=(8, 0))

        self.subtitle_label = tk.Label(
            title_stack,
            text="Combine PDF and image files offline with drag-and-drop ordering",
            font=(self.font_family, 8),
        )
        self.subtitle_label.pack(anchor="w")

        header_actions = tk.Frame(self.header)
        header_actions.pack(side="right", padx=20)
        self.header_actions = header_actions

        self.shortcuts_btn = FlatButton(
            header_actions,
            text="Shortcuts",
            command=self.show_shortcuts,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=5,
        )
        self.shortcuts_btn.pack(side="left", padx=(0, 8))
        self.shortcuts_btn.bind_tooltip("Keyboard shortcuts (F1)", lambda: self.theme, self.font_family)

        self.theme_btn = FlatButton(
            header_actions,
            text="Dark",
            command=self.toggle_theme,
            font=(self.font_family, 9, "bold"),
            padx=11,
            pady=5,
        )
        self.theme_btn.pack(side="left")
        self.theme_btn.bind_tooltip("Toggle Light / Dark theme (Ctrl+T)", lambda: self.theme, self.font_family)

        self.header_divider = tk.Frame(self.root, height=1)
        self.header_divider.pack(fill="x")

        # 2. Action Toolbar
        self.toolbar = tk.Frame(self.root, padx=20, pady=10)
        self.toolbar.pack(fill="x")

        left_tb = tk.Frame(self.toolbar)
        left_tb.pack(side="left")
        self.left_tb = left_tb

        self.add_files_btn = FlatButton(
            left_tb,
            text="Add Files",
            command=self.add_files_dialog,
            font=(self.font_family, 9, "bold"),
            padx=12,
            pady=6,
        )
        self.add_files_btn.pack(side="left")
        self.add_files_btn.bind_tooltip("Add PDF or image files (Ctrl+O)", lambda: self.theme, self.font_family)

        self.add_folder_btn = FlatButton(
            left_tb,
            text="Add Folder",
            command=self.add_folder_dialog,
            font=(self.font_family, 9, "bold"),
            padx=11,
            pady=6,
        )
        self.add_folder_btn.pack(side="left", padx=(6, 0))
        self.add_folder_btn.bind_tooltip("Add supported files from folder (Ctrl+Shift+O)", lambda: self.theme, self.font_family)

        self.tb_sep1 = tk.Frame(left_tb, width=1, height=24)
        self.tb_sep1.pack(side="left", padx=12)

        self.undo_btn = FlatButton(
            left_tb,
            text="Undo",
            command=self.undo,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=6,
        )
        self.undo_btn.pack(side="left")
        self.undo_btn.bind_tooltip(self._undo_tooltip, lambda: self.theme, self.font_family)

        self.redo_btn = FlatButton(
            left_tb,
            text="Redo",
            command=self.redo,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=6,
        )
        self.redo_btn.pack(side="left", padx=(6, 0))
        self.redo_btn.bind_tooltip(self._redo_tooltip, lambda: self.theme, self.font_family)

        self.tb_sep2 = tk.Frame(left_tb, width=1, height=24)
        self.tb_sep2.pack(side="left", padx=12)

        self.sort_btn = FlatButton(
            left_tb,
            text="Sort ▾",
            command=self._show_sort_popup,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=6,
        )
        self.sort_btn.pack(side="left")
        self.sort_btn.bind_tooltip("Sort queued documents", lambda: self.theme, self.font_family)

        self.remove_btn = FlatButton(
            left_tb,
            text="Remove",
            command=self.remove_selected,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=6,
        )
        self.remove_btn.pack(side="left", padx=(6, 0))
        self.remove_btn.bind_tooltip("Remove selected items (Delete)", lambda: self.theme, self.font_family)

        self.clear_btn = FlatButton(
            left_tb,
            text="Clear All",
            command=self.clear_all,
            font=(self.font_family, 9, "bold"),
            padx=10,
            pady=6,
        )
        self.clear_btn.pack(side="left", padx=(6, 0))
        self.clear_btn.bind_tooltip("Clear queue (Ctrl+Shift+X, undoable)", lambda: self.theme, self.font_family)

        # Right side: segmented view switch
        right_tb = tk.Frame(self.toolbar)
        right_tb.pack(side="right")
        self.right_tb = right_tb

        self.view_seg = tk.Frame(right_tb, padx=2, pady=2, highlightthickness=1)
        self.view_seg.pack(side="right")

        self.grid_btn = FlatButton(
            self.view_seg,
            text="Grid",
            command=lambda: self.set_view_mode("grid"),
            font=(self.font_family, 9, "bold"),
            padx=9,
            pady=4,
            border_width=0,
        )
        self.grid_btn.pack(side="left")
        self.grid_btn.bind_tooltip("Card grid view (Ctrl+1)", lambda: self.theme, self.font_family)

        self.list_btn = FlatButton(
            self.view_seg,
            text="List",
            command=lambda: self.set_view_mode("list"),
            font=(self.font_family, 9, "bold"),
            padx=9,
            pady=4,
            border_width=0,
        )
        self.list_btn.pack(side="left", padx=(2, 0))
        self.list_btn.bind_tooltip("Compact list view (Ctrl+2)", lambda: self.theme, self.font_family)

        # 3. Main Workspace Area
        self.workspace_outer = tk.Frame(self.root, padx=20, pady=2)
        self.workspace_outer.pack(fill="both", expand=True)

        self.workspace_card = tk.Frame(self.workspace_outer, highlightthickness=1)
        self.workspace_card.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(self.workspace_card, highlightthickness=0)
        self.vscroll = ttk.Scrollbar(
            self.workspace_card,
            orient="vertical",
            command=self.canvas.yview,
            style="App.Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.vscroll.set)
        self.vscroll.pack(side="right", fill="y", padx=(0, 2), pady=2)
        self.canvas.pack(side="left", fill="both", expand=True)

        self.content_frame = tk.Frame(self.canvas)
        self._canvas_window = self.canvas.create_window((0, 0), window=self.content_frame, anchor="nw")
        self.content_frame.bind("<Configure>", self._sync_scrollregion)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # Click empty background clears selection
        self.canvas.bind("<Button-1>", self._on_background_click)
        self.content_frame.bind("<Button-1>", self._on_background_click)

        # Cross-platform mouse wheel scrolling
        self.canvas.bind("<Enter>", lambda _e: self._bind_wheel(True))
        self.canvas.bind("<Leave>", lambda _e: self._bind_wheel(False))

        # 4. Footer / Combine Action Bar
        self.footer = tk.Frame(self.root, padx=20, pady=12)
        self.footer.pack(fill="x")

        summary_stack = tk.Frame(self.footer)
        summary_stack.pack(side="left")
        self.summary_stack = summary_stack

        self.summary_label = tk.Label(summary_stack, text="No files added", font=(self.font_family, 10, "bold"))
        self.summary_label.pack(anchor="w")

        self.hint_label = tk.Label(
            summary_stack,
            text="Drop files anywhere above • Double-click or press Enter to preview",
            font=(self.font_family, 8),
        )
        self.hint_label.pack(anchor="w", pady=(1, 0))

        self.combine_btn = FlatButton(
            self.footer,
            text="Combine to PDF",
            command=self.start_merge,
            font=(self.font_family, 11, "bold"),
            padx=22,
            pady=10,
        )
        self.combine_btn.pack(side="right")
        self.combine_btn.bind_tooltip("Combine queued files into one PDF (Ctrl+M)", lambda: self.theme, self.font_family)

        # Toast overlay (non-blocking transient notifications)
        self.toast = ToastBanner(self.root, self.font_family)

    # ------------------------------------------------------------------
    # Shortcuts & drag-and-drop wiring
    # ------------------------------------------------------------------
    def _bind_shortcuts(self) -> None:
        r = self.root

        def guard(fn: Callable[[], None]) -> Callable[[tk.Event], str | None]:
            def wrapper(event: tk.Event) -> str | None:
                if isinstance(event.widget, (tk.Entry, tk.Text)):
                    return None
                fn()
                return "break"

            return wrapper

        r.bind("<Control-o>", guard(self.add_files_dialog))
        r.bind("<Control-O>", guard(self.add_folder_dialog))
        r.bind("<Control-Shift-o>", guard(self.add_folder_dialog))
        r.bind("<Control-Shift-O>", guard(self.add_folder_dialog))
        r.bind("<Control-m>", guard(self.start_merge))
        r.bind("<Control-M>", guard(self.start_merge))
        r.bind("<Control-s>", guard(self.start_merge))
        r.bind("<Control-S>", guard(self.start_merge))
        r.bind("<Control-z>", guard(self.undo))
        r.bind("<Control-Z>", guard(self.redo_or_undo_shift))
        r.bind("<Control-y>", guard(self.redo))
        r.bind("<Control-Y>", guard(self.redo))
        r.bind("<Control-a>", guard(self.select_all))
        r.bind("<Control-A>", guard(self.select_all))
        r.bind("<Control-t>", guard(self.toggle_theme))
        r.bind("<Control-T>", guard(self.toggle_theme))
        r.bind("<Control-1>", guard(lambda: self.set_view_mode("grid")))
        r.bind("<Control-2>", guard(lambda: self.set_view_mode("list")))
        r.bind("<Control-slash>", guard(self.show_shortcuts))
        r.bind("<Control-Shift-x>", guard(self.clear_all))
        r.bind("<Control-Shift-X>", guard(self.clear_all))
        r.bind("<F1>", guard(self.show_shortcuts))

        r.bind("<Delete>", guard(self.remove_selected))
        r.bind("<BackSpace>", guard(self.remove_selected))
        r.bind("<Escape>", guard(self._on_escape))
        r.bind("<Return>", guard(self.preview_selected))
        r.bind("<space>", guard(self.preview_selected))

        r.bind("<Alt-Up>", guard(lambda: self.move_selected(-1)))
        r.bind("<Alt-Left>", guard(lambda: self.move_selected(-1)))
        r.bind("<Alt-Down>", guard(lambda: self.move_selected(1)))
        r.bind("<Alt-Right>", guard(lambda: self.move_selected(1)))
        r.bind("<Alt-Home>", guard(lambda: self.move_selected_to_edge(0)))
        r.bind("<Alt-End>", guard(lambda: self.move_selected_to_edge(-1)))

        r.bind("<Left>", guard(lambda: self._navigate_selection(-1)))
        r.bind("<Right>", guard(lambda: self._navigate_selection(1)))
        r.bind("<Up>", guard(lambda: self._navigate_selection(-self._nav_row_step())))
        r.bind("<Down>", guard(lambda: self._navigate_selection(self._nav_row_step())))

    def redo_or_undo_shift(self) -> None:
        # Tkinter distinguishes <Control-Z> as Ctrl+Shift+Z on Windows/Linux
        self.redo()

    def _setup_os_drop(self) -> None:
        if not self.dnd_available or DND_FILES is None:
            return
        try:
            # Register only on the top-level window so tkdnd never fires nested
            # duplicate events across overlapping child widgets.
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_os_drop)
            self.root.dnd_bind("<<DropEnter>>", self._on_drop_enter)
            self.root.dnd_bind("<<DropPosition>>", self._on_drop_position)
            self.root.dnd_bind("<<DropLeave>>", self._on_drop_leave)
        except Exception:
            self.dnd_available = False

    def _on_drop_enter(self, _event: tk.Event) -> str:
        self._set_drop_hover(True)
        return COPY

    def _on_drop_position(self, _event: tk.Event) -> str:
        return COPY

    def _on_drop_leave(self, _event: tk.Event) -> None:
        self._set_drop_hover(False)

    def _set_drop_hover(self, active: bool) -> None:
        if self._drop_hover == active:
            return
        self._drop_hover = active
        t = self.theme
        bg = t.drop_active_bg if active else t.bg_surface
        box_fill = t.drop_active_bg if active else t.bg_subtle
        outline = t.accent if active else t.border_strong
        try:
            self.workspace_card.configure(highlightbackground=t.accent if active else t.border, highlightthickness=2 if active else 1)
            self.canvas.configure(bg=bg)
            if not self.items:
                # Recolor existing canvas items in place; destroying widgets
                # inside an active OLE/tkdnd drag can crash on Windows.
                self.canvas.itemconfigure("dropzone_box", fill=box_fill, outline=outline)
                self.canvas.itemconfigure(
                    "dropzone_title",
                    text="Release to add files" if active else "Drop PDF or image files here",
                    fill=t.accent if active else t.text,
                )
                if self._empty_cta_frame is not None and self._empty_cta_frame.winfo_exists():
                    self._empty_cta_frame.configure(bg=box_fill)
        except tk.TclError:
            pass

    def _bind_wheel(self, attach: bool) -> None:
        if attach:
            self.root.bind_all("<MouseWheel>", self._on_mousewheel)
            self.root.bind_all("<Button-4>", self._on_linux_scroll_up)
            self.root.bind_all("<Button-5>", self._on_linux_scroll_down)
        else:
            self.root.unbind_all("<MouseWheel>")
            self.root.unbind_all("<Button-4>")
            self.root.unbind_all("<Button-5>")

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self.items and self.canvas.winfo_exists():
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_linux_scroll_up(self, _event: tk.Event) -> None:
        if self.items and self.canvas.winfo_exists():
            self.canvas.yview_scroll(-3, "units")

    def _on_linux_scroll_down(self, _event: tk.Event) -> None:
        if self.items and self.canvas.winfo_exists():
            self.canvas.yview_scroll(3, "units")

    # ------------------------------------------------------------------
    # Theme system
    # ------------------------------------------------------------------
    def toggle_theme(self) -> None:
        new_name = "light" if self.theme.is_dark else "dark"
        self.set_theme(new_name)

    def set_theme(self, name: str) -> None:
        self._cancel_drag()
        self.theme = get_theme(name)
        self.settings.theme = self.theme.name
        self._save_settings()
        self._apply_theme()
        self._render_workspace()
        self.toast.show(
            f"Switched to {self.theme.name.title()} theme",
            self.theme,
            duration_ms=1800,
        )

    def _apply_theme(self) -> None:
        t = self.theme
        apply_ttk_theme(self.style, t, self.font_family)
        apply_windows_titlebar_theme(self.root, t.is_dark)

        self.root.configure(bg=t.bg_app)

        # Native menu colors
        for menu in (self.menubar, self.file_menu, self.edit_menu, self.sort_menu, self.view_menu, self.help_menu):
            try:
                menu.configure(
                    bg=t.bg_surface,
                    fg=t.text,
                    activebackground=t.accent,
                    activeforeground=t.accent_text,
                    borderwidth=0,
                )
            except Exception:
                pass

        # Header
        self.header.configure(bg=t.bg_header)
        for frame in (self.brand_frame, self.title_stack, self.title_line, self.header_actions):
            frame.configure(bg=t.bg_header)
        self.logo_label.configure(bg=t.bg_header, image=self.icons.get("logo", t.accent, 34) or "")
        self.title_label.configure(bg=t.bg_header, fg=t.text)
        self.version_pill.configure(bg=t.accent_soft, fg=t.accent)
        self.subtitle_label.configure(bg=t.bg_header, fg=t.text_muted)
        self.header_divider.configure(bg=t.border)

        self.shortcuts_btn.configure_appearance(
            image=self.icons.get("keyboard", t.text_secondary, 15),
            bg=t.bg_subtle,
            fg=t.text_secondary,
            hover_bg=t.bg_hover,
            border_color=t.border,
        )
        theme_icon = self.icons.get("sun" if t.is_dark else "moon", t.text, 15)
        self.theme_btn.configure_appearance(
            text="Light" if t.is_dark else "Dark",
            image=theme_icon,
            bg=t.bg_subtle,
            fg=t.text,
            hover_bg=t.bg_hover,
            border_color=t.border,
        )

        # Toolbar
        self.toolbar.configure(bg=t.bg_app)
        self.left_tb.configure(bg=t.bg_app)
        self.right_tb.configure(bg=t.bg_app)
        self.tb_sep1.configure(bg=t.border_strong)
        self.tb_sep2.configure(bg=t.border_strong)

        self.add_files_btn.configure_appearance(
            image=self.icons.get("plus", t.accent_text, 14),
            bg=t.accent,
            fg=t.accent_text,
            hover_bg=t.accent_hover,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.accent,
        )
        self.add_folder_btn.configure_appearance(
            image=self.icons.get("folder", t.text, 14),
            bg=t.bg_surface,
            fg=t.text,
            hover_bg=t.bg_hover,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.border,
        )
        self.undo_btn.configure_appearance(
            image=self.icons.get("undo", t.text, 14),
            bg=t.bg_surface,
            fg=t.text,
            hover_bg=t.bg_hover,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.border,
        )
        self.redo_btn.configure_appearance(
            image=self.icons.get("redo", t.text, 14),
            bg=t.bg_surface,
            fg=t.text,
            hover_bg=t.bg_hover,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.border,
        )
        self.sort_btn.configure_appearance(
            image=self.icons.get("sort", t.text, 14),
            bg=t.bg_surface,
            fg=t.text,
            hover_bg=t.bg_hover,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.border,
        )
        self.remove_btn.configure_appearance(
            image=self.icons.get("trash", t.danger, 14),
            bg=t.bg_surface,
            fg=t.danger,
            hover_bg=t.danger_soft,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.border,
        )
        self.clear_btn.configure_appearance(
            bg=t.bg_surface,
            fg=t.text_secondary,
            hover_bg=t.danger_soft,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.border,
        )

        # Segmented view switcher
        self.view_seg.configure(bg=t.bg_subtle, highlightbackground=t.border)
        is_grid = self.settings.view_mode == "grid"
        self.grid_btn.configure_appearance(
            image=self.icons.get("grid", t.accent if is_grid else t.text_secondary, 14),
            bg=t.bg_surface if is_grid else t.bg_subtle,
            fg=t.accent if is_grid else t.text_secondary,
            hover_bg=t.bg_surface if is_grid else t.bg_hover,
            border_color=t.border if is_grid else t.bg_subtle,
        )
        self.list_btn.configure_appearance(
            image=self.icons.get("list", t.accent if not is_grid else t.text_secondary, 14),
            bg=t.bg_surface if not is_grid else t.bg_subtle,
            fg=t.accent if not is_grid else t.text_secondary,
            hover_bg=t.bg_surface if not is_grid else t.bg_hover,
            border_color=t.border if not is_grid else t.bg_subtle,
        )

        # Workspace
        self.workspace_outer.configure(bg=t.bg_app)
        self.workspace_card.configure(bg=t.bg_surface, highlightbackground=t.accent if self._drop_hover else t.border)
        self.canvas.configure(bg=t.drop_active_bg if self._drop_hover else t.bg_surface)
        self.content_frame.configure(bg=t.bg_surface)

        # Footer
        self.footer.configure(bg=t.bg_app)
        self.summary_stack.configure(bg=t.bg_app)
        self.summary_label.configure(bg=t.bg_app, fg=t.text)
        self.hint_label.configure(bg=t.bg_app, fg=t.text_muted)

        self._update_action_states()

    # ------------------------------------------------------------------
    # State helpers & Undo/Redo
    # ------------------------------------------------------------------
    def _undo_tooltip(self) -> str:
        return f"Undo: {self.history.undo_label} (Ctrl+Z)" if self.history.can_undo else "Nothing to undo (Ctrl+Z)"

    def _redo_tooltip(self) -> str:
        return f"Redo: {self.history.redo_label} (Ctrl+Y)" if self.history.can_redo else "Nothing to redo (Ctrl+Y)"

    def _record_history(self, label: str) -> None:
        self.history.record(label, self.items)

    def undo(self) -> None:
        if self._merging or not self.history.can_undo:
            return
        self._cancel_drag()
        res = self.history.undo(self.items)
        if res is None:
            return
        label, restored = res
        self.items = restored
        valid = {it.item_id for it in self.items}
        self.selected_ids &= valid
        self._render_workspace()
        self.toast.show(f"Undid: {label}", self.theme, duration_ms=2200)

    def redo(self) -> None:
        if self._merging or not self.history.can_redo:
            return
        self._cancel_drag()
        res = self.history.redo(self.items)
        if res is None:
            return
        label, restored = res
        self.items = restored
        valid = {it.item_id for it in self.items}
        self.selected_ids &= valid
        self._render_workspace()
        self.toast.show(f"Redid: {label}", self.theme, duration_ms=2200)

    def _update_action_states(self) -> None:
        t = self.theme
        has_items = bool(self.items)
        has_sel = bool(self.selected_ids)
        busy = self._merging

        self.add_files_btn.set_enabled(not busy)
        self.add_folder_btn.set_enabled(not busy)
        self.undo_btn.set_enabled(self.history.can_undo and not busy)
        self.redo_btn.set_enabled(self.history.can_redo and not busy)
        self.sort_btn.set_enabled(len(self.items) > 1 and not busy)
        self.remove_btn.set_enabled(has_sel and not busy)
        self.clear_btn.set_enabled(has_items and not busy)

        can_combine = has_items and not busy
        self.combine_btn.configure_appearance(
            image=self.icons.get("merge", t.accent_text if can_combine else t.text_muted, 16),
            bg=t.accent if can_combine else t.bg_subtle,
            fg=t.accent_text if can_combine else t.text_muted,
            hover_bg=t.accent_hover,
            disabled_bg=t.bg_subtle,
            disabled_fg=t.text_muted,
            border_color=t.accent if can_combine else t.border,
        )
        self.combine_btn.set_enabled(can_combine)

        # Menu item enable/disable states
        self.edit_menu.entryconfig("Undo", state="normal" if self.history.can_undo and not busy else "disabled")
        self.edit_menu.entryconfig("Redo", state="normal" if self.history.can_redo and not busy else "disabled")
        self.edit_menu.entryconfig("Select All", state="normal" if has_items else "disabled")
        self.edit_menu.entryconfig("Remove Selected", state="normal" if has_sel and not busy else "disabled")
        self.edit_menu.entryconfig("Clear All", state="normal" if has_items and not busy else "disabled")
        self.file_menu.entryconfig("Combine & Save PDF…", state="normal" if can_combine else "disabled")
        self.file_menu.entryconfig(
            "Open Last Merged PDF",
            state="normal" if self.last_output_path and os.path.isfile(self.last_output_path) else "disabled",
        )

        # Update footer summary
        if not has_items:
            self.summary_label.configure(text="No files added")
            self.hint_label.configure(
                text=(
                    "Drop files from Explorer above or press Ctrl+O"
                    if self.dnd_available
                    else "Click Add Files or press Ctrl+O to begin"
                )
            )
            return

        total_bytes = sum(it.size_bytes or 0 for it in self.items)
        known_pages = [it.page_count for it in self.items if it.page_count is not None]
        err_count = sum(1 for it in self.items if it.error)
        pages_text = f"{sum(known_pages)} page{'s' if sum(known_pages) != 1 else ''}" if len(known_pages) == len(self.items) - err_count else "counting pages…"
        parts = [
            f"{len(self.items)} file{'s' if len(self.items) != 1 else ''}",
            pages_text,
            format_bytes(total_bytes),
        ]
        if self.selected_ids:
            parts.append(f"{len(self.selected_ids)} selected")
        if err_count:
            parts.append(f"{err_count} issue{'s' if err_count != 1 else ''}")
        self.summary_label.configure(text="  •  ".join(parts))

        if self.settings.view_mode == "grid":
            self.hint_label.configure(text="Drag cards to reorder • Double-click or Enter to preview • Ctrl+Z to undo")
        else:
            self.hint_label.configure(text="Alt+↑/↓ to reorder • Delete to remove selected • Ctrl+Z to undo")

    # ------------------------------------------------------------------
    # Adding, removing, sorting & reordering files
    # ------------------------------------------------------------------
    def add_files_dialog(self) -> None:
        if self._merging:
            return
        initial_dir = self.settings.last_open_dir if os.path.isdir(self.settings.last_open_dir) else None
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="Select PDF or image files",
            filetypes=FILE_DIALOG_TYPES,
            initialdir=initial_dir,
        )
        if paths:
            self.settings.last_open_dir = os.path.dirname(paths[0])
            self._save_settings()
            self.add_paths(list(paths))

    def add_folder_dialog(self) -> None:
        if self._merging:
            return
        initial_dir = self.settings.last_open_dir if os.path.isdir(self.settings.last_open_dir) else None
        folder = filedialog.askdirectory(
            parent=self.root,
            title="Select folder containing PDF or image files",
            initialdir=initial_dir,
        )
        if not folder:
            return
        self.settings.last_open_dir = folder
        self._save_settings()
        try:
            candidates = sorted(
                os.path.join(folder, name)
                for name in os.listdir(folder)
                if os.path.isfile(os.path.join(folder, name)) and is_supported_file(os.path.join(folder, name))
            )
        except OSError as exc:
            self.toast.show(f"Could not read folder: {exc.strerror or exc}", self.theme)
            return
        if not candidates:
            self.toast.show("No supported PDF or image files found in folder", self.theme)
            return
        self.add_paths(candidates)

    def _on_os_drop(self, event: tk.Event) -> str:
        self._set_drop_hover(False)
        if self._merging:
            return COPY
        data = getattr(event, "data", "") or ""
        try:
            raw_paths = list(self.root.tk.splitlist(data))
        except tk.TclError:
            raw_paths = [str(data).strip("{}")]
        expanded: list[str] = []
        for raw in raw_paths:
            path = str(raw).strip()
            if not path:
                continue
            try:
                if os.path.isdir(path):
                    for name in sorted(os.listdir(path)):
                        full = os.path.join(path, name)
                        if os.path.isfile(full) and is_supported_file(full):
                            expanded.append(full)
                elif os.path.isfile(path):
                    expanded.append(path)
            except OSError:
                continue
        if expanded:
            # Defer widget creation/inspection until the OLE <<Drop>> handler
            # has returned cleanly to Windows Shell / tkdnd.
            self.root.after(0, lambda paths=expanded: self.add_paths(paths))
        return COPY

    def add_paths(self, paths: list[str]) -> int:
        if self._merging:
            return 0
        self._cancel_drag()
        existing = {os.path.normcase(os.path.abspath(it.path)) for it in self.items}
        new_items: list[FileItem] = []
        skipped_unsupported = 0
        skipped_dupes = 0

        for raw in paths:
            try:
                if not os.path.isfile(raw):
                    continue
                if not is_supported_file(raw):
                    skipped_unsupported += 1
                    continue
                key = os.path.normcase(os.path.abspath(raw))
                if key in existing:
                    skipped_dupes += 1
                    continue
                existing.add(key)
                new_items.append(FileItem.from_path(raw))
            except OSError:
                continue

        if not new_items:
            if skipped_unsupported:
                self.toast.show(f"Skipped {skipped_unsupported} unsupported file(s)", self.theme)
            elif skipped_dupes:
                self.toast.show(f"All {skipped_dupes} file(s) are already in the list", self.theme)
            return 0

        label = f"Add {len(new_items)} file{'s' if len(new_items) != 1 else ''}"
        self._record_history(label)
        self.items.extend(new_items)
        self._render_workspace()

        for item in new_items:
            self.workers.submit(self._inspect_worker, item)

        msg = f"Added {len(new_items)} file{'s' if len(new_items) != 1 else ''}"
        if skipped_dupes:
            msg += f" ({skipped_dupes} duplicate{'s' if skipped_dupes != 1 else ''} skipped)"
        self.toast.show(msg, self.theme, action_text="Undo", action_cb=self.undo)
        return len(new_items)

    def _inspect_worker(self, item: FileItem) -> None:
        result = inspect_file(item)
        self.events.post("inspected", result)

    def remove_item(self, index: int) -> None:
        if self._merging or not (0 <= index < len(self.items)):
            return
        self._cancel_drag()
        name = self.items[index].name
        self._record_history(f"Remove {name}")
        removed = self.items.pop(index)
        self.selected_ids.discard(removed.item_id)
        self._render_workspace()
        self.toast.show(f"Removed {name}", self.theme, action_text="Undo", action_cb=self.undo)

    def remove_selected(self) -> None:
        if self._merging or not self.selected_ids:
            return
        self._cancel_drag()
        count = sum(1 for it in self.items if it.item_id in self.selected_ids)
        if not count:
            return
        label = f"Remove {count} file{'s' if count != 1 else ''}"
        self._record_history(label)
        self.items = [it for it in self.items if it.item_id not in self.selected_ids]
        self.selected_ids.clear()
        self._render_workspace()
        self.toast.show(f"Removed {count} file{'s' if count != 1 else ''}", self.theme, action_text="Undo", action_cb=self.undo)

    def clear_all(self) -> None:
        if self._merging or not self.items:
            return
        self._cancel_drag()
        if len(self.items) > 1:
            if not messagebox.askyesno(
                APP_NAME,
                f"Remove all {len(self.items)} files from the queue?\n(You can undo this with Ctrl+Z.)",
                parent=self.root,
            ):
                return
        count = len(self.items)
        self._record_history("Clear all")
        self.items.clear()
        self.selected_ids.clear()
        self._render_workspace()
        self.toast.show(f"Cleared {count} file{'s' if count != 1 else ''}", self.theme, action_text="Undo", action_cb=self.undo)

    def move_item(self, index: int, target: int, *, label: str = "Reorder files") -> None:
        if self._merging or not (0 <= index < len(self.items)):
            return
        self._cancel_drag()
        target = max(0, min(len(self.items) - 1, target))
        if index == target:
            return
        self._record_history(label)
        item = self.items.pop(index)
        self.items.insert(target, item)
        self._render_workspace()

    def move_selected(self, delta: int) -> None:
        if self._merging or not self.selected_ids or len(self.items) < 2:
            return
        self._cancel_drag()
        indices = sorted(i for i, it in enumerate(self.items) if it.item_id in self.selected_ids)
        if not indices:
            return
        if delta < 0 and indices[0] == 0:
            return
        if delta > 0 and indices[-1] == len(self.items) - 1:
            return
        self._record_history("Move up" if delta < 0 else "Move down")
        if delta < 0:
            for i in indices:
                self.items[i - 1], self.items[i] = self.items[i], self.items[i - 1]
        else:
            for i in reversed(indices):
                self.items[i + 1], self.items[i] = self.items[i], self.items[i + 1]
        self._render_workspace()

    def move_selected_to_edge(self, edge: int) -> None:
        if self._merging or not self.selected_ids or len(self.items) < 2:
            return
        self._cancel_drag()
        selected = [it for it in self.items if it.item_id in self.selected_ids]
        others = [it for it in self.items if it.item_id not in self.selected_ids]
        new_order = (selected + others) if edge == 0 else (others + selected)
        if [x.item_id for x in new_order] == [x.item_id for x in self.items]:
            return
        self._record_history("Move to start" if edge == 0 else "Move to end")
        self.items = new_order
        self._render_workspace()

    def _show_sort_popup(self) -> None:
        if len(self.items) < 2 or self._merging:
            return
        x = self.sort_btn.winfo_rootx()
        y = self.sort_btn.winfo_rooty() + self.sort_btn.winfo_height() + 2
        try:
            self.sort_menu.tk_popup(x, y)
        finally:
            self.sort_menu.grab_release()

    def sort_items(self, mode: str) -> None:
        if self._merging or len(self.items) < 2:
            return
        self._cancel_drag()
        before_ids = [it.item_id for it in self.items]
        key_labels = {
            "name_asc": "Sort by name (A→Z)",
            "name_desc": "Sort by name (Z→A)",
            "pages_desc": "Sort by pages",
            "size_desc": "Sort by size",
            "type": "Sort by type",
            "reverse": "Reverse order",
        }
        candidate = list(self.items)
        if mode == "name_asc":
            candidate.sort(key=lambda it: it.name.lower())
        elif mode == "name_desc":
            candidate.sort(key=lambda it: it.name.lower(), reverse=True)
        elif mode == "pages_desc":
            candidate.sort(key=lambda it: (it.page_count or 0), reverse=True)
        elif mode == "size_desc":
            candidate.sort(key=lambda it: (it.size_bytes or 0), reverse=True)
        elif mode == "type":
            candidate.sort(key=lambda it: (it.ext, it.name.lower()))
        elif mode == "reverse":
            candidate.reverse()
        else:
            return

        if [it.item_id for it in candidate] == before_ids:
            return
        label = key_labels[mode]
        self._record_history(label)
        self.items = candidate
        self._render_workspace()
        self.toast.show(label, self.theme, action_text="Undo", action_cb=self.undo)

    # ------------------------------------------------------------------
    # Selection & view navigation
    # ------------------------------------------------------------------
    def select_all(self) -> None:
        if not self.items:
            return
        self.selected_ids = {it.item_id for it in self.items}
        self._render_workspace()

    def _on_escape(self) -> None:
        if self._drag_index is not None or self._dragging:
            was_dragging = self._dragging
            self._cancel_drag(rerender=True)
            if was_dragging:
                self.toast.show("Reorder cancelled", self.theme, duration_ms=1400)
            return
        if self.selected_ids:
            self.selected_ids.clear()
            self._render_workspace()

    def _on_background_click(self, _event: tk.Event) -> None:
        if self.selected_ids:
            self.selected_ids.clear()
            self._render_workspace()

    def _select_item_at(self, index: int, event: tk.Event | None = None) -> None:
        if not (0 <= index < len(self.items)):
            return
        item_id = self.items[index].item_id
        ctrl = bool(event and (event.state & 0x0004))
        shift = bool(event and (event.state & 0x0001))

        if shift and self._anchor_id:
            ids = [it.item_id for it in self.items]
            if self._anchor_id in ids:
                a, b = ids.index(self._anchor_id), index
                lo, hi = min(a, b), max(a, b)
                self.selected_ids = set(ids[lo : hi + 1])
                self._render_workspace()
                return
        if ctrl:
            if item_id in self.selected_ids:
                self.selected_ids.discard(item_id)
            else:
                self.selected_ids.add(item_id)
            self._anchor_id = item_id
        else:
            self.selected_ids = {item_id}
            self._anchor_id = item_id
        self._render_workspace()

    def _nav_row_step(self) -> int:
        return self._last_cols if self.settings.view_mode == "grid" else 1

    def _navigate_selection(self, delta: int) -> None:
        if not self.items:
            return
        ids = [it.item_id for it in self.items]
        if self._anchor_id in ids:
            cur = ids.index(self._anchor_id)
        else:
            cur = -1 if delta > 0 else 0
        nxt = max(0, min(len(self.items) - 1, cur + delta))
        self.selected_ids = {self.items[nxt].item_id}
        self._anchor_id = self.items[nxt].item_id
        self._render_workspace()

    def set_view_mode(self, mode: str) -> None:
        if mode not in ("grid", "list") or self.settings.view_mode == mode:
            return
        self._cancel_drag()
        self.settings.view_mode = mode
        self._save_settings()
        self._apply_theme()
        self._render_workspace()

    # ------------------------------------------------------------------
    # Thumbnails & workspace rendering
    # ------------------------------------------------------------------
    def _get_thumb_photo(self, item_id: str, variant: str) -> "ImageTk.PhotoImage | None":
        if Image is None or ImageTk is None:
            return None
        key = (item_id, variant)
        if key in self._thumb_photo_cache:
            return self._thumb_photo_cache[key]
        png = self._thumb_png_cache.get(item_id)
        if not png:
            return None
        try:
            img = Image.open(io.BytesIO(png))
            box = THUMB_BOX if variant == "grid" else LIST_THUMB_BOX
            img.thumbnail(box, Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self._thumb_photo_cache[key] = photo
            return photo
        except Exception:
            return None

    def _sync_scrollregion(self, _event: tk.Event | None = None) -> None:
        if not self.canvas.winfo_exists():
            return
        bbox = self.canvas.bbox("all")
        if bbox:
            self.canvas.configure(scrollregion=(0, 0, bbox[2], bbox[3] + 16))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self._canvas_window, width=max(event.width, 320))
        if not self.items:
            size = (event.width, event.height)
            if size != self._empty_size:
                self._render_empty_state()
            return
        if self._drag_index is not None or self._dragging:
            self._pending_render = True
            return
        if self.settings.view_mode == "grid":
            new_cols = self._compute_cols(event.width)
            if new_cols != self._last_cols:
                if self._resize_job is not None:
                    try:
                        self.root.after_cancel(self._resize_job)
                    except Exception:
                        pass
                self._resize_job = self.root.after(45, self._render_workspace)

    def _compute_cols(self, width: int) -> int:
        usable = max(width - 36, CARD_WIDTH)
        return max(1, usable // (CARD_WIDTH + CARD_GAP))

    def _cancel_animations(self) -> None:
        for job_id in list(self._anim_jobs.values()):
            try:
                self.root.after_cancel(job_id)
            except Exception:
                pass
        self._anim_jobs.clear()
        self._anim.clear()

    def _clear_content(self) -> None:
        self._cancel_animations()
        self._empty_cta_frame = None
        for child in self.content_frame.winfo_children():
            child.destroy()

    def _render_workspace(self) -> None:
        self._resize_job = None
        if self._in_render or not self.root.winfo_exists():
            return
        if self._drag_index is not None or self._dragging:
            self._pending_render = True
            return
        self._in_render = True
        self._pending_render = False
        try:
            self._clear_content()
            self.canvas.delete("dropzone")
            self._empty_size = (0, 0)
            t = self.theme
            self.content_frame.configure(bg=t.bg_surface)
            self.canvas.configure(bg=t.drop_active_bg if self._drop_hover else t.bg_surface)

            if not self.items:
                self.canvas.itemconfigure(self._canvas_window, state="hidden")
                self._render_empty_state()
                self._update_action_states()
                return

            self.canvas.itemconfigure(self._canvas_window, state="normal")
            if self.settings.view_mode == "grid":
                self._render_grid_view()
            else:
                self._render_list_view()
            self._update_action_states()
            self.root.after_idle(self._sync_scrollregion)
        finally:
            self._in_render = False

    def _render_empty_state(self) -> None:
        self.canvas.delete("dropzone")
        self._empty_cta_frame = None
        t = self.theme
        cw = max(self.canvas.winfo_width(), 640)
        ch = max(self.canvas.winfo_height(), 380)
        self._empty_size = (self.canvas.winfo_width(), self.canvas.winfo_height())

        box_w = min(560, cw - 64)
        box_h = min(310, ch - 52)
        x1 = (cw - box_w) / 2
        y1 = (ch - box_h) / 2
        x2 = x1 + box_w
        y2 = y1 + box_h

        fill_bg = t.drop_active_bg if self._drop_hover else t.bg_subtle
        outline_col = t.accent if self._drop_hover else t.border_strong
        _draw_rounded_rect(
            self.canvas,
            x1,
            y1,
            x2,
            y2,
            20,
            fill=fill_bg,
            outline=outline_col,
            width=2,
            dash=(7, 5),
            tags=("dropzone", "dropzone_box"),
        )

        cx = cw / 2
        doc_icon = self.icons.get("doc", t.accent, 42)
        if doc_icon is not None:
            self.canvas.create_image(cx, y1 + 76, image=doc_icon, tags="dropzone")

        self.canvas.create_text(
            cx,
            y1 + 128,
            text="Release to add files" if self._drop_hover else "Drop PDF or image files here",
            fill=t.accent if self._drop_hover else t.text,
            font=(self.font_family, 15, "bold"),
            tags=("dropzone", "dropzone_title"),
        )
        self.canvas.create_text(
            cx,
            y1 + 156,
            text="Arrange pages smoothly, undo anytime, and combine offline into one PDF.",
            fill=t.text_secondary,
            font=(self.font_family, 9),
            tags="dropzone",
        )

        # Format pills
        formats = ("PDF", "JPG", "PNG", "BMP", "WEBP", "TIFF")
        pill_w, pill_gap = 46, 7
        total_w = len(formats) * pill_w + (len(formats) - 1) * pill_gap
        px = cx - total_w / 2
        py = y1 + 186
        for fmt in formats:
            is_pdf = fmt == "PDF"
            _draw_rounded_rect(
                self.canvas,
                px,
                py,
                px + pill_w,
                py + 22,
                6,
                fill=t.badge_pdf_bg if is_pdf else t.badge_img_bg,
                outline="",
                tags="dropzone",
            )
            self.canvas.create_text(
                px + pill_w / 2,
                py + 11,
                text=fmt,
                fill=t.badge_pdf_fg if is_pdf else t.badge_img_fg,
                font=(self.font_family, 8, "bold"),
                tags="dropzone",
            )
            px += pill_w + pill_gap

        cta_frame = tk.Frame(self.canvas, bg=fill_bg)
        self._empty_cta_frame = cta_frame
        FlatButton(
            cta_frame,
            text="Add Files",
            image=self.icons.get("plus", t.accent_text, 14),
            command=self.add_files_dialog,
            font=(self.font_family, 10, "bold"),
            padx=16,
            pady=8,
            bg=t.accent,
            fg=t.accent_text,
            hover_bg=t.accent_hover,
            border_color=t.accent,
        ).pack(side="left", padx=(0, 8))
        FlatButton(
            cta_frame,
            text="Add Folder",
            image=self.icons.get("folder", t.text, 14),
            command=self.add_folder_dialog,
            font=(self.font_family, 10, "bold"),
            padx=14,
            pady=8,
            bg=t.bg_surface,
            fg=t.text,
            hover_bg=t.bg_hover,
            border_color=t.border,
        ).pack(side="left")

        self.canvas.create_window(cx, y1 + 250, window=cta_frame, tags="dropzone")
        self.canvas.configure(scrollregion=(0, 0, cw, ch))

    def _render_grid_view(self) -> None:
        t = self.theme
        cw = max(self.canvas.winfo_width(), 760)
        cols = self._compute_cols(cw)
        self._last_cols = cols

        grid = tk.Frame(self.content_frame, bg=t.bg_surface, padx=18, pady=18)
        grid.pack(fill="both", expand=True)
        grid.bind("<Button-1>", self._on_background_click)
        self._grid_container = grid

        for idx, item in enumerate(self.items):
            selected = item.item_id in self.selected_ids
            border_col = t.danger if item.error else (t.accent if selected else t.border)
            card_bg = t.bg_selected if selected else t.bg_surface
            card = tk.Frame(
                grid,
                bg=card_bg,
                width=CARD_WIDTH,
                height=CARD_HEIGHT,
                highlightbackground=border_col,
                highlightcolor=border_col,
                highlightthickness=2 if (selected or item.error) else 1,
                cursor="hand2",
            )
            card.grid(row=idx // cols, column=idx % cols, padx=CARD_GAP // 2, pady=CARD_GAP // 2, sticky="n")
            card.grid_propagate(False)
            card.pack_propagate(False)
            card.card_index = idx  # type: ignore[attr-defined]

            # Card top row: #order + format pill
            top = tk.Frame(card, bg=card_bg)
            top.pack(fill="x", padx=9, pady=(8, 4))
            tk.Label(
                top,
                text=f"#{idx + 1}",
                font=(self.font_family, 8, "bold"),
                fg=t.accent if selected else t.text_secondary,
                bg=t.accent_soft if selected else t.bg_subtle,
                padx=6,
                pady=1,
            ).pack(side="left")

            badge_bg = t.badge_pdf_bg if item.is_pdf else t.badge_img_bg
            badge_fg = t.badge_pdf_fg if item.is_pdf else t.badge_img_fg
            if item.error:
                badge_bg, badge_fg = t.danger_soft, t.danger
            tk.Label(
                top,
                text="ERR" if item.error else item.kind_label,
                font=(self.font_family, 7, "bold"),
                fg=badge_fg,
                bg=badge_bg,
                padx=6,
                pady=1,
            ).pack(side="right")

            # Thumbnail box (crisp white sheet backing inside dark mode so PDFs read naturally)
            thumb_bg = "#FFFFFF" if (not item.error and self._get_thumb_photo(item.item_id, "grid") is not None) else t.bg_subtle
            thumb_frame = tk.Frame(
                card,
                bg=thumb_bg,
                height=136,
                highlightbackground=t.border,
                highlightthickness=1,
            )
            thumb_frame.pack(fill="x", padx=12, pady=(2, 6))
            thumb_frame.pack_propagate(False)

            photo = self._get_thumb_photo(item.item_id, "grid")
            if photo is not None:
                thumb_lbl = tk.Label(thumb_frame, image=photo, bg=thumb_bg, cursor="hand2")
                thumb_lbl.pack(expand=True)
            elif item.error:
                warn_icon = self.icons.get("warning", t.danger, 28)
                thumb_lbl = tk.Label(thumb_frame, image=warn_icon or "", text="" if warn_icon else "!", bg=thumb_bg, fg=t.danger)
                thumb_lbl.pack(expand=True)
            else:
                doc_icon = self.icons.get("doc", t.text_muted, 28)
                thumb_lbl = tk.Label(thumb_frame, image=doc_icon or "", text="" if doc_icon else "PDF", bg=thumb_bg, fg=t.text_muted)
                thumb_lbl.pack(expand=True)

            # Filename & metadata (pixel-measured truncation prevents clipping on any OS font)
            card_font = self._card_name_font
            display_name = item.name
            max_px = CARD_WIDTH - 22
            if card_font.measure(display_name) > max_px:
                for limit in range(len(display_name) - 1, 8, -1):
                    cand = truncate_middle(display_name, limit)
                    if card_font.measure(cand) <= max_px:
                        display_name = cand
                        break
            name_lbl = tk.Label(
                card,
                text=display_name,
                font=(self.font_family, 9, "bold"),
                fg=t.text,
                bg=card_bg,
                anchor="center",
            )
            name_lbl.pack(fill="x", padx=8)
            Tooltip(name_lbl, item.path, lambda: self.theme, self.font_family)

            meta_lbl = tk.Label(
                card,
                text=item.error if (item.error and len(item.error) <= 24) else item.meta_summary,
                font=(self.font_family, 8),
                fg=t.danger if item.error else t.text_muted,
                bg=card_bg,
            )
            meta_lbl.pack(pady=(1, 4))
            if item.error:
                Tooltip(meta_lbl, item.error, lambda: self.theme, self.font_family)

            # Action strip
            btns = tk.Frame(card, bg=card_bg)
            btns.pack(pady=(0, 6))
            action_specs = [
                ("eye", "Preview (Enter)", lambda i=idx: self.preview_index(i), True, t.text_secondary),
                ("left", "Move earlier", lambda i=idx: self.move_item(i, i - 1, label="Move earlier"), idx > 0, t.text_secondary),
                ("right", "Move later", lambda i=idx: self.move_item(i, i + 1, label="Move later"), idx < len(self.items) - 1, t.text_secondary),
                ("close", "Remove", lambda i=idx: self.remove_item(i), True, t.danger),
            ]
            for icon_name, tip_text, cmd, enabled, fg_col in action_specs:
                b = FlatButton(
                    btns,
                    image=self.icons.get(icon_name, fg_col if enabled else t.border_strong, 13),
                    command=cmd,
                    padx=7,
                    pady=3,
                    bg=t.bg_subtle if not selected else t.bg_surface,
                    hover_bg=t.danger_soft if icon_name == "close" else t.bg_hover,
                    disabled_bg=card_bg,
                    border_color=t.border,
                )
                b.set_enabled(enabled)
                b.pack(side="left", padx=2)
                b.bind_tooltip(tip_text, lambda: self.theme, self.font_family)

            # Bind drag/select/preview on card body widgets (excluding action buttons)
            drag_targets = [card, top, thumb_frame, thumb_lbl, name_lbl, meta_lbl]
            for w in drag_targets:
                w.bind("<ButtonPress-1>", lambda e, i=idx, c=card: self._start_drag(e, i, c))
                w.bind("<B1-Motion>", self._drag_motion)
                w.bind("<ButtonRelease-1>", lambda e, i=idx: self._end_drag(e, i))
                w.bind("<Double-Button-1>", lambda _e, i=idx: self.preview_index(i))

    def _render_list_view(self) -> None:
        t = self.theme
        wrap = tk.Frame(self.content_frame, bg=t.bg_surface, padx=16, pady=12)
        wrap.pack(fill="both", expand=True)

        # Header row (fixed pixel widths via pack geometry matching rows)
        hdr = tk.Frame(wrap, bg=t.bg_subtle, padx=10, pady=7, highlightbackground=t.border, highlightthickness=1)
        hdr.pack(fill="x", pady=(0, 6))
        tk.Label(hdr, text="#", width=3, anchor="w", font=(self.font_family, 8, "bold"), fg=t.text_muted, bg=t.bg_subtle).pack(side="left", padx=(2, 8))
        tk.Label(hdr, text="DOCUMENT", anchor="w", font=(self.font_family, 8, "bold"), fg=t.text_muted, bg=t.bg_subtle).pack(side="left", padx=(44, 0))

        # Fixed-width right columns mirrored in rows
        for text, width_px, anchor in [("ACTIONS", 174, "center"), ("SIZE", 76, "e"), ("PAGES", 82, "e"), ("TYPE", 56, "center")]:
            col = tk.Frame(hdr, bg=t.bg_subtle, width=width_px, height=18)
            col.pack(side="right", padx=6)
            col.pack_propagate(False)
            tk.Label(col, text=text, anchor=anchor, font=(self.font_family, 8, "bold"), fg=t.text_muted, bg=t.bg_subtle).pack(fill="both", expand=True)

        for idx, item in enumerate(self.items):
            selected = item.item_id in self.selected_ids
            row_bg = t.bg_selected if selected else (t.bg_surface if idx % 2 == 0 else t.bg_subtle)
            border_col = t.danger if item.error else (t.accent if selected else t.border)

            row = tk.Frame(wrap, bg=row_bg, padx=10, pady=6, highlightbackground=border_col, highlightthickness=1, cursor="hand2")
            row.pack(fill="x", pady=2)

            num_lbl = tk.Label(row, text=f"{idx + 1}", width=3, anchor="w", font=(self.font_family, 9, "bold"), fg=t.accent if selected else t.text_muted, bg=row_bg)
            num_lbl.pack(side="left", padx=(2, 8))

            # Fixed-size thumbnail slot so filenames always align vertically
            thumb_slot = tk.Frame(row, bg=row_bg, width=36, height=40)
            thumb_slot.pack(side="left", padx=(0, 10))
            thumb_slot.pack_propagate(False)
            photo = self._get_thumb_photo(item.item_id, "list")
            if photo is not None:
                thumb = tk.Label(thumb_slot, image=photo, bg="#FFFFFF", highlightbackground=t.border, highlightthickness=1)
            else:
                icon = self.icons.get("warning" if item.error else "doc", t.danger if item.error else t.text_muted, 18)
                thumb = tk.Label(thumb_slot, image=icon or "", text="", bg=row_bg)
            thumb.pack(expand=True)

            name_lbl = tk.Label(
                row,
                text=truncate_middle(item.name, 48),
                anchor="w",
                font=(self.font_family, 9, "bold"),
                fg=t.danger if item.error else t.text,
                bg=row_bg,
            )
            name_lbl.pack(side="left", fill="x", expand=True)
            Tooltip(name_lbl, item.error or item.path, lambda: self.theme, self.font_family)

            # Right-side action buttons in fixed 174px container matching header
            act_slot = tk.Frame(row, bg=row_bg, width=174, height=26)
            act_slot.pack(side="right", padx=6)
            act_slot.pack_propagate(False)
            act = tk.Frame(act_slot, bg=row_bg)
            act.pack(expand=True)
            for icon_name, tip_text, cmd, enabled, fg_col in [
                ("eye", "Preview", lambda i=idx: self.preview_index(i), True, t.text_secondary),
                ("first", "Move to top", lambda i=idx: self.move_item(i, 0, label="Move to start"), idx > 0, t.text_secondary),
                ("up", "Move up", lambda i=idx: self.move_item(i, i - 1, label="Move up"), idx > 0, t.text_secondary),
                ("down", "Move down", lambda i=idx: self.move_item(i, i + 1, label="Move down"), idx < len(self.items) - 1, t.text_secondary),
                ("last", "Move to bottom", lambda i=idx: self.move_item(i, len(self.items) - 1, label="Move to end"), idx < len(self.items) - 1, t.text_secondary),
                ("close", "Remove", lambda i=idx: self.remove_item(i), True, t.danger),
            ]:
                b = FlatButton(
                    act,
                    image=self.icons.get(icon_name, fg_col if enabled else t.border_strong, 13),
                    command=cmd,
                    padx=5,
                    pady=3,
                    bg=t.bg_surface,
                    hover_bg=t.danger_soft if icon_name == "close" else t.bg_hover,
                    disabled_bg=row_bg,
                    border_color=t.border,
                )
                b.set_enabled(enabled)
                b.pack(side="left", padx=2)
                b.bind_tooltip(tip_text, lambda: self.theme, self.font_family)

            size_slot = tk.Frame(row, bg=row_bg, width=76, height=24)
            size_slot.pack(side="right", padx=6)
            size_slot.pack_propagate(False)
            size_lbl = tk.Label(size_slot, text=item.size_label, anchor="e", font=(self.font_family, 9), fg=t.text_secondary, bg=row_bg)
            size_lbl.pack(fill="both", expand=True)

            pages_slot = tk.Frame(row, bg=row_bg, width=82, height=24)
            pages_slot.pack(side="right", padx=6)
            pages_slot.pack_propagate(False)
            pages_lbl = tk.Label(pages_slot, text=item.pages_label, anchor="e", font=(self.font_family, 9), fg=t.danger if item.error else t.text_secondary, bg=row_bg)
            pages_lbl.pack(fill="both", expand=True)

            type_slot = tk.Frame(row, bg=row_bg, width=56, height=24)
            type_slot.pack(side="right", padx=6)
            type_slot.pack_propagate(False)
            badge_bg = t.danger_soft if item.error else (t.badge_pdf_bg if item.is_pdf else t.badge_img_bg)
            badge_fg = t.danger if item.error else (t.badge_pdf_fg if item.is_pdf else t.badge_img_fg)
            pill = tk.Label(type_slot, text="ERR" if item.error else item.kind_label, width=6, font=(self.font_family, 7, "bold"), fg=badge_fg, bg=badge_bg, pady=2)
            pill.pack(expand=True)

            for w in (row, num_lbl, thumb_slot, thumb, name_lbl, size_slot, size_lbl, pages_slot, pages_lbl, type_slot, pill):
                w.bind("<Button-1>", lambda e, i=idx: self._select_item_at(i, e))
                w.bind("<Double-Button-1>", lambda _e, i=idx: self.preview_index(i))

    # ------------------------------------------------------------------
    # Acrobat-style drag-and-drop card reordering
    # ------------------------------------------------------------------
    def _cancel_drag(self, *, rerender: bool = False) -> None:
        had_state = self._drag_index is not None or self._dragging or self._drag_card is not None
        self._dragging = False
        self._drag_index = None
        self._drag_card = None
        self._drag_cards = []
        self._slots = []
        self._cancel_animations()
        if rerender and had_state:
            self._render_workspace()

    def _start_drag(self, event: tk.Event, index: int, card: tk.Frame) -> None:
        if self._merging or len(self.items) < 2 or not (0 <= index < len(self.items)):
            self._drag_index = None
            self._drag_card = None
            return
        if not card.winfo_exists():
            self._drag_index = None
            self._drag_card = None
            return
        self._drag_index = index
        self._drag_card = card
        self._drag_start = (event.x_root, event.y_root)
        self._dragging = False
        self._insert_at = index

    def _drag_motion(self, event: tk.Event) -> None:
        if self._drag_index is None or self._drag_card is None:
            return
        if not self._drag_card.winfo_exists():
            self._cancel_drag(rerender=True)
            return
        if not hasattr(self, "_grid_container") or not self._grid_container.winfo_exists():
            self._cancel_drag(rerender=True)
            return
        sx, sy = self._drag_start
        if not self._dragging and abs(event.x_root - sx) + abs(event.y_root - sy) < 6:
            return

        grid = self._grid_container
        try:
            if not self._dragging:
                cards = [c for c in grid.winfo_children() if hasattr(c, "card_index") and c.winfo_exists()]
                cards.sort(key=lambda c: c.card_index)  # type: ignore[attr-defined]
                if len(cards) < 2 or self._drag_index >= len(cards):
                    self._cancel_drag(rerender=self._pending_render)
                    return
                slots = [(c.winfo_x(), c.winfo_y(), c.winfo_width(), c.winfo_height()) for c in cards]
                if any(w <= 1 or h <= 1 for _x, _y, w, h in slots):
                    return
                self._dragging = True
                self._drag_cards = cards
                self._slots = slots
                # Freeze container height so switching from grid() to place() doesn't collapse scroll region
                gw, gh = grid.winfo_width(), grid.winfo_height()
                if gw > 1 and gh > 1:
                    grid.configure(width=gw, height=gh)
                    grid.pack_propagate(False)
                for pos, c in enumerate(cards):
                    c.grid_remove()
                    x, y, w, h = self._slots[pos]
                    c.place(x=x, y=y, width=w, height=h)
                self._drag_card.lift()
                self._drag_card.configure(highlightbackground=self.theme.accent, highlightthickness=2)
                ox, oy = self._slots[self._drag_index][0], self._slots[self._drag_index][1]
                self._grab = (
                    sx - grid.winfo_rootx() - ox,
                    sy - grid.winfo_rooty() - oy,
                )
                self._cancel_animations()

            if not self._slots or self._drag_index >= len(self._slots):
                self._cancel_drag(rerender=True)
                return

            px = event.x_root - grid.winfo_rootx() - self._grab[0]
            py = event.y_root - grid.winfo_rooty() - self._grab[1]
            w, h = self._slots[self._drag_index][2], self._slots[self._drag_index][3]
            self._drag_card.place(x=px, y=py, width=w, height=h)

            cx, cy = px + w // 2, py + h // 2
            target = min(
                range(len(self._slots)),
                key=lambda i: (self._slots[i][0] + self._slots[i][2] // 2 - cx) ** 2
                + (self._slots[i][1] + self._slots[i][3] // 2 - cy) ** 2,
            )
            if target != self._insert_at:
                self._insert_at = target
                order = [i for i in range(len(self._drag_cards)) if i != self._drag_index]
                order.insert(target, self._drag_index)
                for slot, card_i in enumerate(order):
                    if card_i == self._drag_index or card_i >= len(self._drag_cards):
                        continue
                    self._slide_to(self._drag_cards[card_i], self._slots[slot][0], self._slots[slot][1])
        except tk.TclError:
            self._cancel_drag(rerender=True)

    def _slide_to(self, card: tk.Widget, tx: int, ty: int) -> None:
        token = object()
        prev_job = self._anim_jobs.pop(card, None)
        if prev_job is not None:
            try:
                self.root.after_cancel(prev_job)
            except Exception:
                pass
        self._anim[card] = token

        def step() -> None:
            self._anim_jobs.pop(card, None)
            if not self._dragging or self._anim.get(card) is not token:
                return
            try:
                if not card.winfo_exists() or not self.root.winfo_exists():
                    return
                x, y = card.winfo_x(), card.winfo_y()
                dx, dy = tx - x, ty - y
                if abs(dx) <= 2 and abs(dy) <= 2:
                    card.place(x=tx, y=ty)
                    return
                card.place(x=int(x + dx * 0.35), y=int(y + dy * 0.35))
                self._anim_jobs[card] = self.root.after(16, step)
            except tk.TclError:
                return

        step()

    def _end_drag(self, event: tk.Event, index: int) -> None:
        if self._dragging:
            src, target = self._drag_index, self._insert_at
            self._cancel_drag(rerender=False)
            if src is not None and src != target and 0 <= src < len(self.items) and 0 <= target < len(self.items):
                self._record_history("Reorder files")
                item = self.items.pop(src)
                self.items.insert(target, item)
            self._render_workspace()
            return
        self._drag_index = None
        self._drag_card = None
        self._select_item_at(index, event)

    # ------------------------------------------------------------------
    # Preview, merge (background + cancel), and dialogs
    # ------------------------------------------------------------------
    def preview_selected(self) -> None:
        if not self.selected_ids:
            return
        for idx, it in enumerate(self.items):
            if it.item_id in self.selected_ids:
                self.preview_index(idx)
                return

    def preview_index(self, index: int) -> None:
        if not (0 <= index < len(self.items)):
            return
        PreviewViewer(
            self.root,
            self.items[index],
            theme=self.theme,
            font_family=self.font_family,
            icons=self.icons,
        )

    def start_merge(self) -> None:
        if self._merging:
            return
        if not self.items:
            self.toast.show("Add at least one file before combining", self.theme)
            return

        bad = [it for it in self.items if it.error]
        if bad:
            names = "\n".join(f"• {it.name}: {it.error}" for it in bad[:5])
            messagebox.showerror(
                APP_NAME,
                f"Cannot combine because {len(bad)} file(s) have errors:\n\n{names}\n\nRemove them and try again.",
                parent=self.root,
            )
            return

        default_name = f"Combined_{datetime.date.today().isoformat()}.pdf"
        initial_dir = self.settings.last_save_dir if os.path.isdir(self.settings.last_save_dir) else None
        out = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save combined PDF",
            defaultextension=".pdf",
            filetypes=[("PDF document", "*.pdf")],
            initialfile=default_name,
            initialdir=initial_dir,
        )
        if not out:
            return
        self.settings.last_save_dir = os.path.dirname(out)
        self._save_settings()
        self.run_merge_to(out)

    def run_merge_to(self, output_path: str) -> None:
        """Start background merge job to output_path with modal progress and cancel."""
        snapshot = list(self.items)
        self._merging = True
        self._cancel_event = threading.Event()
        self._update_action_states()

        self._progress_modal = ProgressModal(
            self.root,
            theme=self.theme,
            font_family=self.font_family,
            total_files=len(snapshot),
            on_cancel=self._cancel_merge,
        )

        cancel_event = self._cancel_event

        def worker() -> None:
            try:
                result = merge_files(
                    snapshot,
                    output_path,
                    cancel_event=cancel_event,
                    progress_cb=lambda p: self.events.post("merge_progress", p),
                )
                self.events.post("merge_done", result)
            except MergeCancelledError:
                self.events.post("merge_cancelled", None)
            except Exception as exc:
                self.events.post("merge_error", str(exc))

        self.workers.start_thread(worker, name="pdf-merge")

    def _cancel_merge(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()

    def _open_last_output(self) -> None:
        if self.last_output_path and os.path.isfile(self.last_output_path):
            open_path_in_os(self.last_output_path)

    def show_shortcuts(self) -> None:
        ShortcutsDialog(self.root, theme=self.theme, font_family=self.font_family)

    def show_about(self) -> None:
        AboutDialog(self.root, theme=self.theme, font_family=self.font_family)

    # ------------------------------------------------------------------
    # Thread-safe event loop polling & shutdown
    # ------------------------------------------------------------------
    def _poll_events(self) -> None:
        if not self.root.winfo_exists():
            return
        self._batch_dirty = False
        self.events.drain(self._handle_event, max_items=40)
        if self._batch_dirty:
            self._batch_dirty = False
            if self._drag_index is not None or self._dragging:
                self._pending_render = True
            else:
                self._render_workspace()
        if self.root.winfo_exists():
            self._poll_id = self.root.after(40, self._poll_events)

    def _handle_event(self, kind: str, payload) -> None:
        if kind == "inspected":
            result: InspectionResult = payload
            matched = False
            for it in self.items:
                if it.item_id == result.item_id:
                    it.size_bytes = result.size_bytes
                    it.page_count = result.page_count
                    it.width = result.width
                    it.height = result.height
                    it.error = result.error
                    it.inspected = True
                    matched = True
                    break
            if result.thumbnail_png:
                self._thumb_png_cache[result.item_id] = result.thumbnail_png
                self._thumb_photo_cache.pop((result.item_id, "grid"), None)
                self._thumb_photo_cache.pop((result.item_id, "list"), None)
            if matched:
                # Coalesce multiple finished inspections into one render per poll tick.
                self._batch_dirty = True
        elif kind == "merge_progress":
            progress: MergeProgress = payload
            if self._progress_modal is not None:
                self._progress_modal.update_progress(progress)
        elif kind == "merge_done":
            result_m: MergeResult = payload
            self._finish_merge_ui()
            self.last_output_path = result_m.output_path
            self._update_action_states()
            self.toast.show(f"Saved {result_m.total_pages} page(s) to {os.path.basename(result_m.output_path)}", self.theme)
            MergeCompleteDialog(self.root, theme=self.theme, font_family=self.font_family, result=result_m)
        elif kind == "merge_cancelled":
            self._finish_merge_ui()
            self.toast.show("Merge cancelled — no output file was written", self.theme)
        elif kind == "merge_error":
            self._finish_merge_ui()
            messagebox.showerror(APP_NAME, f"Could not combine files:\n\n{payload}", parent=self.root)

    def _finish_merge_ui(self) -> None:
        self._merging = False
        self._cancel_event = None
        if self._progress_modal is not None:
            self._progress_modal.close()
            self._progress_modal = None
        self._update_action_states()

    def _save_settings(self) -> None:
        if not self._enable_persistence:
            return
        save_settings(self.settings, self._settings_path)

    def shutdown(self) -> None:
        """Stop timers and worker threads cleanly (safe to call from tests)."""
        self._cancel_drag(rerender=False)
        if hasattr(self, "toast"):
            self.toast.hide()
        if self._cancel_event is not None:
            self._cancel_event.set()
        if self._poll_id is not None:
            try:
                self.root.after_cancel(self._poll_id)
            except Exception:
                pass
            self._poll_id = None
        if self._resize_job is not None:
            try:
                self.root.after_cancel(self._resize_job)
            except Exception:
                pass
            self._resize_job = None
        self.workers.shutdown()

    def _on_close(self) -> None:
        try:
            geom = self.root.geometry().split("+")[0]
            if "x" in geom:
                self.settings.window_geometry = geom
            self._save_settings()
        except Exception:
            pass
        self.shutdown()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
