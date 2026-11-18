#!/usr/bin/env python3
"""Stand-ins for nmcli, bluetoothctl, pactl, hyprctl and rfkill, for UI tests and screenshots.

One script that behaves as whichever name it is called by (the harness symlinks it as `nmcli`,
`bluetoothctl`, ...). State lives in the JSON file $FAKE_STATE, so a change made by one call is
seen by the next one, like with the real daemons. Output formats follow the real tools
(`nmcli -t`, `bluetoothctl`, `pactl --format=json`, `hyprctl -j`).

Knobs (environment):
  FAKE_STATE   path of the JSON state file (created with defaults when missing)
  FAKE_DELAY   seconds that connect / pair take (default 0.6)
  FAKE_SCAN    seconds that a Bluetooth scan takes (default 1.5)
  FAKE_MODE    comma list: nm-off (NetworkManager not running), bt-noadapter, no-audio, no-hypr
"""

from __future__ import annotations

import copy
import json
import os
import sys
import time

NAME = os.path.basename(sys.argv[0])
ARGS = sys.argv[1:]
STATE_FILE = os.environ.get("FAKE_STATE", "/tmp/glass-fake-state.json")
DELAY = float(os.environ.get("FAKE_DELAY", "0.6"))
SCAN = float(os.environ.get("FAKE_SCAN", "1.5"))
MODES = {m for m in os.environ.get("FAKE_MODE", "").split(",") if m}

CTRL = "AA:BB:CC:00:11:22"


def pa_volume(percent: int) -> dict:
    value = round(percent / 100 * 65536)
    return {ch: {"value": value, "value_percent": f"{percent}%", "db": "0.00 dB"} for ch in ("front-left", "front-right")}


def default_state() -> dict:
    return {
        "wifi": {
            "radio": True,
            "device": "wlan0",
            "connected": "Home-5G",
            "aps": [
                {"ssid": "Home-5G", "signal": 88, "security": "WPA2"},
                {"ssid": "Neighbours", "signal": 61, "security": "WPA2 WPA3"},
                {"ssid": "Lab: 5GHz", "signal": 52, "security": "WPA2"},
                {"ssid": "Library WiFi", "signal": 47, "security": "WPA2"},
                {"ssid": "CoffeeShop Guest", "signal": 38, "security": ""},
                {"ssid": "Office-Corp", "signal": 33, "security": "WPA2 802.1X"},
                {"ssid": "FarAway", "signal": 14, "security": "WPA2"},
            ],
            "saved": ["Home-5G", "Neighbours"],
            "secrets": {"Library WiFi": "open sesame", "Home-5G": "x", "Neighbours": "y", "Lab: 5GHz": "z", "FarAway": "w"},
        },
        "bt": {
            "powered": True,
            "alias": "archbox",
            "discovered": False,
            "devices": [
                {"mac": "AA:BB:CC:DD:EE:01", "name": "WH-1000XM5", "icon": "audio-headset", "paired": True, "connected": True, "battery": 80},
                {"mac": "AA:BB:CC:DD:EE:02", "name": "MX Master 3S", "icon": "input-mouse", "paired": True, "connected": False},
                {"mac": "AA:BB:CC:DD:EE:03", "name": "Keychron K2", "icon": "input-keyboard", "paired": False},
                {"mac": "AA:BB:CC:DD:EE:04", "name": "JBL Flip 6", "icon": "audio-card", "paired": False},
                {"mac": "AA:BB:CC:DD:EE:05", "name": "Pixel 9 Pro", "icon": "phone", "paired": False},
                {"mac": "4C:1A:2B:3C:4D:5E", "name": "4C-1A-2B-3C-4D-5E", "icon": "", "paired": False},
            ],
            "needs_pin": ["AA:BB:CC:DD:EE:05"],
        },
        "audio": {
            "default_sink": "alsa_output.pci-0000_0c_00.4.analog-stereo",
            "default_source": "alsa_input.usb-Blue_Yeti.analog-stereo",
            "sinks": [
                {"name": "alsa_output.pci-0000_0c_00.4.analog-stereo", "description": "Starship/Matisse HD Audio Controller Analog Stereo",
                 "volume": 62, "mute": False, "props": {"device.form_factor": "internal"}},
                {"name": "alsa_output.pci-0000_0a_00.1.hdmi-stereo", "description": "GA102 High Definition Audio Controller Digital Stereo (HDMI)",
                 "volume": 100, "mute": False, "props": {}},
                {"name": "bluez_output.AA_BB_CC_DD_EE_01.1", "description": "WH-1000XM5",
                 "volume": 45, "mute": False, "props": {"device.form_factor": "headphone"}},
                {"name": "easyeffects_sink", "description": "Easy Effects Sink", "volume": 100, "mute": False, "props": {}},
            ],
            "sources": [
                {"name": "alsa_input.usb-Blue_Yeti.analog-stereo", "description": "Yeti Stereo Microphone", "volume": 70, "mute": False, "props": {}},
                {"name": "alsa_input.pci-0000_0c_00.4.analog-stereo", "description": "Starship/Matisse HD Audio Controller Line In",
                 "volume": 40, "mute": True, "props": {}},
                {"name": "alsa_output.pci-0000_0c_00.4.analog-stereo.monitor", "description": "Monitor of Starship/Matisse",
                 "volume": 100, "mute": False, "props": {}, "monitor": True},
            ],
        },
        "hypr": {
            "version": "v0.55.0",
            "plugins": ["hyprliquid"],
            "monitors": [
                {"name": "DP-1", "width": 2560, "height": 1440, "activeWorkspace": {"id": 1}, "focused": True},
                {"name": "DP-2", "width": 1920, "height": 1080, "activeWorkspace": {"id": 2}, "focused": False},
            ],
            "clients": [],
            "options": {"general:gaps_in": 5, "decoration:blur:enabled": 1, "decoration:active_opacity": 1.0,
                        "input:follow_mouse": 1, "input:repeat_rate": 40},
            "binds": [
                {"modmask": 64, "key": "T", "dispatcher": "exec", "arg": "kitty", "description": ""},
                {"modmask": 65, "key": "S", "dispatcher": "exec", "arg": "grim - | wl-copy", "description": "screenshot"},
            ],
            "reloads": 0,
        },
    }


_LOADED: dict = {}   # what this process read at the start, to tell which sections it changed


def _write(st: dict) -> None:
    tmp = f"{STATE_FILE}.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, STATE_FILE)


def load() -> dict:
    global _LOADED
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = default_state()
        _write(st)
    _LOADED = copy.deepcopy(st)
    return st


def save(st: dict) -> None:
    """Write back only the sections (wifi, bluetooth, audio, hypr) this process changed.

    A slow command, such as a Bluetooth scan that sleeps for a second and a half, would otherwise
    save its stale copy of the whole file at the end and undo what other commands did meanwhile.
    """
    try:
        with open(STATE_FILE, encoding="utf-8") as fh:
            current = json.load(fh)
    except (OSError, ValueError):
        current = {}
    for key, value in st.items():
        if key not in _LOADED or value != _LOADED[key]:
            current[key] = value
    _write(current)


def out(text: str = "") -> None:
    sys.stdout.write(text + ("\n" if text and not text.endswith("\n") else ""))


def err(text: str) -> None:
    sys.stderr.write(text + "\n")


# ------------------------------------------------------------------------------------------ nmcli
def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(":", "\\:")


def nmcli(argv: list[str], st: dict) -> int:
    if "nm-off" in MODES:
        err("Error: NetworkManager is not running.")
        return 8
    w = st["wifi"]
    args = list(argv)
    while args and args[0].startswith("-"):   # global options come first: -t, -f FIELDS, -w SECONDS
        args = args[2:] if args[0] in ("-f", "-w", "--fields", "--wait") else args[1:]
    cmd = " ".join(args[:2])

    if cmd == "device status":
        wl_state = "unavailable" if not w["radio"] else ("connected" if w["connected"] else "disconnected")
        out(f"{w['device']}:wifi:{wl_state}:{esc(w['connected'] or '') if w['radio'] else ''}")
        out("eth0:ethernet:unavailable:")
        out("lo:loopback:connected (externally):lo")
        return 0
    if cmd == "radio wifi":
        if len(args) > 2:
            w["radio"] = args[2] == "on"
            if not w["radio"]:
                w["connected"] = None
            elif not w["connected"] and w["saved"]:
                w["connected"] = w["saved"][0]
            save(st)
            return 0
        out("enabled" if w["radio"] else "disabled")
        return 0
    if cmd == "device wifi":
        sub = args[2] if len(args) > 2 else ""
        if sub == "list":
            for ap in w["aps"]:
                mark = "*" if ap["ssid"] == w["connected"] else " "
                out(f"{mark}:{esc(ap['ssid'])}:{ap['signal']}:{esc(ap['security'])}")
            return 0
        if sub == "rescan":
            return 0
        if sub == "connect":
            time.sleep(DELAY)
            ssid = args[3]
            ap = next((a for a in w["aps"] if a["ssid"] == ssid), None)
            if ap is None:
                err(f"Error: No network with SSID '{ssid}' found.")
                return 10
            password = args[5] if len(args) > 5 and args[4] == "password" else None
            if ap["security"]:
                need = w["secrets"].get(ssid)
                if not password or (need is not None and password != need):
                    err("Error: Connection activation failed: (7) Secrets were required, but not provided.")
                    return 4
            if ssid not in w["saved"]:
                w["saved"].append(ssid)
                w["secrets"][ssid] = password or ""
            w["connected"] = ssid
            save(st)
            out(f"Device '{w['device']}' successfully activated with 'fake-uuid'.")
            return 0
    if cmd == "connection show":
        for name in w["saved"]:
            out(f"{esc(name)}:802-11-wireless")
        out("Wired connection 1:802-3-ethernet")
        return 0
    if cmd == "connection up":
        time.sleep(DELAY)
        name = args[3]
        if name not in w["saved"]:
            err(f"Error: unknown connection '{name}'.")
            return 10
        w["connected"] = name
        save(st)
        return 0
    if cmd == "connection delete":
        name = args[3]
        if name in w["saved"]:
            w["saved"].remove(name)
            if w["connected"] == name:
                w["connected"] = None
            save(st)
            return 0
        err(f"Error: unknown connection '{name}'.")
        return 10
    if cmd == "device disconnect":
        w["connected"] = None
        save(st)
        return 0
    err(f"fake nmcli: unhandled: {' '.join(argv)}")
    return 2


# ---------------------------------------------------------------------------------- bluetoothctl
def bt_device(d: dict) -> dict:
    return {"paired": False, "connected": False, **d}


def bluetoothctl(argv: list[str], st: dict) -> int:
    b = st["bt"]
    args = list(argv)
    timeout = None
    while args and args[0].startswith("--"):
        opt = args.pop(0)
        value = args.pop(0) if args else ""
        if opt == "--timeout":
            timeout = float(value)
    if not args:
        return 0
    cmd, rest = args[0], args[1:]
    devs = [bt_device(d) for d in b["devices"]]

    def find(mac: str):
        return next((d for d in b["devices"] if d["mac"].upper() == mac.upper()), None)

    def visible(d: dict) -> bool:
        return d.get("paired") or b["discovered"]

    if "bt-noadapter" in MODES and cmd == "show":
        err("No default controller available")
        return 1
    if cmd == "show":
        out(f"Controller {CTRL} (public)")
        for line in (f"Name: {b['alias']}", f"Alias: {b['alias']}", "Class: 0x007c0104", f"Powered: {'yes' if b['powered'] else 'no'}",
                     "Discoverable: no", "Pairable: yes", f"Discovering: {'yes' if b.get('scanning') else 'no'}",
                     "Roles: central", "Roles: peripheral"):
            out("\t" + line)
        return 0
    if cmd == "power":
        want = rest[0] == "on"
        b["powered"] = want
        save(st)
        out(f"Changing power {'on' if want else 'off'} succeeded")
        return 0
    if not b["powered"] and cmd in ("devices", "info", "scan", "pair", "connect"):
        err("Failed to set discovery: org.bluez.Error.NotReady" if cmd == "scan" else "Device not available")
        return 1
    if cmd == "devices":
        flt = rest[0] if rest else ""
        for d in devs:
            if not visible(d):
                continue
            if flt == "Paired" and not d["paired"]:
                continue
            if flt == "Connected" and not d["connected"]:
                continue
            out(f"Device {d['mac']} {d['name']}")
        return 0
    if cmd == "info":
        d = find(rest[0])
        if d is None:
            err(f"Device {rest[0]} not available")
            return 1
        out(f"Device {d['mac']} (public)")
        for line in (f"Name: {d['name']}", f"Alias: {d['name']}", f"Icon: {d.get('icon', '')}", f"Paired: {'yes' if d.get('paired') else 'no'}",
                     f"Trusted: {'yes' if d.get('trusted', d.get('paired')) else 'no'}", f"Connected: {'yes' if d.get('connected') else 'no'}"):
            out("\t" + line)
        if d.get("battery") is not None:
            out(f"\tBattery Percentage: 0x{d['battery']:02x} ({d['battery']})")
        return 0
    if cmd == "scan":
        out("Discovery started")
        time.sleep(min(timeout or SCAN, SCAN))
        b["discovered"] = True
        save(st)
        return 0
    if cmd == "pair":
        time.sleep(DELAY)
        d = find(rest[0])
        if d is None:
            err(f"Device {rest[0]} not available")
            return 1
        if d["mac"] in b.get("needs_pin", []):
            out(f"Attempting to pair with {d['mac']}")
            err("Failed to pair: org.bluez.Error.AuthenticationFailed")
            return 1
        d["paired"] = True
        save(st)
        out(f"Attempting to pair with {d['mac']}")
        out(f"[CHG] Device {d['mac']} Paired: yes")
        out("Pairing successful")
        return 0
    if cmd == "trust":
        d = find(rest[0])
        if d:
            d["trusted"] = True
            save(st)
        out(f"Changing {rest[0]} trust succeeded")
        return 0
    if cmd == "connect":
        time.sleep(DELAY)
        d = find(rest[0])
        if d is None or not d.get("paired"):
            err("Failed to connect: org.bluez.Error.Failed")
            return 1
        d["connected"] = True
        save(st)
        out(f"Attempting to connect to {d['mac']}")
        out("Connection successful")
        return 0
    if cmd == "disconnect":
        d = find(rest[0])
        if d:
            d["connected"] = False
            save(st)
        out(f"Attempting to disconnect from {rest[0]}")
        out("Successful disconnected")
        return 0
    if cmd == "remove":
        d = find(rest[0])
        if d is None:
            err(f"Device {rest[0]} not available")
            return 1
        d["paired"] = False
        d["connected"] = False
        d.pop("trusted", None)
        save(st)
        out("Device has been removed")
        return 0
    err(f"fake bluetoothctl: unhandled: {' '.join(argv)}")
    return 2


# ------------------------------------------------------------------------------------------ pactl
def pa_item(d: dict, kind: str) -> dict:
    item = {
        "index": 1,
        "name": d["name"],
        "description": d["description"],
        "mute": d["mute"],
        "volume": pa_volume(d["volume"]),
        "active_port": "analog-output" if kind == "sink" else "analog-input",
        "properties": {"device.description": d["description"], **d.get("props", {})},
    }
    if d.get("monitor"):
        item["monitor_of_sink"] = 0
        item["properties"]["device.class"] = "monitor"
    return item


def pactl(argv: list[str], st: dict) -> int:
    if "no-audio" in MODES:
        err("Connection failure: Connection refused")
        return 1
    a = st["audio"]
    args = [x for x in argv if not x.startswith("--format")]
    if args[:1] == ["list"]:
        kind = "sink" if args[1] == "sinks" else "source"
        items = a["sinks" if kind == "sink" else "sources"]
        print(json.dumps([pa_item(d, kind) for d in items]))
        return 0
    if args[:1] == ["get-default-sink"]:
        out(a["default_sink"])
        return 0
    if args[:1] == ["get-default-source"]:
        out(a["default_source"])
        return 0
    if args and args[0] in ("set-default-sink", "set-default-source"):
        a["default_sink" if args[0].endswith("sink") else "default_source"] = args[1]
        save(st)
        return 0
    if args and args[0] in ("set-sink-volume", "set-source-volume"):
        pool = a["sinks" if "sink" in args[0] else "sources"]
        for d in pool:
            if d["name"] == args[1]:
                d["volume"] = int(args[2].rstrip("%"))
        save(st)
        return 0
    if args and args[0] in ("set-sink-mute", "set-source-mute"):
        pool = a["sinks" if "sink" in args[0] else "sources"]
        for d in pool:
            if d["name"] == args[1]:
                d["mute"] = (not d["mute"]) if args[2] == "toggle" else args[2] == "1"
        save(st)
        return 0
    err(f"fake pactl: unhandled: {' '.join(argv)}")
    return 2


# ---------------------------------------------------------------------------------------- hyprctl
def hyprctl(argv: list[str], st: dict) -> int:
    if "no-hypr" in MODES:
        err("Couldn't connect to /tmp/hypr/xxx/.socket.sock. (3)")
        return 1
    h = st["hypr"]
    args = [x for x in argv if x != "-j"]
    if args[:1] == ["monitors"]:
        print(json.dumps(h["monitors"]))
        return 0
    if args[:1] == ["clients"]:
        print(json.dumps(h["clients"]))
        return 0
    if args[:1] == ["version"]:
        print(json.dumps({"branch": "main", "tag": h["version"], "commit": "0000000"}))
        return 0
    if args[:1] == ["getoption"] and len(args) > 1:
        val = h["options"].get(args[1])
        if val is None:
            err("no such option")
            return 1
        print(json.dumps({"option": args[1], "float" if isinstance(val, float) else "int": val, "set": True}))
        return 0
    if args[:1] == ["binds"]:
        print(json.dumps(h["binds"]))
        return 0
    if args[:1] == ["reload"]:
        h["reloads"] += 1
        save(st)
        out("ok")
        return 0
    if args[:2] == ["plugin", "list"]:
        if not h["plugins"]:
            out("no plugins loaded")
        for p in h["plugins"]:
            out(f"Plugin {p} by Someone:\n\tHandle: 0x1\n\tVersion: 0.1\n\tDescription: fake\n")
        return 0
    err(f"fake hyprctl: unhandled: {' '.join(argv)}")
    return 2


def main() -> int:
    st = load()
    handler = {"nmcli": nmcli, "bluetoothctl": bluetoothctl, "pactl": pactl, "hyprctl": hyprctl}.get(NAME)
    if NAME == "rfkill":
        return 0
    if handler is None:
        err(f"fakecli: don't know how to act as '{NAME}'")
        return 127
    return handler(ARGS, st)


if __name__ == "__main__":
    sys.exit(main())
