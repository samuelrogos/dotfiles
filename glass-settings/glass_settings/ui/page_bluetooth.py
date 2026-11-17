"""Bluetooth: power, paired devices, and pairing new ones."""

from __future__ import annotations

import time
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .. import btctl
from .async_ import Poller, bg, bg_action, later
from .page import Page
from .widgets import (
    CENTER, H, V, Card, EmptyState, box, button, chip, glass_list, icon, label, margins, set_icon, spinner, switch,
)


class DevRow(Gtk.ListBoxRow):
    def __init__(self, page: "BluetoothPage", dev: btctl.BtDevice):
        super().__init__()
        self.page = page
        self.mac = dev.mac
        self.dev = dev
        self.busy = False
        self.set_activatable(False)

        top = box(H, 12, ["row-box"])
        self.tile = box(H, css=["dev-icon"], valign=CENTER)
        self.glyph = icon("bluetooth", 20)
        self.glyph.set_hexpand(True)
        self.glyph.set_vexpand(True)
        self.glyph.set_halign(CENTER)
        self.glyph.set_valign(CENTER)
        self.tile.append(self.glyph)
        text = box(V, 2, hexpand=True, valign=CENTER)
        self.title = label(dev.name, ["row-title"], ellipsize=True)
        self.sub = label("", ["row-sub"], ellipsize=True)
        text.append(self.title)
        text.append(self.sub)
        self.error = label("", ["error-text"], wrap=True)
        self.error.set_visible(False)
        text.append(self.error)
        self.badge = chip("Connected", "ok")
        self.spin = spinner()
        self.spin.set_visible(False)
        self.forget_btn = button(icon_name="trash", css=["ghost"], tooltip="Forget this device",
                                 on_click=lambda *_: page.forget(self))
        self.action = button("Connect", on_click=lambda *_: self.on_action())
        for w in (self.tile, text, self.badge, self.spin, self.forget_btn, self.action):
            top.append(w)
        self.set_child(top)
        self.update(dev)

    def update(self, dev: btctl.BtDevice) -> None:
        self.dev = dev
        self.sort_key = (0 if dev.connected else 1, dev.name.lower())   # connected devices first
        self.title.set_text(dev.name)
        set_icon(self.glyph, dev.glyph)
        if dev.connected:
            self.tile.add_css_class("on")
        else:
            self.tile.remove_css_class("on")
        self.badge.set_visible(dev.connected)
        self.forget_btn.set_visible(dev.paired and not self.busy)
        if dev.paired:
            bits = ["Connected" if dev.connected else "Paired"]
            if dev.battery is not None:
                bits.append(f"{dev.battery}% battery")
            if not self.busy:
                self.sub.set_text(" · ".join(bits))
            self.action.set_label("Disconnect" if dev.connected else "Connect")
            if dev.connected:
                self.action.remove_css_class("accent")
            else:
                self.action.add_css_class("accent")
        else:
            if not self.busy:
                self.sub.set_text("Ready to pair")
            self.action.set_label("Pair")
            self.action.add_css_class("accent")
        self.action.set_sensitive(not self.busy)

    def set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.spin.set_visible(busy)
        self.spin.set_spinning(busy)
        self.action.set_sensitive(not busy)
        self.forget_btn.set_sensitive(not busy)
        if busy:
            self.sub.set_text(text)
        else:
            self.update(self.dev)

    def show_error(self, text: str) -> None:
        self.error.set_text(text)
        self.error.set_visible(bool(text))

    def on_action(self) -> None:
        if self.busy:
            return
        self.show_error("")
        if not self.dev.paired:
            self.page.pair(self)
        elif self.dev.connected:
            self.page.disconnect(self)
        else:
            self.page.connect(self)


class BluetoothPage(Page):
    key = "bluetooth"
    title = "Bluetooth"
    subtitle = "Looking for the adapter…"
    icon_name = "bluetooth"
    tile = "bluetooth"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.st: Optional[btctl.BtState] = None
        self.paired_rows: dict[str, DevRow] = {}
        self.nearby_rows: dict[str, DevRow] = {}
        self._busy: Optional[tuple[str, str]] = None   # (mac, text) of the device being worked on
        self._refreshing = False
        self._again = False
        self._scanning = False
        self._updating = False
        self._power_hold = 0.0   # while a power change is in flight, refreshes must not flip the switch back

        self.power = switch()
        self.power.connect("notify::active", self._on_power)
        self.actions.append(self.power)

        self.empty = EmptyState()
        self.content.append(self.empty)

        self.paired_card = Card("My devices")
        self.paired_list = glass_list()
        self.paired_list.set_sort_func(lambda a, b: (a.sort_key > b.sort_key) - (a.sort_key < b.sort_key))
        self.paired_hint = label("No paired devices yet. Pair one below.", ["dim"])
        margins(self.paired_hint, top=6, end=18, bottom=18, start=18)
        self.paired_card.add(self.paired_list)
        self.paired_card.add(self.paired_hint)
        self.content.append(self.paired_card)

        self.scan_spin = spinner()
        self.scan_spin.set_visible(False)
        self.scan_btn = button("Scan", icon_name="arrows-clockwise", css=["ghost"], on_click=lambda *_: self.scan())
        scan_box = box(H, 6)
        scan_box.append(self.scan_spin)
        scan_box.append(self.scan_btn)
        self.nearby_card = Card("Nearby devices", action=scan_box)
        self.nearby_list = glass_list()
        self.nearby_hint = label("Put your device in pairing mode, then scan.", ["dim"], wrap=True)
        margins(self.nearby_hint, top=6, end=18, bottom=18, start=18)
        self.nearby_card.add(self.nearby_list)
        self.nearby_card.add(self.nearby_hint)
        self.content.append(self.nearby_card)

        self.poller = Poller(4, self.refresh)

    # -- lifecycle ----------------------------------------------------------------------------
    def on_show(self) -> None:
        self.refresh()
        self.poller.start(immediately=False)
        later(600, self._auto_scan)

    def on_hide(self) -> None:
        self.poller.stop()

    def _auto_scan(self) -> None:
        if self.st and self.st.ok and self.st.powered and not self._scanning:
            self.scan()

    # -- refreshing ----------------------------------------------------------------------------
    def refresh(self) -> None:
        if self._refreshing:
            self._again = True   # something changed while we were reading: read once more afterwards
            return
        self._refreshing = True
        bg(btctl.fetch_state, self._on_state)

    def _on_state(self, st: btctl.BtState) -> None:
        self._refreshing = False
        self.st = st
        self._render()
        if self._again:
            self._again = False
            self.refresh()

    def _render(self) -> None:
        st = self.st
        assert st is not None
        if time.monotonic() >= self._power_hold:
            self._updating = True
            self.power.set_active(st.ok and st.powered)
            self._updating = False
        self.power.set_sensitive(st.ok)

        show_lists = st.ok and st.powered
        self.paired_card.set_visible(show_lists)
        self.nearby_card.set_visible(show_lists)
        self.empty.set_visible(not show_lists)
        if not st.ok:
            self.empty.show_message("bluetooth-x", "Bluetooth isn't available", st.error)
            self.set_subtitle(st.error)
            return
        if not st.powered:
            self.empty.show_message("bluetooth-slash", "Bluetooth is off", "Turn it on to connect headphones, speakers, mice and more.",
                                    "Turn on Bluetooth", lambda: self._set_power(True))
            self.set_subtitle("Off")
            return

        connected = [d.name for d in st.paired if d.connected]
        self.set_subtitle(("Connected to " + ", ".join(connected)) if connected else f"Visible as “{st.name}”" if st.name else "On")
        self._sync(self.paired_rows, self.paired_list, st.paired)
        self._sync(self.nearby_rows, self.nearby_list, st.nearby)
        self.paired_hint.set_visible(not st.paired)
        self.nearby_hint.set_visible(not st.nearby)
        self.paired_list.invalidate_sort()

    def _sync(self, rows: dict[str, DevRow], lb: Gtk.ListBox, devices: list[btctl.BtDevice]) -> None:
        seen = set()
        for dev in devices:
            seen.add(dev.mac)
            row = rows.get(dev.mac)
            if row is None:
                row = DevRow(self, dev)
                rows[dev.mac] = row
                lb.append(row)
            else:
                row.update(dev)
            if self._busy and self._busy[0] == dev.mac:   # it moved to the other list mid-operation: keep the spinner
                row.set_busy(True, self._busy[1])
        for mac in [m for m in rows if m not in seen]:
            lb.remove(rows.pop(mac))

    # -- actions ----------------------------------------------------------------------------------
    def _on_power(self, sw: Gtk.Switch, _pspec) -> None:
        if not self._updating:
            self._set_power(sw.get_active())

    def _set_power(self, on: bool) -> None:
        self._power_hold = time.monotonic() + 30.0   # cleared as soon as the change has finished

        def done(res) -> None:
            self._power_hold = 0.0
            if not res.ok:
                self.toast(btctl.friendly_error(res), error=True)
            later(700, self.refresh)
            if on and res.ok:
                later(1500, self._auto_scan)

        bg_action(lambda: btctl.set_power(on), done)

    def scan(self) -> None:
        if self._scanning or not (self.st and self.st.powered):
            return
        self._scanning = True
        self.scan_spin.set_visible(True)
        self.scan_spin.set_spinning(True)
        self.scan_btn.set_sensitive(False)

        def done(_res) -> None:
            self._scanning = False
            self.scan_spin.set_spinning(False)
            self.scan_spin.set_visible(False)
            self.scan_btn.set_sensitive(True)
            self.refresh()

        bg_action(lambda: btctl.scan(10), done)

    def _row_for(self, mac: str) -> Optional[DevRow]:
        return self.paired_rows.get(mac) or self.nearby_rows.get(mac)

    def _run(self, row: DevRow, busy_text: str, fn, ok_text: str) -> None:
        if self._busy:
            return
        mac = row.mac
        self._busy = (mac, busy_text)
        row.set_busy(True, busy_text)

        def done(res) -> None:
            self._busy = None
            current = self._row_for(mac)   # a device that was just paired now sits in the other list
            if current is not None:
                current.set_busy(False)
            if res.ok:
                self.toast(ok_text)
            else:
                msg = btctl.friendly_error(res)
                if current is not None:
                    current.show_error(msg)
                self.toast(msg, error=True)
            self.refresh()

        bg_action(fn, done)

    def pair(self, row: DevRow) -> None:
        mac, name = row.mac, row.dev.name
        self._run(row, "Pairing…", lambda: btctl.pair(mac), f"Paired with {name}")

    def connect(self, row: DevRow) -> None:
        mac, name = row.mac, row.dev.name
        self._run(row, "Connecting…", lambda: btctl.connect(mac), f"Connected to {name}")

    def disconnect(self, row: DevRow) -> None:
        mac, name = row.mac, row.dev.name
        self._run(row, "Disconnecting…", lambda: btctl.disconnect(mac), f"Disconnected from {name}")

    def forget(self, row: DevRow) -> None:
        mac, name = row.mac, row.dev.name
        self._run(row, "Removing…", lambda: btctl.forget(mac), f"Forgot {name}")
