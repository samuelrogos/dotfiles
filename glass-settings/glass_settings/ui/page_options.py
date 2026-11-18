"""Appearance and Input: sliders and switches for Hyprland options, written to glass_overrides.lua."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import overrides
from .async_ import bg, bg_action, message_of
from .page import Page
from .widgets import CENTER, H, Card, Segmented, box, button, glass_list, label, setting_row, switch

APPLY_DELAY_MS = 450   # wait for the slider to stop moving: every apply reloads the Hyprland config


class OptionsPage(Page):
    groups: tuple[tuple[str, tuple[str, ...]], ...] = ()

    def __init__(self, win) -> None:
        super().__init__(win)
        self.values: dict[str, Any] = {}      # what is shown (current Hyprland values)
        self.pending: dict[str, Any] = {}     # what this app has set (the saved overrides)
        self.controls: dict[str, Any] = {}
        self.value_labels: dict[str, Gtk.Label] = {}
        self._loading = False
        self._timer = 0
        self._busy = False
        self._dirty = False

        self.reset_btn = button("Reset", icon_name="arrow-counter-clockwise", css=["ghost"],
                                tooltip="Remove every value set here; your own config applies again",
                                on_click=lambda *_: self.reset())
        self.actions.append(self.reset_btn)
        self.hook_note = label("", ["error-text"], wrap=True)
        self.content.append(self.hook_note)
        for title, keys in self.groups:
            card = Card(title)
            lst = glass_list()
            for key in keys:
                row = self._build_row(overrides.OPTIONS[key])
                lst.append(row)
            card.add(lst)
            self.content.append(card)

    # -- building ----------------------------------------------------------------------------------
    def _build_row(self, opt: overrides.Opt) -> Gtk.ListBoxRow:
        if opt.kind == "bool":
            ctl = switch(False)
            ctl.connect("notify::active", lambda sw, _p, k=opt.key: self._changed(k, sw.get_active()))
            widget: Gtk.Widget = ctl
        elif opt.kind == "choice":
            ctl = Segmented(list(opt.choices), opt.choices[0][0], lambda v, k=opt.key: self._changed(k, int(v)))
            widget = ctl
        else:
            ctl = Gtk.Scale.new_with_range(H, opt.lo, opt.hi, opt.step)
            ctl.set_draw_value(False)
            ctl.set_size_request(230, -1)
            ctl.set_valign(CENTER)
            ctl.connect("value-changed", lambda sc, k=opt.key: self._changed(k, sc.get_value()))
            val = label("", ["row-title"], xalign=1.0)
            val.set_width_chars(5)
            self.value_labels[opt.key] = val
            widget = box(H, 10, valign=CENTER)
            widget.append(ctl)
            widget.append(val)
        self.controls[opt.key] = ctl
        row, _t, _s = setting_row(opt.title, opt.sub, widget)
        return row

    # -- loading -----------------------------------------------------------------------------------
    def _keys(self) -> list[str]:
        return [k for _t, keys in self.groups for k in keys]

    def on_show(self) -> None:
        self.hook_note.set_visible(not overrides.hooked())
        self.hook_note.set_text(
            "Changes here won't take effect yet: re-run ./install.sh (or add pcall(require, \"glass_overrides\") "
            "to glass_settings.lua) so Hyprland loads the generated file." if not overrides.hooked() else "")
        self.pending = overrides.saved()
        bg(lambda: overrides.fetch_current(self._keys()), self._loaded)

    def _loaded(self, current: dict[str, Any]) -> None:
        self.values = {**{k: overrides.OPTIONS[k].default for k in self._keys()}, **current, **self.pending}
        self._loading = True
        for key in self._keys():
            self._show(key, self.values[key])
        self._loading = False
        n = len(self.pending)
        self.set_subtitle(f"{n} value{'s' if n != 1 else ''} set by this app" if n else "Showing your Hyprland config")
        self.reset_btn.set_sensitive(bool(self.pending))

    def _show(self, key: str, value: Any) -> None:
        opt, ctl = overrides.OPTIONS[key], self.controls[key]
        if opt.kind == "bool":
            ctl.set_active(bool(value))
        elif opt.kind == "choice":
            ctl.set_value(str(int(value)))
        else:
            ctl.set_value(float(value))
            self._label(key, value)

    def _label(self, key: str, value: Any) -> None:
        opt = overrides.OPTIONS[key]
        self.value_labels[key].set_text(f"{value:.2f}" if opt.kind == "float" else f"{int(value)}")

    # -- changing ----------------------------------------------------------------------------------
    def _changed(self, key: str, value: Any) -> None:
        if self._loading:
            return
        opt = overrides.OPTIONS[key]
        try:
            value = overrides.coerce(opt, value)
        except ValueError:
            return
        if opt.kind in ("int", "float"):
            self._label(key, value)
        self.values[key] = value
        self.pending[key] = value
        self.reset_btn.set_sensitive(True)
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(APPLY_DELAY_MS, self._apply)

    def _apply(self) -> bool:
        self._timer = 0
        if self._busy:
            self._dirty = True
            return GLib.SOURCE_REMOVE
        self._busy = True
        snapshot = dict(self.pending)
        bg_action(lambda: overrides.apply(snapshot), self._applied)
        return GLib.SOURCE_REMOVE

    def _applied(self, res) -> None:
        self._busy = False
        if not res.ok:
            self.toast(message_of(res) or "Couldn't apply the change", error=True)
        if self._dirty:
            self._dirty = False
            self._apply()

    def reset(self) -> None:
        self.pending = {}
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        bg_action(lambda: overrides.apply({}), self._reset_done)

    def _reset_done(self, res) -> None:
        if not res.ok:
            self.toast(message_of(res) or "Couldn't reset", error=True)
            return
        self.toast("Back to your own config")
        self.on_show()


class AppearancePage(OptionsPage):
    key = "appearance"
    title = "Appearance"
    subtitle = "Gaps, corners, transparency and effects"
    icon_name = "paint-brush"
    tile = "appearance"
    groups = (
        ("Layout", ("general:gaps_in", "general:gaps_out", "general:border_size", "decoration:rounding")),
        ("Transparency", ("decoration:active_opacity", "decoration:inactive_opacity")),
        ("Effects", ("decoration:blur:enabled", "decoration:blur:size", "decoration:blur:passes",
                     "decoration:shadow:enabled", "animations:enabled")),
    )


class InputPage(OptionsPage):
    key = "input"
    title = "Input"
    subtitle = "Keyboard and mouse"
    icon_name = "keyboard"
    tile = "input"
    groups = (
        ("Keyboard", ("input:repeat_rate", "input:repeat_delay", "input:numlock_by_default")),
        ("Mouse", ("input:sensitivity", "input:natural_scroll", "input:follow_mouse")),
    )
