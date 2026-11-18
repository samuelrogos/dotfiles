"""Shortcuts: every key binding Hyprland has loaded, searchable. Read-only."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .. import hypr
from .async_ import bg
from .page import Page
from .widgets import H, V, Card, EmptyState, box, chip, glass_list, label


class BindRow(Gtk.ListBoxRow):
    def __init__(self, b: hypr.Bind) -> None:
        super().__init__()
        self.haystack = f"{b.keys} {b.action} {b.description}".lower()
        top = box(H, 12, ["row-box"])
        keys = chip(b.keys, "accent")
        keys.set_valign(Gtk.Align.START)
        text = box(V, 2, hexpand=True)
        text.append(label(b.description or b.action, ["row-title"], wrap=True, selectable=True))
        if b.description and b.action:
            text.append(label(b.action, ["row-sub"], ellipsize=True))
        top.append(keys)
        top.append(text)
        self.set_child(top)
        self.set_activatable(False)


class ShortcutsPage(Page):
    key = "shortcuts"
    title = "Shortcuts"
    subtitle = "Key bindings Hyprland has loaded"
    icon_name = "command"
    tile = "shortcuts"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Search keys or commands")
        self.search.connect("search-changed", lambda *_: self.list.invalidate_filter())
        self.content.append(self.search)
        self.empty = EmptyState()
        self.content.append(self.empty)
        self.card = Card()
        self.list = glass_list()
        self.list.set_filter_func(self._filter)
        self.card.add(self.list)
        self.content.append(self.card)
        self.rows: list[BindRow] = []

    def _filter(self, row: BindRow) -> bool:
        needle = self.search.get_text().strip().lower()
        return all(w in row.haystack for w in needle.split())

    def on_show(self) -> None:
        bg(hypr.binds, self._loaded)

    def _loaded(self, binds) -> None:
        for r in self.rows:
            self.list.remove(r)
        self.rows = []
        if binds is None:
            self.card.set_visible(False)
            self.search.set_visible(False)
            self.empty.set_visible(True)
            self.empty.show_message("keyboard", "Hyprland isn't reachable",
                                    "Run this from inside your Hyprland session.")
            self.set_subtitle("Hyprland isn't reachable")
            return
        self.empty.set_visible(False)
        self.search.set_visible(True)
        self.card.set_visible(True)
        for b in sorted(binds, key=lambda b: b.keys.lower()):
            row = BindRow(b)
            self.rows.append(row)
            self.list.append(row)
        self.set_subtitle(f"{len(binds)} bindings")
