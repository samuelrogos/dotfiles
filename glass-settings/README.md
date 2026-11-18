# Glass Settings

A small settings app for an Arch + Hyprland setup: **Wi-Fi, Bluetooth, Sound, Wallpaper, Appearance, Input and Shortcuts** in one
liquid-glass window. GTK 4 and Python, no libadwaita. It drives the tools you already have
(NetworkManager, BlueZ, PipeWire/PulseAudio, mpvpaper) and is themed Catppuccin Mocha to match the dotfiles
it was made for.

![Wallpaper page](docs/screenshot-wallpaper.jpg)

<sub>The screenshots use made-up networks and devices and a simulated backdrop. On your machine the blur and
refraction behind the window are drawn by the hyprliquid plugin.</sub>

| Page | What it does |
|---|---|
| **Wi-Fi** | on/off switch, scan, join open or password-protected networks, reconnect to saved ones, disconnect, forget |
| **Bluetooth** | on/off, scan, pair / connect / disconnect / forget, battery level when the device reports it |
| **Sound** | choose the output and input device, volume slider and mute for the one in use |
| **Wallpaper** | pick a **video** (loops) or a **picture**, preview, Fill / Fit / Stretch, pause while a window is fullscreen, hardware decoding, start with Hyprland, recent list |
| **Appearance** | gaps, border width, corner rounding, window opacity, blur, shadows, animations |
| **Input** | key repeat rate and delay, Num Lock, pointer speed, natural scrolling, focus follows mouse |
| **Shortcuts** | every key binding Hyprland has loaded, with search (read-only; edit them in `keybinds.lua`) |
| **About** | which tools were found and whether the Hyprland integration is set up |

<p>
<img src="docs/screenshot-wifi.jpg" width="49%"> <img src="docs/screenshot-bluetooth.jpg" width="49%">
</p>

## Install

```sh
tar xf glass-settings-0.1.0.tar.gz
cd glass-settings
./install.sh          # shows what it would change in ~/.config/hypr, then asks
hyprctl reload        # so the new window rules apply
```

Run it as your normal user, not with sudo. `./install.sh --dry-run` shows everything and writes nothing;
`--no-hypr` installs the app and leaves your Hyprland config alone; `-y` skips the question.

Only Python and GTK are required. Everything else is optional, and a page simply tells you what it is missing.

| For | Package |
|---|---|
| the app | `python` `python-gobject` `gtk4` (GTK 4.10 or newer) |
| Wi-Fi | `networkmanager` |
| Bluetooth | `bluez` `bluez-utils` (and `systemctl enable --now bluetooth`) |
| Sound | `pipewire-pulse` (or PulseAudio) and `libpulse` for `pactl` |
| video wallpapers | `mpvpaper` (AUR) |
| picture wallpapers | `swaybg`; without it mpvpaper shows pictures too |
| video previews | `ffmpeg` |

## What the installer changes

Outside your Hyprland folder: `~/.local/bin/glass-settings`, `~/.local/share/glass-settings/` (the app and a
copy of `uninstall.sh`), a menu entry and an icon.

Inside `~/.config/hypr`, four files, every edit marked so it can be undone exactly:

| File | Change |
|---|---|
| `glass_settings.lua` (new) | float and centre rule for the window, plus the hyprliquid glass rule |
| `hyprland.lua` | one line: `require("glass_settings") -- glass-settings`, after your last `require` |
| `autostart.lua` | your mpvpaper "Wallpaper" block is **commented out** (each line starts with `-- gs-off:`) and replaced by a small block that runs `glass-settings --restore-wallpaper` |
| `scripts/wallpaper-reload.sh` | if it is a hand-written wallpaper script, it now calls the app first; the old lines stay as comments |

Your current wallpaper (video, scaling, hardware decoding, pause setting) is read from the old block and
imported, so the next login looks the same. `wallpaper-pause.sh` stays on disk but is no longer started; the
app has its own fullscreen watcher. `keybinds.lua`, `look.lua`, `windowrules.lua` and the rest are not touched.

Before the first change, the originals are copied to `~/.local/state/glass-settings/backups/<date-time>/`.
If `~/.config/hypr` is a clone or a symlink into your dotfiles repo, the edits land in the repo and show up in
`git diff`.

If the installer can't read a video path out of your autostart block (or finds several wallpaper blocks), it
leaves `autostart.lua` alone and says so; the rest still works and you choose the wallpaper in the app.

## Uninstall

```sh
~/.local/share/glass-settings/uninstall.sh      # or ./uninstall.sh from the unpacked folder
```

Your Hyprland files go back exactly as they were. The wallpaper on screen keeps playing; at your next login your
original autostart block is back in charge. Your saved wallpaper choice, thumbnails and the backups are kept
unless you add `--purge`. `--dry-run` previews, `--keep-hypr` leaves the Hyprland folder alone.

## Using it

Open **Glass Settings** from your launcher, or run `glass-settings` (`--page wallpaper` opens a given page).
`Esc` / `Ctrl+W` close it, `Ctrl+1` to `Ctrl+8` switch pages. A second launch just raises the open window.

A keybind in `keybinds.lua` (`SUPER + I` is free in your current file):

```lua
hl.bind(mainMod .. " + I", hl.dsp.exec_cmd("glass-settings"))
```

Other commands: `--restore-wallpaper`, `--stop-wallpaper`, `--setup-hyprland [--dry-run]`, `--remove-hyprland`.

### Appearance and Input

These pages never edit your `look.lua` or `input.lua`. A change is saved to `config.json` and written to
one generated file, `~/.config/hypr/glass_overrides.lua`, which `glass_settings.lua` loads last, so it wins over
your own values. The app then runs `hyprctl reload`. **Reset** (top right) empties the file and your own config
applies again. The sliders show what Hyprland is using right now (`hyprctl getoption`), not what is in the file.
Re-run `./install.sh` after updating so `glass_settings.lua` contains the line that loads the generated file.
Options that need a restart (cursor theme, keyboard layout) are not offered.

### Wallpaper

- **Video:** `mpvpaper -o "no-audio loop hwdec=auto ..." <monitor> <file>` on every monitor that
  `hyprctl monitors` reports, the same shape as the line it replaces. Fill adds `panscan=1.0`, Stretch adds
  `no-keepaspect`, Fit adds nothing.
- **Picture:** `swaybg -o <monitor> -i <file> -m fill|fit|stretch`, or mpvpaper if swaybg isn't installed.
- **Pause in fullscreen:** a small helper (`glass-settings --watch-fullscreen`) listens to Hyprland's events and
  pauses mpvpaper (SIGSTOP) while a window is *fullscreen* on that monitor, then resumes it (SIGCONT). Maximized
  windows don't pause it, same rule as your `wallpaper-pause.sh`.
- Changing the file or an option applies immediately and is saved to `~/.config/glass-settings/config.json`; it
  is only saved if applying worked. Previews are cached in `~/.cache/glass-settings/`.

## How the glass works

The window is transparent. The blur and refraction come from **hyprliquid**, through the window rule in
`glass_settings.lua`, which copies the recipe of your kitty and thunar rules: `effect = liquid_glass`, rounding
24, `tint_color = rgba(0x1a, 0x1b, 0x26, 0.5)`, no border, no shadow, and `no_blur = true` so Hyprland's own blur
doesn't stack on top. The rule sits behind `if hl.plugin.hyprliquid`, so without the plugin the window is simply
translucent.

The app adds its own light panels, edge highlights and pill controls on top (`glass_settings/ui/style.py`). The
two tints add up: for a lighter or darker window change the alpha of `tint_color` in `glass_settings.lua` first,
then the `0.24` in `.shell` in `style.py`. Re-running the installer rewrites `glass_settings.lua` (the old copy
goes to the backups folder), so keep any tuning somewhere else or re-apply it.

## Limits

- Lua-based Hyprland configs only (`hyprland.lua`). The app itself runs without any of that.
- Wi-Fi: no 802.1X enterprise networks (it tells you to use `nm-connection-editor`), hidden networks aren't
  listed, and the password is handed to `nmcli` on its command line, so another user on the same machine could
  see it in `ps` for the few seconds the join takes.
- Bluetooth: pairing is "Just Works" only (headphones, speakers, mice, phones). Devices that ask for a PIN
  need `bluetoothctl` by hand.
- Sound: volume and mute for the device in use; no per-app volumes.
- Appearance / Input: a fixed list of common options; anything else stays in your own Lua files.
- Shortcuts: read-only. The binding list comes from `hyprctl binds`, and I couldn't check how it describes Lua-defined binds.
- Wallpaper: one wallpaper on all monitors. `--page` is ignored when a window is already open.

## Troubleshooting

- **Not floating, or no glass:** `hyprctl clients` should list the window with class `dev.glass.Settings`, and
  `hyprctl plugin list` should list hyprliquid. If you load the plugin from a `hyprland.start` handler, run
  `hyprctl reload` once after login. I couldn't test the load order here.
- **Flicker or a blank window on NVIDIA:** try `GSK_RENDERER=ngl glass-settings` (or `cairo`). If one helps, set it
  wherever you keep your other environment variables.
- **A page says something isn't available:** the About page shows which tool is missing. Sound needs `pactl` and a
  running PipeWire-pulse or PulseAudio server.
- **Wallpaper doesn't come back at login:** run `glass-settings --restore-wallpaper` in a terminal and read the
  message.
- **Another Python:** `GLASS_SETTINGS_PYTHON=/path/to/python ./install.sh` makes the launcher use it.

## Development

```sh
python -m pytest                                   # needs pytest, lupa and gcc
GDK_BACKEND=x11 GSK_RENDERER=cairo xvfb-run -a dbus-run-session -- python3 tests/ui_harness.py /tmp/shots
```

What was checked, and how:

- The backends (nmcli, bluetoothctl, pactl, wallpaper planning, the watcher) against recorded output and against
  fake command-line tools in `tests/fakebin`.
- The Lua patching by running the generated Lua with a stubbed `hl` API, against verbatim copies of your
  `autostart.lua`, `hyprland.lua` and `wallpaper-reload.sh` (`tests/fixtures/hypr`), including byte-exact
  round trips.
- The real window under Xvfb with those fake tools: 81 click-through checks over every page.
- `install.sh` and `uninstall.sh` in a throwaway home folder: install, reinstall, uninstall, `--prefix`,
  `--purge`, `--dry-run`, the prompt.

What was **not** checked: real NetworkManager, BlueZ (especially PIN pairing), PipeWire, a running Hyprland with
hyprliquid, Wayland rendering (the window was rendered on X11 with the cairo renderer) and the GTK file-chooser
portal. If something misbehaves, start there.

```
glass_settings/   the app: ui/ holds the GTK pages, the other modules are the backends
bin/              launcher          data/   desktop entry and app icon
tests/            pytest suite, UI harness, fake system tools
```

Icons are [Phosphor Icons](https://phosphoricons.com) (MIT); the licence text is in
`glass_settings/data/icons/PHOSPHOR-LICENSE.txt`.
