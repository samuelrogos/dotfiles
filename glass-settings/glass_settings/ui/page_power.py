"""Power & Sleep: configure idle lock, locked screen timeout, idle suspend, and suspend on demand."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402,F401

from .. import powerctl
from .async_ import bg, bg_action, message_of
from .page import Page
from .widgets import Card, Segmented, button, glass_list, setting_row, switch

LOCK_CHOICES = [(str(secs), label) for secs, label in powerctl.LOCK_TIMEOUTS]
SCREEN_OFF_CHOICES = [(str(secs), label) for secs, label in powerctl.SCREEN_OFF_TIMEOUTS]
SLEEP_CHOICES = [(str(secs), label) for secs, label in powerctl.SLEEP_TIMEOUTS]


def _nearest(seconds: int, table: tuple[tuple[int, str], ...]) -> str:
    return str(min((s for s, _ in table), key=lambda s: abs(s - seconds)))


def _fmt_duration(seconds: int) -> str:
    if seconds <= 0:
        return "never"
    if seconds < 60:
        return f"{seconds}s"
    mins = seconds // 60
    return f"{mins // 60}h" if mins % 60 == 0 else f"{mins}m"


class PowerPage(Page):
    key = "power"
    title = "Power"
    subtitle = "Screen lock, display timeout and sleep"
    icon_name = "power"
    tile = "power"

    def __init__(self, win) -> None:
        super().__init__(win)
        self._quiet = False
        self._lock_enabled = True
        self._lock_timeout = powerctl.DEFAULT_LOCK_TIMEOUT
        self._screen_off = powerctl.DEFAULT_SCREEN_OFF
        self._sleep_enabled = False
        self._sleep_timeout = powerctl.DEFAULT_SLEEP_TIMEOUT

        # ---- Screen lock (hypridle.conf + scripts/lock.sh) ------------------------------------
        lock_card = Card("Screen lock")
        lock_list = glass_list()

        self.lock_sw = switch(True)
        self.lock_sw.connect("notify::active", self._on_lock_toggle)
        row, _t, _s = setting_row(
            "Auto-lock when idle",
            "Lock the screen automatically via hypridle after a period of inactivity.",
            self.lock_sw,
        )
        lock_list.append(row)

        self.lock_seg = Segmented(LOCK_CHOICES, str(powerctl.DEFAULT_LOCK_TIMEOUT), self._on_lock_timeout)
        row, _t, self.lock_sub = setting_row(
            "Lock after",
            "How long the PC stays idle before locking.",
            self.lock_seg,
        )
        lock_list.append(row)

        self.screen_off_seg = Segmented(
            SCREEN_OFF_CHOICES, str(powerctl.DEFAULT_SCREEN_OFF), self._on_screen_off
        )
        row, _t, _s = setting_row(
            "Turn screens off when locked",
            "Turn monitors off after the screen has been locked (only while locked).",
            self.screen_off_seg,
        )
        lock_list.append(row)

        lock_card.add(lock_list)
        self.content.append(lock_card)

        # ---- Idle sleep (hypridle.conf) -------------------------------------------------------
        idle_card = Card("Idle sleep")
        idle_list = glass_list()

        self.sleep_sw = switch(False)
        self.sleep_sw.connect("notify::active", self._on_sleep_toggle)
        row, _t, _s = setting_row(
            "Auto-sleep when idle",
            "Suspend the PC automatically via hypridle after a period of inactivity.",
            self.sleep_sw,
        )
        idle_list.append(row)

        self.sleep_seg = Segmented(SLEEP_CHOICES, str(powerctl.DEFAULT_SLEEP_TIMEOUT), self._on_sleep_timeout)
        row, _t, self.sleep_sub = setting_row(
            "Sleep after",
            "How long the PC stays idle before suspending.",
            self.sleep_seg,
        )
        idle_list.append(row)
        idle_card.add(idle_list)
        self.content.append(idle_card)

        # ---- Power actions --------------------------------------------------------------------
        now_card = Card("Actions")
        now_list = glass_list()
        self.sleep_btn = button("Sleep now", icon_name="power", css=["accent"], on_click=lambda *_: self._sleep_now())
        row, _t, _s = setting_row(
            "Suspend",
            "Lock and put this PC to sleep immediately.",
            self.sleep_btn,
        )
        now_list.append(row)
        now_card.add(now_list)
        self.content.append(now_card)

    def on_show(self) -> None:
        bg(powerctl.status, self._loaded)

    def _loaded(self, st: powerctl.PowerState) -> None:
        self._lock_enabled = st.lock_enabled
        self._lock_timeout = st.lock_timeout
        self._screen_off = st.screen_off
        self._sleep_enabled = st.sleep_enabled
        self._sleep_timeout = st.sleep_timeout
        self._quiet = True
        self.lock_sw.set_active(st.lock_enabled)
        self.lock_seg.set_value(_nearest(st.lock_timeout, powerctl.LOCK_TIMEOUTS))
        self.screen_off_seg.set_value(_nearest(st.screen_off, powerctl.SCREEN_OFF_TIMEOUTS))
        self.sleep_sw.set_active(st.sleep_enabled)
        self.sleep_seg.set_value(_nearest(st.sleep_timeout, powerctl.SLEEP_TIMEOUTS))
        self._quiet = False
        self._sync_ui()

    def _sync_ui(self) -> None:
        self.lock_seg.set_sensitive(self._lock_enabled)
        self.lock_sub.set_opacity(1.0 if self._lock_enabled else 0.55)
        self.sleep_seg.set_sensitive(self._sleep_enabled)
        self.sleep_sub.set_opacity(1.0 if self._sleep_enabled else 0.55)
        parts = []
        if self._lock_enabled:
            parts.append(f"Lock {_fmt_duration(self._lock_timeout)}")
        if self._screen_off > 0:
            parts.append(f"Screen off {_fmt_duration(self._screen_off)} after lock")
        if self._sleep_enabled:
            parts.append(f"Sleep {_fmt_duration(self._sleep_timeout)}")
        self.set_subtitle(" · ".join(parts) if parts else "Auto-lock and auto-sleep are off")

    def _on_lock_toggle(self, sw: Gtk.Switch, _pspec) -> None:
        if self._quiet:
            return
        self._lock_enabled = sw.get_active()
        self._sync_ui()
        self._save_idle()

    def _on_lock_timeout(self, value: str) -> None:
        if self._quiet:
            return
        self._lock_timeout = int(value)
        self._sync_ui()
        self._save_idle()

    def _on_screen_off(self, value: str) -> None:
        if self._quiet:
            return
        self._screen_off = int(value)
        self._sync_ui()
        secs = self._screen_off
        bg_action(lambda: powerctl.apply_screen_off(secs), self._saved_screen_off)

    def _on_sleep_toggle(self, sw: Gtk.Switch, _pspec) -> None:
        if self._quiet:
            return
        self._sleep_enabled = sw.get_active()
        self._sync_ui()
        self._save_idle()

    def _on_sleep_timeout(self, value: str) -> None:
        if self._quiet:
            return
        self._sleep_timeout = int(value)
        self._sync_ui()
        self._save_idle()

    def _save_idle(self) -> None:
        le, lt, se, st = self._lock_enabled, self._lock_timeout, self._sleep_enabled, self._sleep_timeout
        bg_action(
            lambda: powerctl.apply_idle(
                lock_enabled=le, lock_timeout=lt, sleep_enabled=se, sleep_timeout=st
            ),
            self._saved_idle,
        )

    def _saved_idle(self, res) -> None:
        if not res.ok:
            self.toast(message_of(res) or "Couldn't update hypridle.conf", error=True)
            bg(powerctl.status, self._loaded)
            return
        self.toast("Power settings updated")

    def _saved_screen_off(self, res) -> None:
        if not res.ok:
            self.toast(message_of(res) or "Couldn't update lock.sh", error=True)
            bg(powerctl.status, self._loaded)
            return
        self.toast("Locked screen timeout updated")

    def _sleep_now(self) -> None:
        self.sleep_btn.set_sensitive(False)

        def done(res) -> None:
            self.sleep_btn.set_sensitive(True)
            if not res.ok:
                self.toast(message_of(res) or "Couldn't suspend", error=True)

        bg_action(powerctl.sleep_now, done)
