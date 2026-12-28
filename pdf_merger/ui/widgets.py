"""Reusable themed widgets: FlatButton, Tooltip, and ToastBanner."""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from pdf_merger.theme import Theme


class Tooltip:
    """Lightweight delayed hover tooltip styled with the active theme."""

    def __init__(self, widget: tk.Widget, text_or_fn: str | Callable[[], str], theme_getter: Callable[[], Theme], font_family: str) -> None:
        self.widget = widget
        self._text = text_or_fn
        self._get_theme = theme_getter
        self._font_family = font_family
        self._after_id: str | None = None
        self._tip: tk.Toplevel | None = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def set_text(self, text_or_fn: str | Callable[[], str]) -> None:
        self._text = text_or_fn

    def _schedule(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        self._after_id = self.widget.after(420, self._show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self) -> None:
        self._after_id = None
        try:
            if not self.widget.winfo_exists():
                return
            text = self._text() if callable(self._text) else self._text
            if not text:
                return
            self._hide()
            theme = self._get_theme()
            x = self.widget.winfo_rootx() + min(self.widget.winfo_width() // 2, 40)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.wm_geometry(f"+{x}+{y}")
            try:
                tip.attributes("-topmost", True)
            except Exception:
                pass
            frame = tk.Frame(tip, bg=theme.toast_bg, padx=8, pady=4, highlightbackground=theme.border_strong, highlightthickness=1)
            frame.pack()
            tk.Label(frame, text=text, bg=theme.toast_bg, fg=theme.toast_fg, font=(self._font_family, 9), justify="left").pack()
            self._tip = tip
        except tk.TclError:
            self._hide()

    def _hide(self, _event: tk.Event | None = None) -> None:
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None

    def _on_destroy(self, _event: tk.Event | None = None) -> None:
        self._hide()


class FlatButton(tk.Frame):
    """Crisp flat button with border, hover state, icon+text, and disabled styling."""

    def __init__(
        self,
        master: tk.Widget,
        *,
        text: str = "",
        image: tk.PhotoImage | None = None,
        command: Callable[[], None] | None = None,
        font: tuple | None = None,
        padx: int = 10,
        pady: int = 6,
        bg: str = "#FFFFFF",
        fg: str = "#1F2328",
        hover_bg: str = "#EDF2F7",
        active_bg: str | None = None,
        disabled_fg: str = "#9AA0A6",
        disabled_bg: str | None = None,
        border_color: str = "#E0E4EA",
        border_width: int = 1,
        compound: str = "left",
        cursor: str = "hand2",
        anchor: str = "center",
    ) -> None:
        self._command = command
        self._enabled = True
        self._hovered = False
        self._bg = bg
        self._fg = fg
        self._hover_bg = hover_bg
        self._active_bg = active_bg or hover_bg
        self._disabled_fg = disabled_fg
        self._disabled_bg = disabled_bg or bg
        self._border_color = border_color
        self._cursor = cursor

        super().__init__(
            master,
            bg=bg,
            highlightbackground=border_color,
            highlightcolor=border_color,
            highlightthickness=border_width,
            cursor=cursor,
        )
        self._label = tk.Label(
            self,
            text=text,
            image=image if image is not None else "",
            compound=compound if (image is not None and text) else "none",
            font=font,
            bg=bg,
            fg=fg,
            padx=padx,
            pady=pady,
            anchor=anchor,
            cursor=cursor,
        )
        self._image_ref = image
        self._label.pack(fill="both", expand=True)

        for w in (self, self._label):
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<ButtonPress-1>", self._on_press)
            w.bind("<ButtonRelease-1>", self._on_release)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self._render_state(pressed=False)

    def configure_appearance(
        self,
        *,
        text: str | None = None,
        image: tk.PhotoImage | None | object = ...,
        bg: str | None = None,
        fg: str | None = None,
        hover_bg: str | None = None,
        active_bg: str | None = None,
        disabled_fg: str | None = None,
        disabled_bg: str | None = None,
        border_color: str | None = None,
        border_width: int | None = None,
        font: tuple | None = None,
    ) -> None:
        if bg is not None:
            self._bg = bg
        if fg is not None:
            self._fg = fg
        if hover_bg is not None:
            self._hover_bg = hover_bg
        if active_bg is not None:
            self._active_bg = active_bg
        if disabled_fg is not None:
            self._disabled_fg = disabled_fg
        if disabled_bg is not None:
            self._disabled_bg = disabled_bg
        if border_color is not None:
            self._border_color = border_color
        if border_width is not None:
            self.configure(highlightthickness=border_width)
        if text is not None:
            self._label.configure(text=text)
        if image is not ...:
            self._image_ref = image
            has_text = bool(self._label.cget("text"))
            self._label.configure(
                image=image if image is not None else "",
                compound="left" if (image is not None and has_text) else "none",
            )
        elif text is not None:
            has_img = self._image_ref is not None
            self._label.configure(compound="left" if (has_img and bool(text)) else "none")
        if font is not None:
            self._label.configure(font=font)
        self._render_state(pressed=False)

    def _render_state(self, *, pressed: bool) -> None:
        if not self._enabled:
            bg = self._disabled_bg
            fg = self._disabled_fg
            cur = "arrow"
        elif pressed:
            bg = self._active_bg
            fg = self._fg
            cur = self._cursor
        elif self._hovered:
            bg = self._hover_bg
            fg = self._fg
            cur = self._cursor
        else:
            bg = self._bg
            fg = self._fg
            cur = self._cursor
        try:
            if not self.winfo_exists() or not self._label.winfo_exists():
                return
            self.configure(bg=bg, highlightbackground=self._border_color, cursor=cur)
            self._label.configure(bg=bg, fg=fg, cursor=cur)
        except tk.TclError:
            pass

    def _on_enter(self, _event: tk.Event) -> None:
        self._hovered = True
        self._render_state(pressed=False)

    def _on_leave(self, _event: tk.Event) -> None:
        self._hovered = False
        self._render_state(pressed=False)

    def _on_press(self, _event: tk.Event) -> None:
        if self._enabled:
            self._render_state(pressed=True)

    def _on_release(self, event: tk.Event) -> None:
        if not self._enabled:
            return
        try:
            if not self.winfo_exists():
                return
            inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        except tk.TclError:
            return
        self._render_state(pressed=False)
        if inside and self._command is not None:
            self._command()

    def bind_tooltip(self, text_or_fn: str | Callable[[], str], theme_getter: Callable[[], Theme], font_family: str) -> Tooltip:
        tip = Tooltip(self, text_or_fn, theme_getter, font_family)
        Tooltip(self._label, text_or_fn, theme_getter, font_family)
        return tip


class ToastBanner(tk.Frame):
    """Subtle transient bottom notification pill with an optional Undo/action link."""

    def __init__(self, master: tk.Widget, font_family: str) -> None:
        super().__init__(master, highlightthickness=1, padx=14, pady=8)
        self._font_family = font_family
        self._after_id: str | None = None
        self._action_cb: Callable[[], None] | None = None

        self._msg_label = tk.Label(self, text="", font=(font_family, 9, "bold"))
        self._msg_label.pack(side="left")

        self._action_label = tk.Label(self, text="", font=(font_family, 9, "bold", "underline"), cursor="hand2")
        self._action_label.bind("<Button-1>", self._invoke_action)

    def show(
        self,
        message: str,
        theme: Theme,
        *,
        action_text: str | None = None,
        action_cb: Callable[[], None] | None = None,
        duration_ms: int = 3400,
    ) -> None:
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

        self.configure(bg=theme.toast_bg, highlightbackground=theme.border_strong)
        self._msg_label.configure(text=message, bg=theme.toast_bg, fg=theme.toast_fg)
        self._action_cb = action_cb

        if action_text and action_cb:
            self._action_label.configure(
                text=action_text,
                bg=theme.toast_bg,
                fg="#93C5FD" if not theme.is_dark else theme.accent,
            )
            self._action_label.pack(side="left", padx=(12, 0))
        else:
            self._action_label.pack_forget()

        self.place(relx=0.5, rely=1.0, anchor="s", y=-64)
        self.lift()
        self._after_id = self.after(duration_ms, self.hide)

    def _invoke_action(self, _event: tk.Event) -> None:
        cb = self._action_cb
        self.hide()
        if cb is not None:
            cb()

    def hide(self) -> None:
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        try:
            if self.winfo_exists():
                self.place_forget()
        except tk.TclError:
            pass
