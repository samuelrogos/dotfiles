"""Wi-Fi: switch the radio, list networks, join / leave / forget."""

from __future__ import annotations

import time
from typing import Optional

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from .. import netctl
from .async_ import Poller, bg, bg_action, later, message_of
from .page import Page
from .widgets import (
    CENTER, H, V, Card, EmptyState, box, button, chip, glass_list, icon, label, margins, set_icon, spinner, switch,
)


class ApRow(Gtk.ListBoxRow):
    def __init__(self, page: "WifiPage", ssid: str):
        super().__init__()
        self.page = page
        self.ssid = ssid
        self.ap: Optional[netctl.AccessPoint] = None
        self.saved = False
        self.busy = False
        self.sort_key: tuple = (1, 0, ssid.lower())
        self.set_activatable(True)
        self.add_css_class("hoverable")

        top = box(H, 12, ["row-box"])
        self.signal = icon("wifi-high", 22)
        text = box(V, 2, hexpand=True, valign=CENTER)
        self.title = label(ssid, ["row-title"], ellipsize=True)
        self.sub = label("", ["row-sub"], ellipsize=True)
        self.error = label("", ["error-text"], wrap=True)
        self.error.set_visible(False)
        for w in (self.title, self.sub, self.error):
            text.append(w)
        self.badge = chip("Connected", "ok")
        self.lock = icon("lock-simple", 15, ["faint"])
        self.lock.set_valign(CENTER)
        self.spin = spinner()
        self.spin.set_visible(False)
        self.forget_btn = button(icon_name="trash", css=["ghost"], tooltip="Forget this network",
                                 on_click=lambda *_: page.forget(self))
        self.action = button("Connect", css=["accent"], on_click=lambda *_: self.on_action())
        for w in (self.signal, text, self.badge, self.lock, self.spin, self.forget_btn, self.action):
            top.append(w)

        self.reveal = Gtk.Revealer()
        self.reveal.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        pw = box(H, 10)
        margins(pw, top=0, end=16, bottom=14, start=50)
        self.entry = Gtk.PasswordEntry()
        self.entry.set_show_peek_icon(True)
        self.entry.set_hexpand(True)
        self.entry.set_property("placeholder-text", "Password")
        self.entry.connect("activate", lambda *_: self.on_join())
        self.join = button("Join", css=["accent"], on_click=lambda *_: self.on_join())
        pw.append(self.entry)
        pw.append(self.join)
        self.reveal.set_child(pw)

        outer = box(V)
        outer.append(top)
        outer.append(self.reveal)
        self.set_child(outer)

    # -- state ----------------------------------------------------------------------------
    def update(self, ap: netctl.AccessPoint, saved: bool) -> None:
        self.ap, self.saved = ap, saved
        set_icon(self.signal, ap.icon)
        self.title.set_text(ap.ssid)
        security = "Open" if not ap.secured else ap.security
        parts = (["Saved"] if saved and not ap.in_use else []) + [security, f"{ap.signal}%"]
        if not self.busy:
            self.sub.set_text(" · ".join(parts))
        self.badge.set_visible(ap.in_use)
        self.lock.set_visible(ap.secured)
        self.forget_btn.set_visible(saved and not self.busy)
        self._style_action()
        self.sort_key = (0 if ap.in_use else 1, -(ap.signal // 15), ap.ssid.lower())

    def _style_action(self) -> None:
        in_use = bool(self.ap and self.ap.in_use)
        self.action.set_label("Disconnect" if in_use else "Connect")
        if in_use:
            self.action.remove_css_class("accent")
        else:
            self.action.add_css_class("accent")
        self.action.set_sensitive(not self.busy)

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.spin.set_visible(busy)
        self.spin.set_spinning(busy)
        self.forget_btn.set_sensitive(not busy)
        self.join.set_sensitive(not busy)
        self.entry.set_editable(not busy)   # not set_sensitive: that drops the focus and GTK warns
        self._style_action()
        if busy:
            self.sub.set_text("Connecting…")
        elif self.ap:
            self.update(self.ap, self.saved)

    def show_error(self, text: str) -> None:
        self.error.set_text(text)
        self.error.set_visible(bool(text))

    def collapse_password(self) -> None:
        self.reveal.set_reveal_child(False)
        self.entry.set_text("")

    # -- user actions ---------------------------------------------------------------------
    def on_action(self) -> None:
        ap = self.ap
        if ap is None or self.busy:
            return
        self.show_error("")
        if ap.in_use:
            self.page.disconnect(self)
        elif ap.enterprise and not self.saved:
            self.show_error("Enterprise (802.1X) networks need to be set up in nm-connection-editor first.")
        elif ap.secured and not self.saved:
            show = not self.reveal.get_reveal_child()
            self.reveal.set_reveal_child(show)
            if show:
                self.entry.grab_focus()
        else:
            self.page.connect(self, None)

    def on_join(self) -> None:
        password = self.entry.get_text()
        if password and not self.busy:
            self.show_error("")
            self.page.connect(self, password)


class WifiPage(Page):
    key = "wifi"
    title = "Wi-Fi"
    subtitle = "Looking for networks…"
    icon_name = "wifi-high"
    tile = "wifi"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.st: Optional[netctl.NetState] = None
        self.rows: dict[str, ApRow] = {}
        self._busy: Optional[str] = None
        self._refreshing = False
        self._again = False
        self._again_rescan = False
        self._updating = False
        self._radio_hold = 0.0   # while a radio change is in flight, refreshes must not flip the switch back

        self.scan_btn = button(icon_name="arrows-clockwise", css=["ghost"], tooltip="Scan again",
                               on_click=lambda *_: self.rescan())
        self.radio = switch()
        self.radio.connect("notify::active", self._on_radio)
        self.actions.append(self.scan_btn)
        self.actions.append(self.radio)

        self.empty = EmptyState()
        self.card = Card("Networks")
        self.list = glass_list()
        self.list.set_sort_func(lambda a, b: (a.sort_key > b.sort_key) - (a.sort_key < b.sort_key))
        self.list.connect("row-activated", lambda _lb, row: row.on_action() if not (row.ap and row.ap.in_use) else None)
        self.card.add(self.list)
        self.content.append(self.empty)
        self.content.append(self.card)
        self.poller = Poller(5, self.refresh)

    # -- lifecycle --------------------------------------------------------------------------
    def on_show(self) -> None:
        self.refresh(rescan=True)
        self.poller.start(immediately=False)

    def on_hide(self) -> None:
        self.poller.stop()

    # -- refreshing -------------------------------------------------------------------------
    def rescan(self) -> None:
        self.refresh(rescan=True)
        later(3000, self.refresh)

    def refresh(self, rescan: bool = False) -> None:
        if self._refreshing:
            self._again = True   # something changed while we were reading: read once more afterwards
            self._again_rescan = self._again_rescan or rescan
            return
        self._refreshing = True
        bg(lambda: netctl.fetch_state(rescan_first=rescan), self._on_state)

    def _on_state(self, st: netctl.NetState) -> None:
        self._refreshing = False
        self.st = st
        self._render()
        if self._again:
            rescan = self._again_rescan
            self._again = self._again_rescan = False
            self.refresh(rescan)

    def _render(self) -> None:
        st = self.st
        assert st is not None
        if time.monotonic() >= self._radio_hold:
            self._updating = True
            self.radio.set_active(st.ok and st.radio)
            self._updating = False
        self.radio.set_sensitive(st.ok)
        self.scan_btn.set_sensitive(st.ok and st.radio)

        if not st.ok:
            self.card.set_visible(False)
            self.empty.set_visible(True)
            self.empty.show_message("wifi-x", "Wi-Fi isn't available", st.error)
            self.set_subtitle(st.error)
            return
        if not st.radio:
            self.card.set_visible(False)
            self.empty.set_visible(True)
            self.empty.show_message("wifi-slash", "Wi-Fi is off", "Turn it on to see the networks around you.",
                                    "Turn on Wi-Fi", lambda: self._set_radio(True))
            self.set_subtitle("Off")
            return

        active = st.active
        self.set_subtitle(f"Connected to {active.ssid}" if active else "Not connected")
        if not st.aps:
            self.card.set_visible(False)
            self.empty.set_visible(True)
            self.empty.show_message("wifi-none", "No networks found",
                                    "Make sure you're in range, then scan again.", "Scan again", self.rescan)
            return
        self.empty.set_visible(False)
        self.card.set_visible(True)

        seen = set()
        for ap in st.aps:
            seen.add(ap.ssid)
            row = self.rows.get(ap.ssid)
            if row is None:
                row = ApRow(self, ap.ssid)
                self.rows[ap.ssid] = row
                self.list.append(row)
            row.update(ap, ap.ssid in st.saved)
        for ssid in [s for s in self.rows if s not in seen]:
            self.list.remove(self.rows.pop(ssid))
        self.list.invalidate_sort()

    # -- actions ----------------------------------------------------------------------------
    def _on_radio(self, sw: Gtk.Switch, _pspec) -> None:
        if not self._updating:
            self._set_radio(sw.get_active())

    def _set_radio(self, on: bool) -> None:
        self._radio_hold = time.monotonic() + 30.0   # cleared as soon as the change has finished

        def done(res) -> None:
            self._radio_hold = 0.0
            if not res.ok:
                self.toast(netctl.friendly_error(message_of(res)), error=True)
            later(1200, self.refresh)
            later(3800, self.refresh)

        bg_action(lambda: netctl.set_radio(on), done)

    def connect(self, row: ApRow, password: Optional[str]) -> None:
        if self._busy:
            return
        ssid = row.ssid
        saved = set(self.st.saved) if self.st else set()
        self._busy = ssid
        row.set_busy(True)

        def done(res) -> None:
            self._busy = None
            current = self.rows.get(ssid)
            if current:
                current.set_busy(False)
            if res.ok:
                self.toast(f"Connected to {ssid}")
                if current:
                    current.collapse_password()
            else:
                msg = netctl.friendly_error(message_of(res), saved=ssid in saved)
                if current:
                    current.show_error(msg)
                self.toast(msg, error=True)
            self.refresh()

        bg_action(lambda: netctl.connect(ssid, password, saved), done)

    def disconnect(self, row: ApRow) -> None:
        device = self.st.device if self.st else ""

        def done(res) -> None:
            if not res.ok:
                self.toast(netctl.friendly_error(message_of(res)), error=True)
            self.refresh()

        bg_action(lambda: netctl.disconnect(device), done)

    def forget(self, row: ApRow) -> None:
        ssid = row.ssid

        def done(res) -> None:
            self.toast(f"Forgot {ssid}" if res.ok else netctl.friendly_error(message_of(res)), error=not res.ok)
            self.refresh()

        bg_action(lambda: netctl.forget(ssid), done)
