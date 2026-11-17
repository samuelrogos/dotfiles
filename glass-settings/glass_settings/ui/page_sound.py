"""Sound: pick the output / input device and set their volume."""

from __future__ import annotations

import time
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import audioctl
from .async_ import Poller, bg
from .page import Page
from .widgets import (
    CENTER, H, V, Card, EmptyState, box, button, glass_list, icon, label, set_icon,
)

HOLD_SECONDS = 1.5   # after the user touches a slider, ignore refreshes for a moment


class DeviceRow(Gtk.ListBoxRow):
    def __init__(self, dev: audioctl.AudioDevice):
        super().__init__()
        self.name = dev.name
        self.set_activatable(True)
        self.add_css_class("hoverable")
        top = box(H, 12, ["row-box"])
        self.tile = box(H, css=["dev-icon"], valign=CENTER)
        self.glyph = icon(dev.icon, 20)
        self.glyph.set_hexpand(True)
        self.glyph.set_vexpand(True)
        self.glyph.set_halign(CENTER)
        self.glyph.set_valign(CENTER)
        self.tile.append(self.glyph)
        text = box(V, 2, hexpand=True, valign=CENTER)
        self.title = label(dev.description, ["row-title"], ellipsize=True)
        self.sub = label("", ["row-sub"], ellipsize=True)
        text.append(self.title)
        text.append(self.sub)
        self.check = icon("check-circle", 22, ["check"])
        for w in (self.tile, text, self.check):
            top.append(w)
        self.set_child(top)
        self.update(dev)

    def update(self, dev: audioctl.AudioDevice) -> None:
        self.title.set_text(dev.description)
        set_icon(self.glyph, dev.icon)
        self.check.set_visible(dev.default)
        if dev.default:
            self.tile.add_css_class("on")
        else:
            self.tile.remove_css_class("on")
        bits = []
        if dev.default:
            bits.append("In use")
        if dev.mute:
            bits.append("Muted")
        self.sub.set_text(" · ".join(bits))
        self.sub.set_visible(bool(bits))


class Section:
    """One card: device list + volume slider for sinks (output) or sources (input)."""

    def __init__(self, page: "SoundPage", kind: str, title: str):
        self.page = page
        self.kind = kind
        self.current: Optional[audioctl.AudioDevice] = None
        self.rows: dict[str, DeviceRow] = {}
        self._hold_until = 0.0
        self._timer = 0

        self.card = Card(title)
        self.list = glass_list()
        self.list.connect("row-activated", self._activated)
        self.card.add(self.list)

        vol = box(H, 12, ["row-box"])
        self.mute_btn = button(icon_name="speaker-high" if kind == "sink" else "microphone", css=["ghost"],
                               tooltip="Mute / unmute", on_click=lambda *_: self._toggle_mute())
        self.scale = Gtk.Scale.new_with_range(H, 0, 100, 1)
        self.scale.set_hexpand(True)
        self.scale.set_draw_value(False)
        self.scale.set_valign(CENTER)
        self._handler = self.scale.connect("value-changed", self._changed)
        self.pct = label("0%", ["row-title"], xalign=1.0)
        self.pct.set_width_chars(4)
        for w in (self.mute_btn, self.scale, self.pct):
            vol.append(w)
        sep = Gtk.Separator()
        self.card.add(sep)
        self.card.add(vol)

    # -- rendering ----------------------------------------------------------------------
    def render(self, devices: list[audioctl.AudioDevice]) -> None:
        self.card.set_visible(bool(devices))
        if not devices:
            self.current = None
            return
        self.current = next((d for d in devices if d.default), devices[0])
        seen = set()
        for dev in devices:
            seen.add(dev.name)
            row = self.rows.get(dev.name)
            if row is None:
                row = DeviceRow(dev)
                self.rows[dev.name] = row
                self.list.append(row)
            else:
                row.update(dev)
        for name in [n for n in self.rows if n not in seen]:
            self.list.remove(self.rows.pop(name))

        cur = self.current
        has_volume = cur.volume is not None
        self.scale.set_sensitive(has_volume)
        if time.monotonic() >= self._hold_until:
            self.scale.handler_block(self._handler)
            self.scale.set_value(cur.volume or 0)
            self.scale.handler_unblock(self._handler)
            self.pct.set_text(f"{cur.volume}%" if has_volume else "–")
        self._set_mute_icon(cur.mute)

    def _set_mute_icon(self, muted: bool) -> None:
        if self.kind == "sink":
            name = "speaker-x" if muted else "speaker-high"
        else:
            name = "microphone-slash" if muted else "microphone"
        child = self.mute_btn.get_child()
        if isinstance(child, Gtk.Image):
            set_icon(child, name)

    # -- user input ----------------------------------------------------------------------
    def _activated(self, _lb, row: DeviceRow) -> None:
        kind, name = self.kind, row.name
        bg(lambda: audioctl.set_default(kind, name), lambda _res: self.page.refresh())

    def _changed(self, scale: Gtk.Scale) -> None:
        value = int(round(scale.get_value()))
        self.pct.set_text(f"{value}%")
        self._hold_until = time.monotonic() + HOLD_SECONDS
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(70, self._send, value)  # debounce: one call per pause, not per pixel

    def _send(self, value: int) -> bool:
        self._timer = 0
        dev, kind = self.current, self.kind
        if dev is not None:
            name = dev.name
            bg(lambda: audioctl.set_volume(kind, name, value))
        return GLib.SOURCE_REMOVE

    def _toggle_mute(self) -> None:
        dev, kind = self.current, self.kind
        if dev is None:
            return
        name = dev.name
        self._set_mute_icon(not dev.mute)
        dev.mute = not dev.mute
        bg(lambda: audioctl.set_mute(kind, name, None), lambda _res: self.page.refresh())


class SoundPage(Page):
    key = "sound"
    title = "Sound"
    subtitle = "Output and input devices"
    icon_name = "speaker-high"
    tile = "sound"

    def __init__(self, win) -> None:
        super().__init__(win)
        self._refreshing = False
        self._again = False
        self.empty = EmptyState()
        self.output = Section(self, "sink", "Output")
        self.input = Section(self, "source", "Input")
        self.content.append(self.empty)
        self.content.append(self.output.card)
        self.content.append(self.input.card)
        self.poller = Poller(3, self.refresh)

    def on_show(self) -> None:
        self.poller.start()

    def on_hide(self) -> None:
        self.poller.stop()

    def refresh(self) -> None:
        if self._refreshing:
            self._again = True   # something changed while we were reading: read once more afterwards
            return
        self._refreshing = True
        bg(audioctl.fetch_state, self._on_state)

    def _on_state(self, st: audioctl.AudioState) -> None:
        self._refreshing = False
        self._render(st)
        if self._again:
            self._again = False
            self.refresh()

    def _render(self, st: audioctl.AudioState) -> None:
        if not st.ok:
            self.output.card.set_visible(False)
            self.input.card.set_visible(False)
            self.empty.set_visible(True)
            self.empty.show_message("speaker-x", "Sound isn't available", st.error)
            self.set_subtitle(st.error)
            return
        self.empty.set_visible(False)
        self.output.render(st.sinks)
        self.input.render(st.sources)
        cur = self.output.current
        self.set_subtitle(f"Playing through {cur.description}" if cur else "No output devices")
