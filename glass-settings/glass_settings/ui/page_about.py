"""About: what Glass Settings found on this machine, and whether the Hyprland side is wired up."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402,F401

from .. import APP_NAME, __version__, hypr, hyprconf, paths, proc
from .async_ import bg_action
from .page import Page
from .widgets import CENTER, H, V, Card, box, chip, glass_list, icon, label, set_chip, setting_row

# (command, what it is used for, what provides it, is it required?)
TOOLS = [
    ("nmcli", "Wi-Fi", "NetworkManager", True),
    ("bluetoothctl", "Bluetooth", "BlueZ", True),
    ("pactl", "Sound", "PipeWire (through its PulseAudio layer) or PulseAudio", True),
    ("mpvpaper", "Video wallpapers", "mpvpaper", True),
    ("swaybg", "Picture wallpapers", "swaybg. Without it mpvpaper shows pictures too.", False),
    ("ffmpeg", "Video previews", "ffmpeg. Without it videos just have no preview image.", False),
    ("hyprctl", "Hyprland", "hyprctl, to find your monitors and fullscreen windows", True),
]


def _probe() -> dict:
    tools = {cmd: proc.have(cmd) for cmd, *_ in TOOLS}
    version = ""
    plugin = None   # True / False / None (unknown)
    if tools["hyprctl"]:
        version = hypr.version()
        res = proc.run(["hyprctl", "plugin", "list"], timeout=5)
        if res.ok:
            plugin = "hyprliquid" in (res.out + res.err).lower()
    return {"tools": tools, "version": version, "plugin": plugin, "login": hyprconf.status(paths.hypr_dir())}


class AboutPage(Page):
    key = "about"
    title = "About"
    subtitle = f"{APP_NAME} {__version__}"
    icon_name = "info"
    tile = "about"

    def __init__(self, win) -> None:
        super().__init__(win)

        # ---- hero ----------------------------------------------------------------------------
        hero = Card()
        row = box(H, 18, ["card-pad"])
        mark = box(H, css=["hero-tile"], valign=CENTER)
        glyph = icon("sliders-horizontal", 34)
        glyph.set_hexpand(True)
        glyph.set_vexpand(True)
        glyph.set_halign(CENTER)
        glyph.set_valign(CENTER)
        mark.append(glyph)
        text = box(V, 3, hexpand=True, valign=CENTER)
        text.append(label(APP_NAME, ["hero-name"]))
        text.append(label(f"Version {__version__}", ["row-sub"]))
        text.append(label("Wi-Fi, Bluetooth, sound and wallpaper for your Hyprland setup.", ["dim"], wrap=True))
        row.append(mark)
        row.append(text)
        hero.add(row)
        self.content.append(hero)

        # ---- tools --------------------------------------------------------------------------------
        tools = Card("What it uses")
        tl = glass_list()
        self.tool_chips: dict[str, Gtk.Label] = {}
        for cmd, what, provided_by, _required in TOOLS:
            c = chip("…")
            self.tool_chips[cmd] = c
            r, _t, _s = setting_row(what, provided_by, c)
            tl.append(r)
        tools.add(tl)
        self.content.append(tools)

        # ---- hyprland -----------------------------------------------------------------------------
        card = Card("Hyprland")
        hl = glass_list()
        self.version_val = label("…", ["dim"])
        self.version_val.set_valign(CENTER)
        r, _t, _s = setting_row("Version", "", self.version_val)
        hl.append(r)

        self.glass_chip = chip("…")
        r, _t, self.glass_sub = setting_row("Liquid glass plugin", "", self.glass_chip)
        hl.append(r)

        self.rules_chip = chip("…")
        r, _t, self.rules_sub = setting_row("Window rules", "", self.rules_chip)
        hl.append(r)

        self.login_chip = chip("…")
        r, _t, self.login_sub = setting_row("Wallpaper at login", "", self.login_chip)
        hl.append(r)

        self.dir_val = label("", ["dim"], ellipsize=True)
        self.dir_val.set_valign(CENTER)
        r, _t, _s = setting_row("Config folder", "", self.dir_val)
        hl.append(r)
        card.add(hl)
        self.content.append(card)

        credit = label("Icons: Phosphor Icons (MIT).", ["faint", "small"])
        self.content.append(credit)

    def on_show(self) -> None:
        bg_action(_probe, self._on_probe)

    def _on_probe(self, info) -> None:
        if not isinstance(info, dict):
            return
        for cmd, _what, _by, required in TOOLS:
            c = self.tool_chips[cmd]
            if info["tools"].get(cmd):
                set_chip(c, "Found", "ok")
            elif required:
                set_chip(c, "Missing", "bad")
            else:
                set_chip(c, "Not installed", "warn")

        self.version_val.set_text(info["version"] or "Unknown")

        plugin = info["plugin"]
        if plugin is True:
            set_chip(self.glass_chip, "Loaded", "ok")
            self.glass_sub.set_text("hyprliquid blurs and refracts whatever is behind the window.")
        elif plugin is False:
            set_chip(self.glass_chip, "Not detected", "warn")
            self.glass_sub.set_text("Without hyprliquid the window is only see-through, with no blur behind it.")
        else:
            set_chip(self.glass_chip, "Unknown", "")
            self.glass_sub.set_text("Couldn't ask Hyprland which plugins are loaded.")
        self.glass_sub.set_visible(True)

        lg = info["login"]
        self.dir_val.set_text(paths.tilde(lg.get("dir", "")))
        if not lg.get("found"):
            set_chip(self.rules_chip, "No Lua config", "warn")
            self.rules_sub.set_text("There is no hyprland.lua in the folder below, so there is nothing to add them to.")
            set_chip(self.login_chip, "No Lua config", "warn")
            self.login_sub.set_visible(False)
        else:
            if lg.get("rules"):
                set_chip(self.rules_chip, "Installed", "ok")
                self.rules_sub.set_text("Float, size, centre and glass settings for this window (glass_settings.lua).")
            else:
                set_chip(self.rules_chip, "Not installed", "warn")
                self.rules_sub.set_text("Run glass-settings --setup-hyprland, or the installer, to add them.")
            if lg.get("autostart"):
                set_chip(self.login_chip, "On", "ok")
                self.login_sub.set_text("Hyprland runs glass-settings --restore-wallpaper at start.")
            else:
                set_chip(self.login_chip, "Off", "warn")
                self.login_sub.set_text("Turn it on from the Wallpaper page.")
            self.login_sub.set_visible(True)
        self.rules_sub.set_visible(True)
