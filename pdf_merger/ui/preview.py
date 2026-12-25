"""Full-featured PDF & image preview window with zoom, rotate, and keyboard navigation."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

try:
    from PIL import ImageTk
except Exception:  # pragma: no cover
    ImageTk = None

from pdf_merger.icons import IconCache
from pdf_merger.models import FileItem
from pdf_merger.pdf_engine import render_preview_page
from pdf_merger.theme import Theme, apply_windows_titlebar_theme
from pdf_merger.ui.widgets import FlatButton


class PreviewViewer(tk.Toplevel):
    """Themed multi-page document viewer with page jump, zoom, fit-width, and rotation."""

    def __init__(
        self,
        parent: tk.Misc,
        item: FileItem,
        *,
        theme: Theme,
        font_family: str,
        icons: IconCache,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self._theme = theme
        self._font_family = font_family
        self._icons = icons
        self._page = 0
        self._total = item.page_count or 1
        self._zoom = 1.0
        self._rotation = 0
        self._photo: "ImageTk.PhotoImage | None" = None

        self.title(f"Preview — {item.name}")
        self.geometry("940x780")
        self.minsize(560, 440)
        self.configure(bg=theme.bg_app)
        self.transient(parent)
        apply_windows_titlebar_theme(self, theme.is_dark)

        # Header
        header = tk.Frame(self, bg=theme.bg_header, padx=16, pady=10, highlightbackground=theme.border, highlightthickness=1)
        header.pack(fill="x")

        tk.Label(
            header,
            text=item.name,
            font=(font_family, 11, "bold"),
            fg=theme.text,
            bg=theme.bg_header,
        ).pack(side="left")

        badge_bg = theme.badge_pdf_bg if item.is_pdf else theme.badge_img_bg
        badge_fg = theme.badge_pdf_fg if item.is_pdf else theme.badge_img_fg
        tk.Label(
            header,
            text=f" {item.kind_label} ",
            font=(font_family, 8, "bold"),
            fg=badge_fg,
            bg=badge_bg,
            padx=4,
            pady=2,
        ).pack(side="left", padx=(10, 0))

        self._meta_label = tk.Label(
            header,
            text=item.meta_summary,
            font=(font_family, 9),
            fg=theme.text_muted,
            bg=theme.bg_header,
        )
        self._meta_label.pack(side="right")

        # Main scrollable canvas area
        body = tk.Frame(self, bg=theme.bg_app)
        body.pack(fill="both", expand=True)

        self._canvas = tk.Canvas(body, bg=theme.bg_app, highlightthickness=0)
        vs = ttk.Scrollbar(body, orient="vertical", command=self._canvas.yview, style="App.Vertical.TScrollbar")
        hs = ttk.Scrollbar(body, orient="horizontal", command=self._canvas.xview, style="App.Horizontal.TScrollbar")
        self._canvas.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)

        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        self._canvas.pack(side="left", fill="both", expand=True)

        # Bottom control toolbar
        bar = tk.Frame(self, bg=theme.bg_header, padx=14, pady=9, highlightbackground=theme.border, highlightthickness=1)
        bar.pack(fill="x")

        btn_kwargs = dict(
            font=(font_family, 9, "bold"),
            padx=10,
            pady=5,
            bg=theme.bg_subtle,
            fg=theme.text,
            hover_bg=theme.bg_hover,
            disabled_fg=theme.text_muted,
            border_color=theme.border,
        )

        self._prev_btn = FlatButton(bar, text="Prev", image=icons.get("left", theme.text, 14), command=lambda: self._step_page(-1), **btn_kwargs)
        self._prev_btn.pack(side="left")

        self._page_var = tk.StringVar(value="1")
        page_entry = tk.Entry(
            bar,
            textvariable=self._page_var,
            width=4,
            justify="center",
            font=(font_family, 9, "bold"),
            bg=theme.bg_surface,
            fg=theme.text,
            insertbackground=theme.text,
            relief="flat",
            highlightbackground=theme.border_strong,
            highlightthickness=1,
        )
        page_entry.pack(side="left", padx=(8, 4), ipady=3)
        page_entry.bind("<Return>", self._jump_page)

        self._total_label = tk.Label(bar, text=f"/ {self._total}", font=(font_family, 9), fg=theme.text_secondary, bg=theme.bg_header)
        self._total_label.pack(side="left", padx=(0, 8))

        self._next_btn = FlatButton(bar, text="Next", image=icons.get("right", theme.text, 14), command=lambda: self._step_page(1), **btn_kwargs)
        self._next_btn.pack(side="left")

        # Spacer divider
        tk.Frame(bar, bg=theme.border, width=1, height=22).pack(side="left", padx=14)

        FlatButton(bar, image=icons.get("zoom_out", theme.text, 16), command=lambda: self._set_zoom(self._zoom - 0.2), **{**btn_kwargs, "padx": 7}).pack(side="left")
        self._zoom_label = tk.Label(bar, text="100%", width=5, font=(font_family, 9, "bold"), fg=theme.text, bg=theme.bg_header)
        self._zoom_label.pack(side="left", padx=4)
        FlatButton(bar, image=icons.get("zoom_in", theme.text, 16), command=lambda: self._set_zoom(self._zoom + 0.2), **{**btn_kwargs, "padx": 7}).pack(side="left")
        FlatButton(bar, text="Fit Width", command=self._fit_width, **btn_kwargs).pack(side="left", padx=(6, 0))
        FlatButton(bar, text="100%", command=lambda: self._set_zoom(1.0), **btn_kwargs).pack(side="left", padx=(6, 0))
        FlatButton(bar, text="Rotate", image=icons.get("rotate", theme.text, 14), command=self._rotate, **btn_kwargs).pack(side="left", padx=(10, 0))

        FlatButton(
            bar,
            text="Close",
            command=self.destroy,
            font=(font_family, 9, "bold"),
            padx=14,
            pady=5,
            bg=theme.accent,
            fg=theme.accent_text,
            hover_bg=theme.accent_hover,
            border_color=theme.accent,
        ).pack(side="right")

        # Bind keyboard and scroll interactions
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Left>", lambda _e: self._on_nav_key(_e, -1))
        self.bind("<Prior>", lambda _e: self._step_page(-1))
        self.bind("<Right>", lambda _e: self._on_nav_key(_e, 1))
        self.bind("<Next>", lambda _e: self._step_page(1))
        self.bind("<plus>", lambda _e: self._set_zoom(self._zoom + 0.2))
        self.bind("<equal>", lambda _e: self._set_zoom(self._zoom + 0.2))
        self.bind("<minus>", lambda _e: self._set_zoom(self._zoom - 0.2))
        self.bind("<0>", lambda _e: self._set_zoom(1.0))
        self.bind("<r>", lambda _e: self._rotate())

        self._canvas.bind("<MouseWheel>", self._on_wheel)
        self._canvas.bind("<Button-4>", lambda e: self._on_linux_wheel(e, -1))
        self._canvas.bind("<Button-5>", lambda e: self._on_linux_wheel(e, 1))
        self._canvas.bind("<Configure>", lambda _e: self._recenter_if_small())

        self.render()

    def _on_nav_key(self, event: tk.Event, delta: int) -> None:
        if isinstance(event.widget, tk.Entry):
            return
        self._step_page(delta)

    def _on_wheel(self, event: tk.Event) -> None:
        ctrl = bool(event.state & 0x0004)
        if ctrl:
            self._set_zoom(self._zoom + (0.15 if event.delta > 0 else -0.15))
        else:
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_linux_wheel(self, event: tk.Event, direction: int) -> None:
        ctrl = bool(event.state & 0x0004)
        if ctrl:
            self._set_zoom(self._zoom + (-0.15 * direction))
        else:
            self._canvas.yview_scroll(direction * 3, "units")

    def _step_page(self, delta: int) -> None:
        new_page = max(0, min(self._total - 1, self._page + delta))
        if new_page != self._page:
            self._page = new_page
            self.render()

    def _jump_page(self, _event: tk.Event) -> None:
        try:
            target = int(self._page_var.get().strip()) - 1
        except ValueError:
            self._page_var.set(str(self._page + 1))
            return
        self._page = max(0, min(self._total - 1, target))
        self.render()
        self._canvas.focus_set()

    def _set_zoom(self, zoom: float) -> None:
        clamped = round(max(0.25, min(3.0, zoom)), 2)
        if clamped != self._zoom:
            self._zoom = clamped
            self.render()

    def _fit_width(self) -> None:
        canvas_w = max(self._canvas.winfo_width() - 48, 200)
        base_w = self.item.width or 600
        divisor = (base_w * 1.4) if self.item.is_pdf else base_w
        if self._rotation % 180 == 90 and self.item.height:
            divisor = (self.item.height * 1.4) if self.item.is_pdf else self.item.height
        self._set_zoom(canvas_w / max(divisor, 1))

    def _rotate(self) -> None:
        self._rotation = (self._rotation + 90) % 360
        self.render()

    def _recenter_if_small(self) -> None:
        if self._photo is None:
            return
        cw = max(self._canvas.winfo_width(), self._photo.width() + 40)
        x = max(20, (cw - self._photo.width()) // 2)
        items = self._canvas.find_withtag("page_img")
        if items:
            self._canvas.coords(items[0], x, 20)
            shadow = self._canvas.find_withtag("page_shadow")
            if shadow:
                self._canvas.coords(shadow[0], x + 4, 24, x + self._photo.width() + 4, 24 + self._photo.height())
            self._canvas.configure(scrollregion=(0, 0, max(cw, self._photo.width() + 40), self._photo.height() + 48))

    def render(self) -> None:
        try:
            img, total = render_preview_page(
                self.item,
                page_index=self._page,
                zoom=self._zoom,
                rotation=self._rotation,
            )
            self._total = total
            self._page = max(0, min(self._page, total - 1))
            self._page_var.set(str(self._page + 1))
            self._total_label.configure(text=f"/ {total}")
            self._zoom_label.configure(text=f"{int(round(self._zoom * 100))}%")
            self._prev_btn.set_enabled(self._page > 0)
            self._next_btn.set_enabled(self._page < total - 1)

            self._photo = ImageTk.PhotoImage(img)
            self._canvas.delete("all")
            cw = max(self._canvas.winfo_width(), img.width + 40)
            x = max(20, (cw - img.width) // 2)
            self._canvas.create_rectangle(
                x + 4,
                24,
                x + img.width + 4,
                24 + img.height,
                fill=self._theme.shadow,
                outline="",
                tags="page_shadow",
            )
            self._canvas.create_image(x, 20, anchor="nw", image=self._photo, tags="page_img")
            vw = self._canvas.winfo_width()
            sr_w = max(vw, img.width + 40) if img.width + 40 > vw else vw
            self._canvas.configure(scrollregion=(0, 0, sr_w, img.height + 48))
        except Exception as exc:
            self._canvas.delete("all")
            self._canvas.create_text(
                max(self._canvas.winfo_width() // 2, 240),
                180,
                text=f"Could not preview file:\n{exc}",
                fill=self._theme.danger,
                font=(self._font_family, 11),
                justify="center",
            )
            self._prev_btn.set_enabled(False)
            self._next_btn.set_enabled(False)
