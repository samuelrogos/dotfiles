"""The application window: a glass sidebar plus one page at a time."""

from __future__ import annotations

import sys
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import APP_ID, APP_NAME, paths
from . import style
from .page import Page
from .page_about import AboutPage
from .page_animations import AnimationsPage
from .page_options import AppearancePage, InputPage
from .page_power import PowerPage
from .page_shortcuts import ShortcutsPage
from .page_bluetooth import BluetoothPage
from .page_sound import SoundPage
from .page_wallpaper import WallpaperPage
from .page_waybar import WaybarPage
from .page_wifi import WifiPage
from .widgets import CENTER, H, V, Toaster, box, icon, label, margins

PAGE_CLASSES = (WifiPage, BluetoothPage, SoundPage, WallpaperPage, AppearancePage, AnimationsPage, WaybarPage, InputPage, PowerPage, ShortcutsPage, AboutPage)
MIN_GTK = (4, 10)   # Gtk.FileDialog

_style_installed = False


def install_style() -> None:
    """Load the stylesheet and the bundled icons for the whole app."""
    global _style_installed
    if _style_installed:
        return
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    css = style.css_text()
    try:
        provider.load_from_string(css)            # GTK 4.12+
    except AttributeError:
        provider.load_from_data(css.encode("utf-8"), -1)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    Gtk.IconTheme.get_for_display(display).add_search_path(str(paths.data_dir() / "icons"))
    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.set_property("gtk-application-prefer-dark-theme", True)
    _style_installed = True


class NavRow(Gtk.ListBoxRow):
    def __init__(self, page: Page) -> None:
        super().__init__()
        self.key = page.key
        inner = box(H, 12)
        tile = box(H, css=["tile", f"tile-{page.tile}"], valign=CENTER)
        glyph = icon(page.icon_name, 18)
        glyph.set_hexpand(True)
        glyph.set_vexpand(True)
        glyph.set_halign(CENTER)
        glyph.set_valign(CENTER)
        tile.append(glyph)
        inner.append(tile)
        inner.append(label(page.title, ["nav-label"], hexpand=True))
        self.set_child(inner)


class GlassWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application, start_page: Optional[str] = None) -> None:
        super().__init__(application=app, title=APP_NAME)
        self.add_css_class("glass-window")
        self.set_decorated(False)
        self.set_default_size(1040, 700)
        self.set_size_request(800, 520)

        overlay = Gtk.Overlay()
        self.toaster = Toaster(overlay)
        shell = box(H, 0, ["shell"])
        overlay.set_child(shell)
        self.set_child(overlay)

        # ---- sidebar ----------------------------------------------------------------------------
        side = box(V, 0, ["sidebar"])
        side.set_size_request(236, -1)
        side.set_hexpand(False)
        margins(side, top=12, bottom=12, start=12)

        head = box(H, 10)
        margins(head, top=8, end=8, bottom=14, start=8)
        mark = box(H, css=["app-mark"], valign=CENTER)
        glyph = icon("sliders-horizontal", 18)
        glyph.set_hexpand(True)
        glyph.set_vexpand(True)
        glyph.set_halign(CENTER)
        glyph.set_valign(CENTER)
        mark.append(glyph)
        titles = box(V, 0, valign=CENTER)
        titles.append(label(APP_NAME, ["sidebar-title"]))
        titles.append(label("Settings for Hyprland", ["sidebar-sub"]))
        head.append(mark)
        head.append(titles)
        handle = Gtk.WindowHandle()   # drag the window by its title
        handle.set_child(head)
        side.append(handle)

        self.nav = Gtk.ListBox()
        self.nav.add_css_class("nav")
        self.nav.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.nav.connect("row-selected", self._on_row)
        self.nav.connect("row-activated", lambda _lb, row: self.show_page(row.key))
        side.append(self.nav)

        # ---- pages ---------------------------------------------------------------------------------
        self.stack = Gtk.Stack()
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(140)

        self.pages: dict[str, Page] = {}
        self.order: list[str] = []
        self._rows: dict[str, NavRow] = {}
        self._current: Optional[str] = None
        for cls in PAGE_CLASSES:
            page = cls(self)
            self.pages[page.key] = page
            self.order.append(page.key)
            self.stack.add_named(page, page.key)
            row = NavRow(page)
            self._rows[page.key] = row
            self.nav.append(row)

        shell.append(side)
        shell.append(self.stack)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)
        self.connect("close-request", self._on_close)

        self.show_page(start_page if start_page in self.pages else self.order[0])

    # ---- navigation -----------------------------------------------------------------------------------
    def show_page(self, key: str) -> None:
        if key not in self.pages or key == self._current:
            return
        if self._current is not None:
            self.pages[self._current].on_hide()
        self._current = key
        self.stack.set_visible_child_name(key)
        row = self._rows[key]
        if self.nav.get_selected_row() is not row:
            self.nav.select_row(row)
        self.pages[key].on_show()

    def _on_row(self, _lb: Gtk.ListBox, row: Optional[NavRow]) -> None:
        if row is not None:
            self.show_page(row.key)

    # ---- misc -------------------------------------------------------------------------------------------
    def toast(self, text: str, error: bool = False) -> None:
        self.toaster.show(text, error)

    def _on_key(self, _ctl, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        typing = isinstance(self.get_focus(), Gtk.Editable)   # Esc should cancel typing, not close the window
        if (keyval == Gdk.KEY_Escape and not typing) or (ctrl and keyval in (Gdk.KEY_w, Gdk.KEY_q)):
            self.close()
            return True
        if ctrl and Gdk.KEY_1 <= keyval < Gdk.KEY_1 + len(self.order):
            self.show_page(self.order[keyval - Gdk.KEY_1])
            return True
        return False

    def _on_close(self, _win) -> bool:
        if self._current is not None:
            self.pages[self._current].on_hide()   # stop the pollers
        return False


class GlassApp(Gtk.Application):
    def __init__(self, start_page: Optional[str] = None) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self._start_page = start_page

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        install_style()

    def do_activate(self) -> None:
        win = self.get_active_window()
        if win is None:
            win = GlassWindow(self, self._start_page)
        win.present()   # a second launch just raises the window that is already open


def run(start_page: Optional[str] = None) -> int:
    if (Gtk.get_major_version(), Gtk.get_minor_version()) < MIN_GTK:
        print(f"{APP_NAME} needs GTK {MIN_GTK[0]}.{MIN_GTK[1]} or newer.", file=sys.stderr)
        return 1
    if not Gtk.init_check():
        print(f"{APP_NAME} needs a display. Start it from your Hyprland session.", file=sys.stderr)
        return 1
    GLib.set_prgname(APP_ID)           # Wayland app_id = what the window rule matches on
    GLib.set_application_name(APP_NAME)
    app = GlassApp(start_page)
    return app.run([sys.argv[0]])      # our own flags are handled in __main__, not by GApplication
