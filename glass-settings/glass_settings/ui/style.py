"""The liquid-glass look.

The window itself is almost transparent. The blur / refraction behind it comes from the
hyprliquid plugin, through the window rule that the installer writes into
~/.config/hypr/glass_settings.lua (that rule also switches Hyprland's own blur off for this
window). This stylesheet adds the translucent panels, the specular edge highlights and the
pill-shaped controls on top of that.

Plain templating instead of CSS variables, because GTK only learned `var()` in 4.16.
"""

from __future__ import annotations

from string import Template

# Catppuccin Mocha, like the rest of the setup.
PALETTE = {
    "rosewater": "#f5e0dc", "flamingo": "#f2cdcd", "pink": "#f5c2e7", "mauve": "#cba6f7",
    "red": "#f38ba8", "maroon": "#eba0ac", "peach": "#fab387", "yellow": "#f9e2af",
    "green": "#a6e3a1", "teal": "#94e2d5", "sky": "#89dceb", "sapphire": "#74c7ec",
    "blue": "#89b4fa", "lavender": "#b4befe",
    "text": "#cdd6f4", "subtext1": "#bac2de", "subtext0": "#a6adc8",
    "overlay2": "#9399b2", "overlay1": "#7f849c", "overlay0": "#6c7086",
    "surface2": "#585b70", "surface1": "#45475a", "surface0": "#313244",
    "base": "#1e1e2e", "mantle": "#181825", "crust": "#11111b",
}

# Gradient pairs (top, bottom) for the coloured icon tiles in the sidebar.
TILES = {
    "wifi": ("#a9c8fb", "#6b9cf0"),
    "bluetooth": ("#9fdcf4", "#4fb2dd"),
    "sound": ("#fdc9a6", "#ee8d63"),
    "wallpaper": ("#dfc6fb", "#b084ee"),
    "appearance": ("#f9e2af", "#e0b25a"),
    "animations": ("#b8c0ff", "#7b88f5"),
    "waybar": ("#89dceb", "#4fa8c9"),
    "input": ("#a6e3a1", "#5fbf74"),
    "power": ("#94e2d5", "#4eb8a9"),
    "shortcuts": ("#f5c2e7", "#d97fb8"),
    "about": ("#b9bfd6", "#858ba6"),
}


def _rgb(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    return f"{int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}"


def tokens() -> dict[str, str]:
    t: dict[str, str] = {}
    for name, value in PALETTE.items():
        t[name] = value
        t[f"{name}_rgb"] = _rgb(value)
    for name, (top, bottom) in TILES.items():
        t[f"tile_{name}_top"] = top
        t[f"tile_{name}_bottom"] = bottom
    return t


CSS = Template(
    r"""
/* ------------------------------------------------------------------ window */
window.glass-window {
  background: transparent;
  color: $text;
  font-family: "SF Pro Text", "SF Pro Display", "Inter", "Noto Sans", "Cantarell", sans-serif;
  font-size: 14px;
}

.shell {
  border-radius: 24px;
  background-color: rgba($mantle_rgb, 0.24);
  background-image: linear-gradient(155deg, rgba(255,255,255,0.10) 0%, rgba(255,255,255,0.025) 34%, rgba(255,255,255,0.0) 62%);
}

/* ------------------------------------------------------------- glass panels */
.glass, .sidebar, .card {
  background-color: rgba(255,255,255,0.045);
  background-image: linear-gradient(160deg, rgba(255,255,255,0.11), rgba(255,255,255,0.025) 46%, rgba(255,255,255,0.0));
  border: 1px solid rgba(255,255,255,0.10);
  border-radius: 22px;
  box-shadow: inset 1px 1px 0 rgba(255,255,255,0.30),
              inset -1px -1px 0 rgba(255,255,255,0.07),
              0 12px 32px rgba(0,0,0,0.20);
}

/* ------------------------------------------------------------------ sidebar */
.sidebar { padding: 12px 10px; }
.sidebar-title { font-size: 15px; font-weight: 700; color: $text; }
.sidebar-sub { font-size: 12px; color: $subtext0; }

list.nav { background: transparent; }
list.nav > row {
  margin: 2px 0;
  padding: 7px 10px;
  border-radius: 15px;
  border: 1px solid transparent;
  background-color: transparent;
  color: $subtext1;
  transition: background-color 140ms ease, box-shadow 140ms ease;
}
list.nav > row:hover { background-color: rgba(255,255,255,0.07); }
list.nav > row:selected {
  color: $text;
  background-color: rgba(255,255,255,0.10);
  background-image: linear-gradient(180deg, rgba(255,255,255,0.20), rgba(255,255,255,0.07));
  border-color: rgba(255,255,255,0.16);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.40), 0 8px 20px rgba(0,0,0,0.22);
}
list.nav > row:focus-visible { outline: 2px solid rgba($blue_rgb, 0.65); outline-offset: -2px; }
.nav-label { font-weight: 600; }

.tile {
  min-width: 30px; min-height: 30px;
  border-radius: 10px;
  color: #ffffff;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.55), inset 0 -1px 0 rgba(0,0,0,0.12), 0 3px 8px rgba(0,0,0,0.28);
}
.tile-wifi      { background-image: linear-gradient(180deg, $tile_wifi_top, $tile_wifi_bottom); }
.tile-bluetooth { background-image: linear-gradient(180deg, $tile_bluetooth_top, $tile_bluetooth_bottom); }
.tile-sound     { background-image: linear-gradient(180deg, $tile_sound_top, $tile_sound_bottom); }
.tile-wallpaper { background-image: linear-gradient(180deg, $tile_wallpaper_top, $tile_wallpaper_bottom); }
.tile-appearance { background-image: linear-gradient(180deg, $tile_appearance_top, $tile_appearance_bottom); }
.tile-animations { background-image: linear-gradient(180deg, $tile_animations_top, $tile_animations_bottom); }
.tile-waybar    { background-image: linear-gradient(180deg, $tile_waybar_top, $tile_waybar_bottom); }
.tile-input     { background-image: linear-gradient(180deg, $tile_input_top, $tile_input_bottom); }
.tile-power     { background-image: linear-gradient(180deg, $tile_power_top, $tile_power_bottom); }
.tile-shortcuts { background-image: linear-gradient(180deg, $tile_shortcuts_top, $tile_shortcuts_bottom); }
.tile-about     { background-image: linear-gradient(180deg, $tile_about_top, $tile_about_bottom); }

.app-mark {
  min-width: 34px; min-height: 34px;
  border-radius: 11px;
  color: $crust;
  background-image: linear-gradient(180deg, $lavender, $blue);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.60), 0 4px 12px rgba($blue_rgb, 0.34);
}
.hero-tile {
  min-width: 68px; min-height: 68px;
  border-radius: 20px;
  color: $crust;
  background-image: linear-gradient(180deg, $lavender, $blue);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.60), 0 10px 26px rgba($blue_rgb, 0.36);
}
.hero-name { font-size: 22px; font-weight: 700; color: $text; }

/* --------------------------------------------------------------- page chrome */
.page-title { font-size: 28px; font-weight: 700; color: $text; }
.page-subtitle { font-size: 13px; color: $subtext0; }

.card { padding: 0; }
.card-head { padding: 14px 18px 4px 18px; }
.card-title { font-size: 12px; font-weight: 700; color: $subtext0; }
.card-pad { padding: 16px 18px; }

.row-box { padding: 12px 16px; }
.row-title { font-size: 14px; font-weight: 600; color: $text; }
.row-sub { font-size: 12px; color: $subtext0; }
.dim { color: $subtext0; }
.faint { color: $overlay1; }
.small { font-size: 12px; }
.error-text { color: $red; font-size: 12px; }
.ok-text { color: $green; }

list.glass-list { background: transparent; }
list.glass-list > row {
  background-color: transparent;
  padding: 0;
  border-top: 1px solid rgba(255,255,255,0.075);
  transition: background-color 120ms ease;
}
list.glass-list > row:first-child { border-top-color: transparent; border-top-left-radius: 21px; border-top-right-radius: 21px; }
list.glass-list > row:last-child { border-bottom-left-radius: 21px; border-bottom-right-radius: 21px; }
list.glass-list > row.hoverable:hover { background-color: rgba(255,255,255,0.055); }
list.glass-list > row:focus-visible { outline: 2px solid rgba($blue_rgb, 0.6); outline-offset: -2px; }

.chip {
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px; font-weight: 600;
  color: $subtext1;
  background-color: rgba(255,255,255,0.10);
  border: 1px solid rgba(255,255,255,0.08);
}
.chip.ok { color: $green; background-color: rgba($green_rgb, 0.14); border-color: rgba($green_rgb, 0.18); }
.chip.warn { color: $yellow; background-color: rgba($yellow_rgb, 0.13); border-color: rgba($yellow_rgb, 0.18); }
.chip.bad { color: $red; background-color: rgba($red_rgb, 0.13); border-color: rgba($red_rgb, 0.18); }
.chip.accent { color: $blue; background-color: rgba($blue_rgb, 0.15); border-color: rgba($blue_rgb, 0.20); }

.dev-icon {
  min-width: 36px; min-height: 36px;
  border-radius: 12px;
  color: $subtext1;
  background-color: rgba(255,255,255,0.075);
  border: 1px solid rgba(255,255,255,0.08);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.18);
}
.dev-icon.on { color: $crust; background-image: linear-gradient(180deg, $lavender, $blue); border-color: rgba(255,255,255,0.35); box-shadow: inset 0 1px 0 rgba(255,255,255,0.5), 0 4px 12px rgba($blue_rgb, 0.30); }
.check { color: $blue; }

/* ------------------------------------------------------------------ buttons */
button.btn {
  min-height: 20px;
  padding: 7px 16px;
  border-radius: 999px;
  border: 1px solid rgba(255,255,255,0.17);
  background-color: transparent;
  background-image: linear-gradient(180deg, rgba(255,255,255,0.17), rgba(255,255,255,0.07));
  color: $text;
  font-weight: 600;
  text-shadow: none;
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.30), 0 4px 12px rgba(0,0,0,0.18);
  transition: box-shadow 120ms ease, opacity 120ms ease;
}
button.btn:hover { background-image: linear-gradient(180deg, rgba(255,255,255,0.26), rgba(255,255,255,0.12)); }
button.btn:active { background-image: linear-gradient(180deg, rgba(255,255,255,0.05), rgba(255,255,255,0.12)); box-shadow: inset 0 1px 3px rgba(0,0,0,0.28); }
button.btn:disabled { opacity: 0.42; }
button.btn:focus-visible { outline: 2px solid rgba($blue_rgb, 0.7); outline-offset: 2px; }

button.btn.accent {
  color: $crust;
  border-color: rgba(255,255,255,0.42);
  background-image: linear-gradient(180deg, $lavender, $blue);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.60), 0 8px 20px rgba($blue_rgb, 0.34);
}
button.btn.accent:hover { background-image: linear-gradient(180deg, #c8cfff, #9bc2fb); }
button.btn.accent:active { background-image: linear-gradient(180deg, #8a99f0, #78a6ef); }
button.btn.danger { color: $red; }
button.btn.ghost { background-image: none; border-color: transparent; box-shadow: none; }
button.btn.ghost:hover { background-color: rgba(255,255,255,0.10); background-image: none; }
button.btn.icon { padding: 0; min-width: 34px; min-height: 34px; }
button.btn.close:hover { background-color: rgba($red_rgb, 0.22); color: $red; }

/* ------------------------------------------------------------------ switches */
switch {
  min-width: 52px; min-height: 30px;
  border-radius: 999px;
  background-image: none;
  background-color: rgba(255,255,255,0.14);
  border: 1px solid rgba(255,255,255,0.16);
  box-shadow: inset 0 1px 3px rgba(0,0,0,0.30);
  color: transparent;
  transition: background-color 160ms ease, box-shadow 160ms ease;
}
switch:checked {
  background-image: linear-gradient(180deg, $lavender, $blue);
  border-color: rgba(255,255,255,0.38);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.45), 0 0 16px rgba($blue_rgb, 0.38);
}
switch:disabled { opacity: 0.45; }
switch slider {
  min-width: 24px; min-height: 24px;
  margin: 2px;
  border-radius: 999px;
  background-image: linear-gradient(180deg, #ffffff, #dde1f2);
  border: 1px solid rgba(255,255,255,0.70);
  box-shadow: 0 2px 7px rgba(0,0,0,0.38);
}
switch:focus-visible { outline: 2px solid rgba($blue_rgb, 0.7); outline-offset: 2px; }

/* -------------------------------------------------------------------- sliders */
scale { padding: 10px 0; }
scale trough {
  min-height: 8px;
  border-radius: 999px;
  border: none;
  background-color: rgba(255,255,255,0.14);
  box-shadow: inset 0 1px 2px rgba(0,0,0,0.32);
}
scale highlight {
  margin: 0;                   /* the default theme gives it -1px, which GTK warns about */
  min-height: 8px;
  border-radius: 999px;
  border: none;
  background-image: linear-gradient(90deg, $lavender, $blue);
  box-shadow: 0 0 12px rgba($blue_rgb, 0.35);
}
scale slider {
  min-width: 24px; min-height: 24px;
  margin: -9px;
  border-radius: 999px;
  background-image: linear-gradient(180deg, #ffffff, #dde1f2);
  border: 1px solid rgba(255,255,255,0.72);
  box-shadow: 0 3px 10px rgba(0,0,0,0.40);
  outline-color: transparent;
}
scale:disabled { opacity: 0.45; }

/* ------------------------------------------------------------------- entries */
entry {
  min-height: 22px;
  padding: 8px 14px;
  border-radius: 14px;
  color: $text;
  caret-color: $text;
  background-image: none;
  background-color: rgba(0,0,0,0.24);
  border: 1px solid rgba(255,255,255,0.14);
  box-shadow: inset 0 1px 3px rgba(0,0,0,0.32);
}
entry:focus-within { border-color: rgba($blue_rgb, 0.85); box-shadow: inset 0 1px 3px rgba(0,0,0,0.32), 0 0 0 3px rgba($blue_rgb, 0.22); }
entry selection { background-color: rgba($blue_rgb, 0.45); color: $text; }
entry placeholder { color: $overlay1; }

/* ------------------------------------------------------ segmented (fit modes) */
.seg {
  padding: 3px;
  border-radius: 999px;
  background-color: rgba(0,0,0,0.22);
  border: 1px solid rgba(255,255,255,0.10);
  box-shadow: inset 0 1px 3px rgba(0,0,0,0.28);
}
.seg button {
  min-height: 20px;
  padding: 5px 16px;
  border-radius: 999px;
  border: 1px solid transparent;
  background-image: none;
  background-color: transparent;
  box-shadow: none;
  color: $subtext0;
  font-weight: 600;
}
.seg button:hover { color: $text; }
.seg button:checked {
  color: $text;
  border-color: rgba(255,255,255,0.20);
  background-image: linear-gradient(180deg, rgba(255,255,255,0.30), rgba(255,255,255,0.14));
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.42), 0 3px 10px rgba(0,0,0,0.26);
}
.seg button:disabled { opacity: 0.45; }

/* ----------------------------------------------------------- wallpaper bits */
flowboxchild { padding: 0; margin: 0; background: transparent; border-radius: 14px; }
.preview {
  border-radius: 14px;
  background-color: rgba(0,0,0,0.26);
  border: 1px solid rgba(255,255,255,0.12);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.18), 0 14px 36px rgba(0,0,0,0.32);
}
.badge {
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 12px; font-weight: 600;
  color: $text;
  background-color: rgba($crust_rgb, 0.58);
  border: 1px solid rgba(255,255,255,0.20);
}
button.thumb {
  padding: 0;
  border-radius: 14px;
  border: 2px solid rgba(255,255,255,0.10);
  background-image: none;
  background-color: rgba(0,0,0,0.22);
  box-shadow: 0 6px 16px rgba(0,0,0,0.26);
  transition: border-color 140ms ease;
}
button.thumb:hover { border-color: rgba(255,255,255,0.40); }
button.thumb.current { border-color: $blue; box-shadow: 0 0 0 3px rgba($blue_rgb, 0.22), 0 6px 16px rgba(0,0,0,0.26); }

/* ------------------------------------------------------------- empty / toast */
.empty-icon { color: $overlay1; }
.empty-title { font-size: 18px; font-weight: 700; color: $text; }
.empty-text { font-size: 13px; color: $subtext0; }

.toast {
  padding: 10px 20px;
  border-radius: 999px;
  color: $text;
  font-weight: 600;
  background-color: rgba($mantle_rgb, 0.86);
  border: 1px solid rgba(255,255,255,0.20);
  box-shadow: inset 0 1px 0 rgba(255,255,255,0.22), 0 14px 34px rgba(0,0,0,0.45);
}
.toast.error { color: $red; border-color: rgba($red_rgb, 0.40); }

/* --------------------------------------------------------- scrollbars, misc */
scrollbar { background: transparent; border: none; }
scrollbar slider { min-width: 6px; min-height: 40px; border-radius: 999px; background-color: rgba(255,255,255,0.26); }
scrollbar slider:hover { background-color: rgba(255,255,255,0.44); }
tooltip, tooltip.background {
  border-radius: 10px;
  color: $text;
  background-color: rgba($mantle_rgb, 0.94);
  border: 1px solid rgba(255,255,255,0.16);
}
tooltip label { color: $text; }
spinner { color: $blue; }
separator { background-color: rgba(255,255,255,0.08); min-height: 1px; }
"""
)


def css_text() -> str:
    return CSS.substitute(tokens())
