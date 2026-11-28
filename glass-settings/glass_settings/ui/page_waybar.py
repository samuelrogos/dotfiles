"""Waybar page: switch bar layouts (full bar, floating, islands, pills) and fine-tune dimensions."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import waybar
from .async_ import bg_action, message_of
from .page import Page
from .widgets import CENTER, H, Card, Segmented, box, button, glass_list, label, setting_row, switch

APPLY_DELAY_MS = 350


class WaybarPage(Page):
    key = "waybar"
    title = "Waybar"
    subtitle = "Bar style, layout and spacing"
    icon_name = "layout"
    tile = "waybar"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.values: dict[str, Any] = dict(waybar.DEFAULTS)
        self.controls: dict[str, Any] = {}
        self.value_labels: dict[str, Gtk.Label] = {}
        self._loading = False
        self._timer = 0
        self._busy = False
        self._dirty = False
        self._has_overrides = False

        self.reset_btn = button(
            "Reset",
            icon_name="arrow-counter-clockwise",
            css=["ghost"],
            tooltip="Restore your original Waybar look",
            on_click=lambda *_: self.reset(),
        )
        self.actions.append(self.reset_btn)

        # ---- Style card -------------------------------------------------------------------------
        style_card = Card("Style")
        style_list = glass_list()

        style_seg = Segmented(list(waybar.STYLES), "full", lambda v: self._changed("style", v))
        self.controls["style"] = style_seg
        row, _, _ = setting_row(
            "Bar layout",
            "Full edge-to-edge bar, single floating bar, 3 glass islands, or individual pills",
            style_seg,
        )
        style_list.append(row)

        pos_seg = Segmented(list(waybar.POSITIONS), "top", lambda v: self._changed("position", v))
        self.controls["position"] = pos_seg
        row, _, _ = setting_row("Position", "Screen edge where the bar sits", pos_seg)
        style_list.append(row)

        border_sw = switch(False)
        border_sw.connect("notify::active", lambda sw, _p: self._changed("borders", sw.get_active()))
        self.controls["borders"] = border_sw
        row, _, _ = setting_row("Glass borders", "Subtle specular border around the bar or pills", border_sw)
        style_list.append(row)

        style_card.add(style_list)
        self.content.append(style_card)

        # ---- Dimensions card --------------------------------------------------------------------
        dim_card = Card("Dimensions")
        dim_list = glass_list()
        for key, title, sub, lo, hi, step, is_float in (
            ("height",    "Bar height",     "pixels",                            26, 56, 1, False),
            ("radius",    "Corner radius",  "roundness of bar, islands or pills", 0, 24, 1, False),
            ("margin",    "Outer margin",   "gap from screen edges (pixels)",     0, 24, 1, False),
            ("spacing",   "Module spacing", "gap between modules (pixels)",       0, 20, 1, False),
            ("font_size", "Font size",      "pixels",                            10, 18, 1, False),
        ):
            dim_list.append(self._build_slider(key, title, sub, lo, hi, step, is_float))
        dim_card.add(dim_list)
        self.content.append(dim_card)

        # ---- Surface card -----------------------------------------------------------------------
        surf_card = Card("Surface")
        surf_list = glass_list()
        for key, title, sub, lo, hi, step, is_float in (
            ("opacity", "Background opacity", "0 = fully clear (hyprliquid only), higher = darker tint", 0.0, 1.0, 0.05, True),
            ("padding", "Module padding",     "horizontal inner padding (pixels)",                        4,  24, 1,    False),
        ):
            surf_list.append(self._build_slider(key, title, sub, lo, hi, step, is_float))
        surf_card.add(surf_list)
        self.content.append(surf_card)

    # -- building ----------------------------------------------------------------------------------
    def _build_slider(
        self, key: str, title: str, sub: str, lo: float, hi: float, step: float, is_float: bool
    ) -> Gtk.ListBoxRow:
        ctl = Gtk.Scale.new_with_range(H, lo, hi, step)
        ctl.set_draw_value(False)
        ctl.set_size_request(230, -1)
        ctl.set_valign(CENTER)
        ctl.connect("value-changed", lambda sc, k=key, fl=is_float: self._changed(k, sc.get_value() if fl else int(round(sc.get_value()))))
        val = label("", ["row-title"], xalign=1.0)
        val.set_width_chars(5)
        self.controls[key] = ctl
        self.value_labels[key] = val
        widget = box(H, 10, valign=CENTER)
        widget.append(ctl)
        widget.append(val)
        row, _, _ = setting_row(title, sub, widget)
        return row

    # -- loading -----------------------------------------------------------------------------------
    def on_show(self) -> None:
        saved = waybar.saved()
        self._has_overrides = bool(saved)
        self.values = saved if saved else dict(waybar.DEFAULTS)
        self._sync_controls()
        self._update_subtitle()

    def _sync_controls(self) -> None:
        self._loading = True
        for key, ctl in self.controls.items():
            val = self.values[key]
            if isinstance(ctl, Segmented):
                ctl.set_value(str(val))
            elif isinstance(ctl, Gtk.Switch):
                ctl.set_active(bool(val))
            else:
                ctl.set_value(float(val))
                self._set_value_label(key, val)
        self._loading = False

    def _set_value_label(self, key: str, value: Any) -> None:
        if key not in self.value_labels:
            return
        if key == "opacity":
            self.value_labels[key].set_text(f"{float(value):.2f}")
        else:
            self.value_labels[key].set_text(f"{int(round(float(value)))}")

    def _update_subtitle(self) -> None:
        names = dict(waybar.STYLES)
        if self._has_overrides:
            self.set_subtitle(f"{names.get(self.values['style'], 'Custom')} · {self.values['position'].title()}")
        else:
            self.set_subtitle("Showing your default Waybar config")
        self.reset_btn.set_sensitive(self._has_overrides)

    # -- changing ----------------------------------------------------------------------------------
    def _changed(self, key: str, value: Any) -> None:
        if self._loading:
            return
        self.values[key] = value
        self.values = waybar.coerce(self.values)
        self._set_value_label(key, self.values[key])
        self._has_overrides = True
        self._update_subtitle()
        self._schedule_apply()

    def _schedule_apply(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add(APPLY_DELAY_MS, self._apply)

    def _apply(self) -> bool:
        self._timer = 0
        if self._busy:
            self._dirty = True
            return GLib.SOURCE_REMOVE
        self._busy = True
        snapshot = dict(self.values)
        bg_action(lambda: waybar.apply(snapshot), self._applied)
        return GLib.SOURCE_REMOVE

    def _applied(self, res) -> None:
        self._busy = False
        if not res.ok:
            self.toast(message_of(res) or "Couldn't update Waybar", error=True)
        if self._dirty:
            self._dirty = False
            self._apply()

    def reset(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._has_overrides = False
        self.values = dict(waybar.DEFAULTS)
        self._sync_controls()
        self._update_subtitle()
        bg_action(lambda: waybar.apply(None), self._reset_done)

    def _reset_done(self, res) -> None:
        if not res.ok:
            self.toast(message_of(res) or "Couldn't reset Waybar", error=True)
            return
        self.toast("Back to your default Waybar look")
