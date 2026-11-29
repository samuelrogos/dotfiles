"""Animations page: configure smooth Hyprland window, workspace, Waybar and overlay animations."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .. import animations, waybar
from .async_ import bg_action, message_of
from .page import Page
from .widgets import CENTER, H, Card, Segmented, box, button, chip, glass_list, label, set_chip, setting_row, switch

APPLY_DELAY_MS = 350


class AnimationsPage(Page):
    key = "animations"
    title = "Animations"
    subtitle = "Smooth transitions for windows, workspaces and Waybar"
    icon_name = "sparkle"
    tile = "animations"

    def __init__(self, win) -> None:
        super().__init__(win)
        self.values: dict[str, Any] = dict(animations.DEFAULTS)
        self.controls: dict[str, Any] = {}
        self.value_labels: dict[str, Gtk.Label] = {}
        self._preset_buttons: dict[str, Gtk.ToggleButton] = {}
        self._detail_cards: list[Card] = []
        self._general_detail_rows: list[Gtk.ListBoxRow] = []
        self._conditional_rows: dict[str, Gtk.ListBoxRow] = {}
        self._loading = False
        self._timer = 0
        self._busy = False
        self._dirty = False
        self._has_overrides = False

        self.reset_btn = button(
            "Reset",
            icon_name="arrow-counter-clockwise",
            css=["ghost"],
            tooltip="Remove overrides and return to your look.lua animation defaults",
            on_click=lambda *_: self.reset(),
        )
        self.actions.append(self.reset_btn)

        self.hook_note = label("", ["error-text"], wrap=True)
        self.content.append(self.hook_note)

        # ---- General card -----------------------------------------------------------------------
        self.preset_chip = chip("Clean", "accent")
        gen_card = Card("General", action=self.preset_chip)
        gen_list = glass_list()

        en_sw = switch(True)
        en_sw.connect("notify::active", lambda sw, _p: self._changed("enabled", sw.get_active()))
        self.controls["enabled"] = en_sw
        row, _, _ = setting_row("Enable animations", "Turn off for instant window and workspace switches", en_sw)
        gen_list.append(row)

        preset_box = box(H, css=["seg"], valign=CENTER)
        for pkey, plabel in animations.PRESETS:
            b = Gtk.ToggleButton(label=plabel)
            b.connect("toggled", self._on_preset_toggled, pkey)
            self._preset_buttons[pkey] = b
            preset_box.append(b)
        row, _, _ = setting_row("Preset", "Clean non-overshooting animation profiles", preset_box)
        gen_list.append(row)
        self._general_detail_rows.append(row)

        curve_seg = Segmented(list(animations.CURVE_CHOICES), "cleanOut", lambda v: self._changed("curve", v))
        self.controls["curve"] = curve_seg
        row, _, _ = setting_row("Easing curve", "Smooth deceleration with no bounce or extra effects", curve_seg)
        gen_list.append(row)
        self._general_detail_rows.append(row)

        row = self._build_slider("speed_scale", "Overall speed", "Lower is faster, higher is slower", 0.4, 2.0, 0.05)
        gen_list.append(row)
        self._general_detail_rows.append(row)

        gen_card.add(gen_list)
        self.content.append(gen_card)

        # ---- Windows card -----------------------------------------------------------------------
        win_card = Card("Windows")
        win_list = glass_list()

        open_seg = Segmented(list(animations.WINDOW_STYLES), "popin", lambda v: self._changed("window_open", v))
        self.controls["window_open"] = open_seg
        row, _, _ = setting_row("Window open", "Subtle scale-in, slide, pure fade, or instant", open_seg)
        win_list.append(row)

        close_seg = Segmented(list(animations.WINDOW_STYLES), "popin", lambda v: self._changed("window_close", v))
        self.controls["window_close"] = close_seg
        row, _, _ = setting_row("Window close", "Default animation when closing a tiled window", close_seg)
        win_list.append(row)

        fs_seg = Segmented(list(animations.WINDOW_RULE_STYLES), "slide", lambda v: self._changed("fullscreen_close", v))
        self.controls["fullscreen_close"] = fs_seg
        row, _, _ = setting_row("Fullscreen & maximized", "Close animation when a window is fullscreen or maximized", fs_seg)
        win_list.append(row)

        fl_seg = Segmented(list(animations.FLOATING_RULE_STYLES), "popin", lambda v: self._changed("floating_anim", v))
        self.controls["floating_anim"] = fl_seg
        row, _, _ = setting_row("Floating windows", "Open and close animation for floating windows", fl_seg)
        win_list.append(row)

        row = self._build_slider("window_speed", "Open & close duration", "Base duration before overall speed", 1.0, 8.0, 0.5)
        win_list.append(row)
        self._conditional_rows["window_speed"] = row

        move_sw = switch(True)
        move_sw.connect("notify::active", lambda sw, _p: self._changed("window_move", sw.get_active()))
        self.controls["window_move"] = move_sw
        row, _, _ = setting_row(
            "Maximize, resize & tiling",
            "Smoothly animate maximizing, unmaximizing, fullscreen, floating and re-tiling",
            move_sw,
        )
        win_list.append(row)

        row = self._build_slider(
            "window_move_speed", "Move & maximize duration", "Speed for maximizing, resizing and swapping windows", 1.0, 8.0, 0.5
        )
        win_list.append(row)
        self._conditional_rows["window_move_speed"] = row

        focus_sw = switch(True)
        focus_sw.connect("notify::active", lambda sw, _p: self._changed("focus_fade", sw.get_active()))
        self.controls["focus_fade"] = focus_sw
        row, _, _ = setting_row(
            "Focus transition",
            "Smooth opacity and border fade when changing active windows",
            focus_sw,
        )
        win_list.append(row)

        row = self._build_slider("focus_speed", "Focus fade duration", "Opacity fade speed when switching focus", 1.0, 6.0, 0.5)
        win_list.append(row)
        self._conditional_rows["focus_speed"] = row

        win_card.add(win_list)
        self.content.append(win_card)
        self._detail_cards.append(win_card)

        # ---- Workspaces card --------------------------------------------------------------------
        ws_card = Card("Workspaces")
        ws_list = glass_list()

        ws_seg = Segmented(list(animations.WORKSPACE_STYLES), "slide", lambda v: self._changed("workspace_style", v))
        self.controls["workspace_style"] = ws_seg
        row, _, _ = setting_row("Workspace switch", "Transition when moving between workspaces", ws_seg)
        ws_list.append(row)

        row = self._build_slider("workspace_speed", "Switch duration", "Base duration for workspace transitions", 1.0, 6.0, 0.5)
        ws_list.append(row)
        self._conditional_rows["workspace_speed"] = row

        sp_seg = Segmented(list(animations.SPECIAL_STYLES), "slidevert", lambda v: self._changed("special_style", v))
        self.controls["special_style"] = sp_seg
        row, _, _ = setting_row("Special workspace", "Minimized / scratchpad overlay transition", sp_seg)
        ws_list.append(row)

        ws_card.add(ws_list)
        self.content.append(ws_card)
        self._detail_cards.append(ws_card)

        # ---- Waybar & Overlays card -------------------------------------------------------------
        layer_card = Card("Waybar & Overlays")
        layer_list = glass_list()

        wb_seg = Segmented(list(animations.WAYBAR_STYLES), "slide", lambda v: self._changed("waybar_style", v))
        self.controls["waybar_style"] = wb_seg
        row, _, self.waybar_sub = setting_row("Waybar", "Slides up to hide (top edge)", wb_seg)
        layer_list.append(row)

        ly_seg = Segmented(list(animations.LAYER_STYLES), "fade", lambda v: self._changed("layer_style", v))
        self.controls["layer_style"] = ly_seg
        row, _, _ = setting_row("Launchers & popups", "Fuzzel, notifications, wlogout and eww popups", ly_seg)
        layer_list.append(row)

        row = self._build_slider("layer_speed", "Bar & overlay duration", "Base speed for Waybar and layer surfaces", 1.0, 6.0, 0.5)
        layer_list.append(row)
        self._conditional_rows["layer_speed"] = row

        layer_card.add(layer_list)
        self.content.append(layer_card)
        self._detail_cards.append(layer_card)

    # -- building ----------------------------------------------------------------------------------
    def _build_slider(
        self, key: str, title: str, sub: str, lo: float, hi: float, step: float
    ) -> Gtk.ListBoxRow:
        ctl = Gtk.Scale.new_with_range(H, lo, hi, step)
        ctl.set_draw_value(False)
        ctl.set_size_request(210, -1)
        ctl.set_valign(CENTER)
        ctl.connect("value-changed", lambda sc, k=key: self._changed(k, round(sc.get_value(), 2)))
        val = label("", ["row-title"], xalign=1.0)
        val.set_width_chars(6)
        self.controls[key] = ctl
        self.value_labels[key] = val
        widget = box(H, 10, valign=CENTER)
        widget.append(ctl)
        widget.append(val)
        row, _, _ = setting_row(title, sub, widget)
        return row

    # -- loading -----------------------------------------------------------------------------------
    def on_show(self) -> None:
        hooked = animations.hooked()
        self.hook_note.set_visible(not hooked)
        self.hook_note.set_text(
            'Changes here won\'t take effect yet: add pcall(require, "glass_animations") '
            "to look.lua so Hyprland loads the generated file." if not hooked else ""
        )
        pos = waybar.current().get("position", "top")
        self.waybar_sub.set_text(
            "Slides down to hide (bottom edge)" if pos == "bottom" else "Slides up to hide (top edge)"
        )
        saved = animations.saved()
        self._has_overrides = bool(saved)
        self.values = saved if saved else dict(animations.DEFAULTS)
        self._sync_controls()
        self._update_status()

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
        self._sync_preset_buttons()
        self._update_sensitivity()
        self._loading = False

    def _sync_preset_buttons(self) -> None:
        active_preset = animations.matching_preset(self.values) if self.values.get("enabled", True) else None
        for pkey, btn in self._preset_buttons.items():
            should = pkey == active_preset
            if btn.get_active() != should:
                btn.set_active(should)

    def _set_value_label(self, key: str, value: Any) -> None:
        if key not in self.value_labels:
            return
        if key == "speed_scale":
            self.value_labels[key].set_text(f"{float(value):.2f}×")
        else:
            ms = int(round(float(value) * 100))
            self.value_labels[key].set_text(f"{ms}ms")

    def _update_sensitivity(self) -> None:
        en = bool(self.values.get("enabled", True))
        for row in self._general_detail_rows:
            row.set_sensitive(en)
        for card in self._detail_cards:
            card.set_sensitive(en)
        if en:
            win_open_close = any(
                self.values[k] != "off"
                for k in ("window_open", "window_close", "fullscreen_close", "floating_anim")
            )
            self._conditional_rows["window_speed"].set_sensitive(win_open_close)
            self._conditional_rows["window_move_speed"].set_sensitive(bool(self.values["window_move"]))
            self._conditional_rows["focus_speed"].set_sensitive(bool(self.values["focus_fade"]))
            ws_on = self.values["workspace_style"] != "off" or self.values["special_style"] != "off"
            self._conditional_rows["workspace_speed"].set_sensitive(ws_on)
            layers_on = self.values["waybar_style"] != "off" or self.values["layer_style"] != "off"
            self._conditional_rows["layer_speed"].set_sensitive(layers_on)

    def _update_status(self) -> None:
        names = dict(animations.PRESETS)
        if not self.values.get("enabled", True):
            set_chip(self.preset_chip, "Off", "warn")
            self.set_subtitle("Animations turned off")
        else:
            preset = animations.matching_preset(self.values)
            if preset:
                label_txt = names[preset]
                set_chip(self.preset_chip, label_txt, "accent")
            else:
                label_txt = "Custom"
                set_chip(self.preset_chip, "Custom", "")
            if self._has_overrides:
                self.set_subtitle(f"{label_txt} · {float(self.values['speed_scale']):.2f}× speed")
            else:
                self.set_subtitle("Showing your Hyprland defaults")
        self.reset_btn.set_sensitive(self._has_overrides)

    # -- changing ----------------------------------------------------------------------------------
    def _on_preset_toggled(self, btn: Gtk.ToggleButton, preset_key: str) -> None:
        if self._loading:
            return
        if not btn.get_active():
            # Keep the active preset highlighted if the user clicks it again
            if animations.matching_preset(self.values) == preset_key:
                self._loading = True
                btn.set_active(True)
                self._loading = False
            return
        preset = animations.PRESET_VALUES.get(preset_key)
        if not preset:
            return
        self.values = animations.coerce({**self.values, "enabled": True, **preset})
        self._has_overrides = True
        self._sync_controls()
        self._update_status()
        self._schedule_apply()

    def _changed(self, key: str, value: Any) -> None:
        if self._loading:
            return
        self.values[key] = value
        self.values = animations.coerce(self.values)
        self._set_value_label(key, self.values[key])
        self._has_overrides = True
        self._loading = True
        self._sync_preset_buttons()
        self._update_sensitivity()
        self._loading = False
        self._update_status()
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
        bg_action(lambda: animations.apply(snapshot), self._applied)
        return GLib.SOURCE_REMOVE

    def _applied(self, res) -> None:
        self._busy = False
        if not res.ok:
            self.toast(message_of(res) or "Couldn't apply animations", error=True)
        if self._dirty:
            self._dirty = False
            self._apply()

    def reset(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._has_overrides = False
        self.values = dict(animations.DEFAULTS)
        self._sync_controls()
        self._update_status()
        bg_action(lambda: animations.apply(None), self._reset_done)

    def _reset_done(self, res) -> None:
        if not res.ok:
            self.toast(message_of(res) or "Couldn't reset animations", error=True)
            return
        self.toast("Back to your look.lua animation defaults")
