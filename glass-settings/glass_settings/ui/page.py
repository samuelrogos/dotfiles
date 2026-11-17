"""Base class for the settings pages."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .widgets import CENTER, H, V, box, button, label, margins


class Page(Gtk.Box):
    key = ""          # sidebar id, also the --page name
    title = ""
    subtitle = ""
    icon_name = "gear-six"
    tile = ""         # sidebar tile colour class suffix

    def __init__(self, win) -> None:
        super().__init__(orientation=V)
        self.win = win
        self.set_hexpand(True)
        self.set_vexpand(True)

        header = box(H, 12)
        margins(header, top=22, end=18, bottom=10, start=26)
        titles = box(V, 2, hexpand=True, valign=CENTER)
        self._title = label(self.title, ["page-title"])
        self._subtitle = label(self.subtitle, ["page-subtitle"], ellipsize=True)
        titles.append(self._title)
        titles.append(self._subtitle)
        self.actions = box(H, 10, valign=CENTER)
        close = button(icon_name="x", css=["ghost", "close"], tooltip="Close (Esc)", on_click=lambda *_: win.close())
        header.append(titles)
        header.append(self.actions)
        header.append(close)

        handle = Gtk.WindowHandle()  # drag the window by its header
        handle.set_child(header)
        self.append(handle)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_vexpand(True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content = box(V, 16)
        margins(self.content, top=6, end=24, bottom=34, start=26)
        self.scroll.set_child(self.content)
        self.append(self.scroll)

    def set_subtitle(self, text: str) -> None:
        self._subtitle.set_text(text)

    def toast(self, text: str, error: bool = False) -> None:
        self.win.toast(text, error)

    # Called by the window when the page becomes (in)visible: start/stop polling here.
    def on_show(self) -> None:
        pass

    def on_hide(self) -> None:
        pass
