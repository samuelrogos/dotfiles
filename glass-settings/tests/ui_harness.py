#!/usr/bin/env python3
"""Drive the real Glass Settings window against fake system commands and take screenshots.

Needs a display. Run it like this (system Python, because it has PyGObject):

    GDK_SCALE=2 GSK_RENDERER=cairo GTK_A11Y=none \
    xvfb-run -a -s "-screen 0 2600x1700x24" dbus-run-session -- \
        /usr/bin/python3.12 tests/ui_harness.py OUTDIR [--size 1040x700]

What it does: creates an isolated HOME with sample wallpapers and a copy of the fixture Hyprland
config, puts fake nmcli / bluetoothctl / pactl / hyprctl / mpvpaper / swaybg first in PATH, opens
the window, clicks through every page like a user would, and checks the effect on the fake system
state after each action. Screenshots (transparent PNGs, the window only) go to OUTDIR.
Exit status is 1 when a check fails.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKE = ROOT / "tests" / "fakebin"


def build_environment(work: Path) -> dict:
    """Create the sandbox and return the paths the script needs."""
    home = work / "home"
    run = work / "run"
    bindir = work / "bin"
    for d in (home, run, bindir):
        d.mkdir(parents=True, exist_ok=True)
    os.chmod(run, 0o700)
    for name in ("nmcli", "bluetoothctl", "pactl", "hyprctl", "rfkill"):
        link = bindir / name
        if not link.exists():
            link.symlink_to(FAKE / "fakecli.py")
    wp = bindir / "mpvpaper"
    subprocess.run(["gcc", "-O1", "-o", str(wp), str(FAKE / "fakewp.c")], check=True)
    shutil.copy(wp, bindir / "swaybg")

    hypr = home / ".config" / "hypr"
    shutil.copytree(ROOT / "tests" / "fixtures" / "hypr", hypr)

    pics = home / "Pictures"
    vids = home / "Videos"
    pics.mkdir()
    vids.mkdir()
    video = vids / "aurora-loop.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
         "gradients=size=1920x1080:duration=3:rate=24:speed=0.03:c0=0x1e1e2e:c1=0xcba6f7:c2=0x89b4fa:c3=0xf5c2e7:nb_colors=4",
         "-pix_fmt", "yuv420p", str(video)],
        check=True,
    )
    images = []
    for i, (name, seed) in enumerate((("mountains.jpg", 11), ("dunes.png", 23), ("harbour.jpg", 5))):
        path = pics / name
        subprocess.run(["convert", "-seed", str(seed), "-size", "1920x1080", "plasma:fractal", "-blur", "0x5", str(path)], check=True)
        images.append(path)
    (pics / "notes.txt").write_text("not a wallpaper\n")

    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(run),
        "GLASS_HYPR_DIR": str(hypr),
        "GLASS_SETTINGS_BIN": "/opt/glass/bin/glass-settings",
        "FAKE_STATE": str(work / "state.json"),
        "FAKE_DELAY": "0.5",
        "FAKE_SCAN": "1.2",
        "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
        "PYTHONPATH": str(ROOT),
        "GSETTINGS_BACKEND": "memory",
    }
    os.environ.update(env)
    os.environ.pop("FAKE_MODE", None)

    # A listening socket where Hyprland's event socket would be, so that the fullscreen watcher
    # (a separate process that the app starts for videos) believes Hyprland is running.
    import socket
    import threading

    sig = "glasstest"
    sock_dir = run / "hypr" / sig
    sock_dir.mkdir(parents=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(sock_dir / ".socket2.sock"))
    server.listen(8)
    held = []

    def serve() -> None:
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            held.append(conn)   # keep it open and silent, like Hyprland with nothing happening

    threading.Thread(target=serve, daemon=True).start()
    os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = sig
    return {"home": home, "hypr": hypr, "video": str(video), "images": [str(p) for p in images], "state": work / "state.json"}


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out_dir = Path(args[0] if args else "ui-shots").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    size = (1040, 700)
    if "--size" in sys.argv:
        w, h = sys.argv[sys.argv.index("--size") + 1].split("x")
        size = (int(w), int(h))

    work = Path(tempfile.mkdtemp(prefix="glass-ui-"))
    env = build_environment(work)

    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    gi.require_version("Graphene", "1.0")
    from gi.repository import GLib, Gdk, Graphene, Gtk

    sys.path.insert(0, str(ROOT))
    from glass_settings import APP_ID, APP_NAME, config, wallpaper
    from glass_settings.ui import app as appmod

    failures: list[str] = []
    checks = 0

    def check(name: str, cond, detail: str = "") -> bool:
        nonlocal checks
        checks += 1
        mark = "ok  " if cond else "FAIL"
        print(f"  [{mark}] {name}" + (f"  ({detail})" if detail and not cond else ""), flush=True)
        if not cond:
            failures.append(name)
        return bool(cond)

    def state() -> dict:
        return json.loads(Path(env["state"]).read_text())

    def walk(widget):
        yield widget
        child = widget.get_first_child()
        while child is not None:
            yield from walk(child)
            child = child.get_next_sibling()

    def wait_for(cond, timeout=6000, step=100):
        waited = 0
        while waited <= timeout:
            if cond():
                return True
            yield step
            waited += step
        return False

    # ---------------------------------------------------------------------------- screenshots
    seen_icons: set[str] = set()

    def shot(win, name: str) -> None:
        w, h = win.get_width(), win.get_height()
        scale = win.get_scale_factor()
        paintable = Gtk.WidgetPaintable.new(win)
        snap = Gtk.Snapshot()
        snap.scale(scale, scale)
        paintable.snapshot(snap, w, h)
        node = snap.to_node()
        if node is None:
            check(f"screenshot {name} has content", False)
            return
        texture = win.get_native().get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w * scale, h * scale))
        texture.save_to_png(str(out_dir / f"{name}.png"))
        for widget in walk(win):
            if isinstance(widget, Gtk.Image) and widget.get_icon_name():
                seen_icons.add(widget.get_icon_name())

    # ---------------------------------------------------------------------------------- script
    def script(win):
        wifi, bt, snd, wp, about = (win.pages[k] for k in ("wifi", "bluetooth", "sound", "wallpaper", "about"))

        print("\nWi-Fi", flush=True)
        ok = yield from wait_for(lambda: wifi.st is not None and len(wifi.rows) >= 7)
        check("lists the 7 fake networks", ok, f"{len(wifi.rows)} rows")
        check("connected network sorts first", wifi.list.get_row_at_index(0).ssid == "Home-5G")
        check("colon in an SSID is unescaped", "Lab: 5GHz" in wifi.rows)
        check("subtitle names the network", "Home-5G" in wifi._subtitle.get_text(), wifi._subtitle.get_text())
        yield 400
        shot(win, "01-wifi")

        row = wifi.rows["Library WiFi"]
        row.on_action()
        yield 500
        check("secured+unsaved network opens the password box", row.reveal.get_reveal_child())
        row.entry.set_text("nope")
        row.on_join()
        ok = yield from wait_for(lambda: row.error.get_visible(), 6000)
        check("wrong password shows a readable error", ok and "Wrong password" in row.error.get_text(), row.error.get_text())
        check("wrong password: not connected", state()["wifi"]["connected"] == "Home-5G")
        yield 400
        shot(win, "02-wifi-wrong-password")
        row.entry.set_text("open sesame")
        row.on_join()
        ok = yield from wait_for(lambda: state()["wifi"]["connected"] == "Library WiFi", 6000)
        check("right password connects", ok)
        yield 900
        check("password box closes after joining", not wifi.rows["Library WiFi"].reveal.get_reveal_child())
        check("joined network moves to the top", wifi.list.get_row_at_index(0).ssid == "Library WiFi")
        shot(win, "03-wifi-joined")

        wifi.rows["Office-Corp"].on_action()
        yield 300
        check("enterprise network explains itself", "802.1X" in wifi.rows["Office-Corp"].error.get_text())
        wifi.rows["Office-Corp"].show_error("")

        wifi.forget(wifi.rows["Neighbours"])
        ok = yield from wait_for(lambda: "Neighbours" not in state()["wifi"]["saved"], 4000)
        check("forget removes the saved profile", ok)
        wifi.disconnect(wifi.rows["Library WiFi"])
        ok = yield from wait_for(lambda: state()["wifi"]["connected"] is None, 4000)
        check("disconnect works", ok)
        yield 1200

        wifi._set_radio(False)
        ok = yield from wait_for(lambda: wifi.empty.get_visible() and not wifi.card.get_visible(), 6000)
        check("radio off shows the 'Wi-Fi is off' state", ok)
        yield 400
        shot(win, "04-wifi-off")
        check("radio switch follows the state", not wifi.radio.get_active())
        wifi.empty.action.emit("clicked")
        ok = yield from wait_for(lambda: wifi.card.get_visible() and wifi.radio.get_active(), 7000)
        check("'Turn on Wi-Fi' button works", ok)

        os.environ["FAKE_MODE"] = "nm-off"
        wifi.refresh()
        ok = yield from wait_for(lambda: wifi.empty.get_visible() and "isn't available" in wifi.empty.title.get_text(), 4000)
        check("NetworkManager down shows an explanation", ok, wifi.empty.title.get_text())
        yield 300
        shot(win, "05-wifi-unavailable")
        os.environ.pop("FAKE_MODE")
        wifi.refresh()
        yield from wait_for(lambda: wifi.card.get_visible(), 4000)

        print("\nBluetooth", flush=True)
        win.show_page("bluetooth")
        ok = yield from wait_for(lambda: bt.st is not None and len(bt.paired_rows) == 2, 6000)
        check("shows the 2 paired devices", ok, f"{list(bt.paired_rows)}")
        ok = yield from wait_for(lambda: len(bt.nearby_rows) >= 3, 9000)
        check("auto-scan finds the nearby devices", ok, f"{list(bt.nearby_rows)}")
        check("unnamed device is not listed", "4C:1A:2B:3C:4D:5E" not in bt.nearby_rows)
        check("connected device sorts first", bt.paired_list.get_row_at_index(0).mac == "AA:BB:CC:DD:EE:01")
        yield 500
        shot(win, "06-bluetooth")

        jbl = bt.nearby_rows["AA:BB:CC:DD:EE:04"]
        os.environ["FAKE_DELAY"] = "2.5"   # long enough to refresh in the gap between "paired" and "connected"
        jbl.on_action()
        yield 250
        check("pairing shows a busy row", jbl.busy and jbl.spin.get_visible())
        shot(win, "07-bluetooth-pairing")
        ok = yield from wait_for(lambda: state()["bt"]["devices"][3].get("paired") is True and bool(bt._busy), 9000, step=50)
        check("the device is paired while the connect step is still running", ok)
        bt.refresh()
        ok = yield from wait_for(lambda: "AA:BB:CC:DD:EE:04" in bt.paired_rows, 4000, step=50)
        check("paired device moves to My devices", ok)
        moved = bt.paired_rows.get("AA:BB:CC:DD:EE:04")
        check("the moved row keeps its spinner while connecting",
              bool(bt._busy) and moved is not None and moved.busy and moved.spin.get_visible(), f"busy={bt._busy}")
        ok = yield from wait_for(lambda: not bt._busy, 9000)
        os.environ.pop("FAKE_DELAY", None)
        check("pairing finishes", ok)
        check("it is connected after pairing", state()["bt"]["devices"][3].get("connected") is True)
        moved = bt.paired_rows.get("AA:BB:CC:DD:EE:04")
        check("the spinner is gone afterwards", moved is not None and not moved.busy and not moved.spin.get_visible())

        pin = bt.nearby_rows["AA:BB:CC:DD:EE:05"]
        pin.on_action()
        ok = yield from wait_for(lambda: pin.error.get_visible(), 6000)
        check("a device that needs a PIN says so", ok and "PIN" in pin.error.get_text(), pin.error.get_text())
        yield 500
        shot(win, "08-bluetooth-error")

        bt.disconnect(bt.paired_rows["AA:BB:CC:DD:EE:01"])
        ok = yield from wait_for(lambda: state()["bt"]["devices"][0]["connected"] is False, 5000)
        check("disconnect works", ok)
        bt.forget(bt.paired_rows["AA:BB:CC:DD:EE:02"])
        ok = yield from wait_for(lambda: state()["bt"]["devices"][1]["paired"] is False, 5000)
        check("forget unpairs", ok)
        yield 800

        bt.power.set_active(False)
        ok = yield from wait_for(lambda: bt.empty.get_visible() and not bt.paired_card.get_visible(), 6000)
        check("power off shows the 'Bluetooth is off' state", ok)
        yield 400
        shot(win, "09-bluetooth-off")
        bt.empty.action.emit("clicked")
        ok = yield from wait_for(lambda: bt.paired_card.get_visible() and bt.power.get_active(), 7000)
        check("'Turn on Bluetooth' works", ok)

        os.environ["FAKE_MODE"] = "bt-noadapter"
        bt.refresh()
        ok = yield from wait_for(lambda: bt.empty.get_visible() and "isn't available" in bt.empty.title.get_text(), 4000)
        check("no adapter shows an explanation", ok)
        os.environ.pop("FAKE_MODE")
        bt.refresh()
        yield from wait_for(lambda: bt.paired_card.get_visible(), 4000)

        print("\nSound", flush=True)
        win.show_page("sound")
        ok = yield from wait_for(lambda: len(snd.output.rows) == 4 and len(snd.input.rows) == 2, 5000)
        check("4 outputs and 2 inputs (monitor source hidden)", ok, f"{len(snd.output.rows)}/{len(snd.input.rows)}")
        check("default output is marked", snd.output.current is not None and snd.output.current.default)
        check("slider shows the volume", round(snd.output.scale.get_value()) == 62, str(snd.output.scale.get_value()))
        yield 400
        shot(win, "10-sound")

        snd.output.scale.set_value(25)
        ok = yield from wait_for(lambda: state()["audio"]["sinks"][0]["volume"] == 25, 3000)
        check("slider sets the volume (debounced)", ok)
        yield 1800
        check("slider isn't fought by the refresh", round(snd.output.scale.get_value()) == 25)
        snd.output._toggle_mute()
        ok = yield from wait_for(lambda: state()["audio"]["sinks"][0]["mute"] is True, 3000)
        check("mute button mutes", ok)
        hdmi = snd.output.rows["alsa_output.pci-0000_0a_00.1.hdmi-stereo"]
        snd.output.list.emit("row-activated", hdmi)
        ok = yield from wait_for(lambda: state()["audio"]["default_sink"].endswith("hdmi-stereo"), 3000)
        check("clicking a device makes it the default", ok)
        yield 1200
        check("check mark follows the default", hdmi.check.get_visible())
        check("slider shows the new device's volume", round(snd.output.scale.get_value()) == 100, str(snd.output.scale.get_value()))
        shot(win, "11-sound-changed")

        os.environ["FAKE_MODE"] = "no-audio"
        snd.refresh()
        ok = yield from wait_for(lambda: snd.empty.get_visible(), 4000)
        check("audio server down shows an explanation", ok)
        yield 300
        shot(win, "12-sound-unavailable")
        os.environ.pop("FAKE_MODE")
        snd.refresh()
        yield from wait_for(lambda: snd.output.card.get_visible(), 4000)

        print("\nWallpaper", flush=True)
        video, images = env["video"], env["images"]
        cfg = config.load()
        cfg["wallpaper"].update(path=video, recent=[video, *images])
        cfg["last_monitors"] = ["DP-1", "DP-2"]
        config.save(cfg)
        # something is "running", as after a login with the old setup
        old = subprocess.Popen(["mpvpaper", "-o", "no-audio loop", "DP-1", video], start_new_session=True)
        yield 300
        win.show_page("about")       # leave and come back, so the page re-reads the config
        yield 200
        win.show_page("wallpaper")
        ok = yield from wait_for(
            lambda: all(wp._thumbs.get(p) for p in [video, *images]) and wp.preview.picture.get_visible(), 20000
        )
        check("previews are made for the video and the pictures", ok, f"{ {os.path.basename(k): bool(v) for k, v in wp._thumbs.items()} }")
        check("title shows the file name", wp.name.get_text() == "aurora-loop.mp4", wp.name.get_text())
        check("subtitle says it is looping", wp._subtitle.get_text().startswith("Looping"), wp._subtitle.get_text())
        check("recent row lists 4 files", len(wp._recent) == 4)
        check("login autostart starts out Off", wp.login_chip.get_text() == "Off", wp.login_chip.get_text())
        yield 400
        shot(win, "13-wallpaper")
        adj = wp.scroll.get_vadjustment()
        adj.set_value(adj.get_upper())
        yield 500
        shot(win, "13b-wallpaper-bottom")
        adj.set_value(0)
        yield 300

        picture = images[0]
        wp._recent[picture].emit("clicked")
        yield 200
        check("applying shows the busy state", wp._busy and wp.preview.spin.get_visible())
        ok = yield from wait_for(lambda: not wp._busy, 8000)
        check("picture is applied", ok and config.load()["wallpaper"]["path"] == picture)
        running = wallpaper.running()
        check("swaybg runs on both monitors", sorted(r.output for r in running if r.prog == "swaybg") == ["DP-1", "DP-2"], str([(r.prog, r.output) for r in running]))
        check("the old video wallpaper was retired", not any(r.prog == "mpvpaper" for r in running))
        check("pause/hw-decoding are disabled for a picture", not wp.pause_sw.get_sensitive() and not wp.hwdec_sw.get_sensitive())
        check("most recent goes to the front of the list", config.load()["wallpaper"]["recent"][0] == picture)
        yield 600
        shot(win, "14-wallpaper-picture")

        wp.fit._buttons["fit"].set_active(True)
        ok = yield from wait_for(lambda: config.load()["wallpaper"]["fit"] == "fit" and not wp._busy, 8000)
        check("changing Scaling re-applies and saves", ok)
        modes = []
        for r in wallpaper.running():
            try:
                cmd = Path(f"/proc/{r.pid}/cmdline").read_bytes().split(b"\0")
                modes.append(cmd[cmd.index(b"-m") + 1].decode())
            except (OSError, ValueError, IndexError):
                pass
        check("swaybg got '-m fit'", modes and set(modes) == {"fit"}, str(modes))

        wp._toggle()
        ok = yield from wait_for(lambda: not wallpaper.running(), 5000)
        check("Stop ends the wallpaper processes", ok)
        yield 600
        check("button turns into Play", wp.toggle_btn.get_sensitive() and not wp._running)
        wp._toggle()
        ok = yield from wait_for(lambda: wallpaper.running() and not wp._busy, 8000)
        check("Play starts it again", ok)

        wp._recent[video].emit("clicked")
        ok = yield from wait_for(lambda: not wp._busy and config.load()["wallpaper"]["path"] == video, 10000)
        check("switching back to the video works", ok)
        vids = [r for r in wallpaper.running() if r.prog == "mpvpaper"]
        check("mpvpaper runs on both monitors", sorted(r.output for r in vids) == ["DP-1", "DP-2"])
        ok = yield from wait_for(lambda: wallpaper.watcher_pid() is not None, 5000)
        check("the fullscreen watcher is started for a video", ok)
        wp.pause_sw.set_active(False)
        ok = yield from wait_for(lambda: wallpaper.watcher_pid() is None, 5000)
        check("turning off 'pause in fullscreen' stops the watcher", ok)
        check("…and is saved", config.load()["wallpaper"]["pause_fullscreen"] is False)
        wp.pause_sw.set_active(True)
        ok = yield from wait_for(lambda: wallpaper.watcher_pid() is not None, 5000)
        check("turning it back on restarts the watcher", ok)

        wp.hwdec_sw.set_active(False)
        ok = yield from wait_for(lambda: not wp._busy and config.load()["wallpaper"]["hwdec"] is False, 8000)
        check("hardware decoding off re-applies and saves", ok)
        opts = []
        for r in wallpaper.running():
            if r.prog == "mpvpaper":
                cmd = Path(f"/proc/{r.pid}/cmdline").read_bytes().split(b"\0")
                opts.append(cmd[cmd.index(b"-o") + 1].decode())
        check("mpvpaper options lost hwdec", opts and all("hwdec" not in o and "loop" in o for o in opts), str(opts))

        before = (env["hypr"] / "autostart.lua").read_text()
        wp.login_btn.emit("clicked")
        ok = yield from wait_for(lambda: wp._login.get("autostart") is True, 8000)
        check("'Set up' wires autostart into the Hyprland config", ok)
        after = (env["hypr"] / "autostart.lua").read_text()
        check("autostart.lua changed and has the restore call", after != before and "--restore-wallpaper" in after)
        check("login chip says On", wp.login_chip.get_text() == "On" and not wp.login_btn.get_visible())
        yield 500
        shot(win, "15-wallpaper-login-on")

        wp.apply_path(env["home"].as_posix() + "/Pictures/notes.txt")
        yield 300
        check("an unsupported file is refused", not wp._busy and config.load()["wallpaper"]["path"] == video)
        shot(win, "16-wallpaper-refused")

        print("\nAbout", flush=True)
        win.show_page("about")
        # the page was opened earlier, so wait for the *new* answer: the rules exist only after "Set up"
        ok = yield from wait_for(lambda: about.rules_chip.get_text() == "Installed", 5000)
        check("window rules show as installed after setup", ok, about.rules_chip.get_text())
        check("About reads the Hyprland version", about.version_val.get_text() == "v0.55.0", about.version_val.get_text())
        check("hyprliquid is detected", about.glass_chip.get_text() == "Loaded", about.glass_chip.get_text())
        check("autostart shows as On", about.login_chip.get_text() == "On", about.login_chip.get_text())
        check("all required tools are found", all(c.get_text() == "Found" for k, c in about.tool_chips.items() if k not in ()), str({k: c.get_text() for k, c in about.tool_chips.items()}))
        yield 400
        shot(win, "17-about")

        print("\nAppearance / Input / Shortcuts", flush=True)
        app_pg, inp, sc = (win.pages[k] for k in ("appearance", "input", "shortcuts"))
        win.show_page("appearance")
        ok = yield from wait_for(lambda: app_pg.values.get("general:gaps_in") == 5)
        check("Appearance shows the value Hyprland reports", ok, str(app_pg.values.get("general:gaps_in")))
        check("blur switch follows Hyprland", app_pg.controls["decoration:blur:enabled"].get_active())
        check("no hook warning when the rules file is current", not app_pg.hook_note.get_text(), app_pg.hook_note.get_text())
        app_pg.controls["general:gaps_in"].set_value(9)
        app_pg.controls["decoration:blur:enabled"].set_active(False)
        ov = env["hypr"] / "glass_overrides.lua"
        ok = yield from wait_for(lambda: ov.exists() and "gaps_in = 9" in ov.read_text() and "enabled = false" in ov.read_text(), 4000)
        check("changes are written to glass_overrides.lua", ok, ov.read_text() if ov.exists() else "no file")
        ok = yield from wait_for(lambda: state()["hypr"]["reloads"] >= 1, 3000)
        check("Hyprland is reloaded after a change", ok)
        check("value label follows the slider", app_pg.value_labels["general:gaps_in"].get_text() == "9")
        check("hand-written look.lua is untouched", not (env["hypr"] / "look.lua").exists() or "glass" not in (env["hypr"] / "look.lua").read_text())
        yield 300
        shot(win, "18-appearance")
        app_pg.reset()
        ok = yield from wait_for(lambda: ov.exists() and "gaps_in" not in ov.read_text(), 4000)
        check("Reset clears the overrides", ok)
        yield 600

        win.show_page("input")
        ok = yield from wait_for(lambda: inp.values.get("input:repeat_rate") == 40)
        check("Input shows the key repeat rate", ok, str(inp.values.get("input:repeat_rate")))
        inp.controls["input:follow_mouse"]._buttons["2"].set_active(True)
        ok = yield from wait_for(lambda: ov.exists() and "follow_mouse = 2" in ov.read_text(), 4000)
        check("segmented choice is written", ok)
        yield 300
        shot(win, "19-input")
        inp.reset()
        yield 800

        win.show_page("shortcuts")
        ok = yield from wait_for(lambda: len(sc.rows) == 2)
        check("Shortcuts lists the bindings", ok, str(len(sc.rows)))
        sc.search.set_text("screenshot")
        yield 300
        visible = [r for r in sc.rows if r.get_mapped() and sc._filter(r)]
        check("search filters the list", len(visible) == 1 and "Shift" in visible[0].haystack.title(), str(len(visible)))
        sc.search.set_text("")
        yield 300
        shot(win, "20-shortcuts")

        print("\nWindow", flush=True)
        win.show_page("wifi")
        yield 300
        win.show_page("sound")
        check("show_page switches the visible page", win.stack.get_visible_child_name() == "sound")
        check("sidebar selection follows", win.nav.get_selected_row().key == "sound")
        check("only the visible page polls", snd.poller.running and not wifi.poller.running and not bt.poller.running)

        # every icon that ended up on screen must exist in the bundled set
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        missing = sorted(n for n in seen_icons if not theme.has_icon(n))
        check("every icon that was shown exists", not missing, str(missing))
        print(f"\n  icons used: {len(seen_icons)}", flush=True)

        wallpaper.stop_all()
        old.terminate()
        win.get_application().quit()

    # ------------------------------------------------------------------------------- run it
    class Harness(appmod.GlassApp):
        def do_activate(self):
            win = appmod.GlassWindow(self, None)
            win.set_default_size(*size)
            win.present()
            gen = script(win)

            def tick():
                try:
                    delay = next(gen)
                except StopIteration:
                    return GLib.SOURCE_REMOVE
                except Exception:
                    traceback.print_exc()
                    failures.append("exception in the script")
                    wallpaper.stop_all()
                    self.quit()
                    return GLib.SOURCE_REMOVE
                GLib.timeout_add(delay, tick)
                return GLib.SOURCE_REMOVE

            GLib.timeout_add(600, tick)

    GLib.set_prgname(APP_ID)
    GLib.set_application_name(APP_NAME)
    app = Harness(None)
    app.run([sys.argv[0]])
    wallpaper.stop_all()
    shutil.rmtree(work, ignore_errors=True)
    print(f"\n{checks} checks, {len(failures)} failed", flush=True)
    for f in failures:
        print("  FAILED:", f)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
