"""Bluetooth through `bluetoothctl` (BlueZ).

Everything is a one-shot, non-interactive bluetoothctl call.  Pairing registers a
"NoInputNoOutput" agent, which makes headphones, speakers, mice and phones pair
without a PIN/passkey prompt.  Old PIN-code devices (some keyboards) can't be
paired this way and need `bluetoothctl` by hand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from . import proc

_DEVICE = re.compile(r"^Device\s+((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})\s*(.*)$")


@dataclass
class BtDevice:
    mac: str
    name: str
    paired: bool = False
    connected: bool = False
    trusted: bool = False
    icon: str = ""
    battery: Optional[int] = None

    @property
    def glyph(self) -> str:
        """Name of the bundled symbolic icon (without the gs- prefix)."""
        i = self.icon
        if "headset" in i:
            return "headset"
        if "headphone" in i or "audio" in i:
            return "headphones"
        if "mouse" in i:
            return "mouse"
        if "keyboard" in i:
            return "keyboard"
        if "phone" in i:
            return "device-mobile"
        if "gaming" in i or "joystick" in i or "gamepad" in i:
            return "game-controller"
        if "computer" in i or "laptop" in i:
            return "laptop"
        if "watch" in i:
            return "watch"
        if "print" in i:
            return "printer"
        return "bluetooth"


@dataclass
class BtState:
    ok: bool = False
    error: str = ""
    powered: bool = False
    discovering: bool = False
    name: str = ""
    paired: list[BtDevice] = field(default_factory=list)
    nearby: list[BtDevice] = field(default_factory=list)


def parse_show(text: str) -> dict[str, str]:
    """`bluetoothctl show` -> {'controller': mac, 'Powered': 'yes', ...}."""
    info: dict[str, str] = {}
    for raw in proc.strip_ansi(text).splitlines():
        if raw.startswith("Controller "):
            parts = raw.split()
            if len(parts) >= 2:
                info["controller"] = parts[1]
        elif raw[:1] in ("\t", " ") and ":" in raw:
            key, value = raw.strip().split(":", 1)
            info.setdefault(key.strip(), value.strip())  # first wins ('Roles' repeats)
    return info


def parse_devices(text: str) -> list[tuple[str, str]]:
    """`bluetoothctl devices [filter]` -> [(mac, name), ...]."""
    out: list[tuple[str, str]] = []
    for raw in proc.strip_ansi(text).splitlines():
        m = _DEVICE.match(raw.strip())
        if m:
            out.append((m.group(1).upper(), m.group(2).strip()))
    return out


def parse_info(text: str) -> dict[str, str]:
    """`bluetoothctl info MAC` -> {'Name': ..., 'Paired': 'yes', ...}."""
    info: dict[str, str] = {}
    for raw in proc.strip_ansi(text).splitlines():
        if raw[:1] in ("\t", " ") and ":" in raw:
            key, value = raw.strip().split(":", 1)
            info.setdefault(key.strip(), value.strip())
    return info


def parse_battery(info: dict[str, str]) -> Optional[int]:
    """'Battery Percentage: 0x64 (100)' -> 100."""
    raw = info.get("Battery Percentage")
    if not raw:
        return None
    m = re.search(r"\((\d+)\)", raw)
    if m:
        return int(m.group(1))
    try:
        return int(raw.split()[0], 0)
    except (ValueError, IndexError):
        return None


def _is_unnamed(mac: str, name: str) -> bool:
    """BlueZ falls back to the address (with dashes) when a device has no name."""
    return not name or name.replace("-", ":").upper() == mac.upper()


def _bctl(args: list[str], timeout: float = 10) -> proc.Result:
    return proc.run(["bluetoothctl", *args], timeout=timeout)


def fetch_state() -> BtState:
    st = BtState()
    res = _bctl(["show"], timeout=8)
    if res.rc == 127:
        st.error = "bluetoothctl was not found. Install bluez-utils."
        return st
    info = parse_show(res.out)
    if not info.get("controller"):
        st.error = "No Bluetooth adapter found."
        return st
    st.ok = True
    st.powered = info.get("Powered", "no") == "yes"
    st.discovering = info.get("Discovering", "no") == "yes"
    st.name = info.get("Alias") or info.get("Name") or ""
    if not st.powered:
        return st

    known = parse_devices(_bctl(["devices"]).out)
    paired_macs = {m for m, _ in parse_devices(_bctl(["devices", "Paired"]).out)}
    connected_macs = {m for m, _ in parse_devices(_bctl(["devices", "Connected"]).out)}

    for mac, name in known:
        if mac in paired_macs:
            dev = BtDevice(mac, name or mac, paired=True, connected=mac in connected_macs)
            details = parse_info(_bctl(["info", mac]).out)
            dev.name = details.get("Alias") or details.get("Name") or dev.name
            dev.icon = details.get("Icon", "")
            dev.trusted = details.get("Trusted") == "yes"
            dev.battery = parse_battery(details)
            st.paired.append(dev)
        elif not _is_unnamed(mac, name):
            st.nearby.append(BtDevice(mac, name))
    st.paired.sort(key=lambda d: (not d.connected, d.name.lower()))
    st.nearby.sort(key=lambda d: d.name.lower())
    return st


def _judge(res: proc.Result, ok_marker: str) -> proc.Result:
    """bluetoothctl's exit codes aren't reliable across versions; trust its text."""
    text = proc.strip_ansi(res.out + "\n" + res.err)
    if ok_marker in text:
        return proc.Result(0, res.out, res.err)
    failed = "Failed" in text or "not available" in text or res.rc not in (0,)
    return proc.Result(1 if failed else 0, res.out, res.err)


def _message(res: proc.Result) -> str:
    text = proc.strip_ansi(res.out + "\n" + res.err)
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Failed") or "Error" in line or "not available" in line:
            return line
    return res.text


def set_power(on: bool) -> proc.Result:
    res = _judge(_bctl(["power", "on" if on else "off"]), "succeeded")
    if on and not res.ok and "Blocked" in (res.out + res.err):
        proc.run(["rfkill", "unblock", "bluetooth"], timeout=5)
        res = _judge(_bctl(["power", "on"]), "succeeded")
    return res


def scan(seconds: int = 10) -> proc.Result:
    """Discover for a while. BlueZ stops discovering when this process exits."""
    return _bctl(["--timeout", str(int(seconds)), "scan", "on"], timeout=seconds + 8)


def pair(mac: str) -> proc.Result:
    """Pair, trust and connect. Returns the result of the pairing step."""
    args = ["--timeout", "40", "pair", mac]
    res = _bctl(["--agent", "NoInputNoOutput", *args], timeout=50)
    text = res.out + res.err
    if res.rc != 0 and re.search(r"unrecogni[sz]ed|invalid option|unknown option|usage", text, re.I):
        res = _bctl(args, timeout=50)  # very old bluetoothctl without --agent
    res = _judge(res, "Pairing successful")
    already = "AlreadyExists" in (res.out + res.err) or "Already Exists" in (res.out + res.err)
    if res.ok or already:
        _bctl(["trust", mac], timeout=8)
        conn = connect(mac)
        if not conn.ok:
            return conn
        return proc.Result(0, res.out, "")
    return res


def connect(mac: str) -> proc.Result:
    return _judge(_bctl(["--timeout", "20", "connect", mac], timeout=30), "Connection successful")


def disconnect(mac: str) -> proc.Result:
    return _judge(_bctl(["disconnect", mac], timeout=15), "Successful disconnected")


def forget(mac: str) -> proc.Result:
    return _judge(_bctl(["remove", mac], timeout=10), "Device has been removed")


def friendly_error(res: proc.Result) -> str:
    msg = _message(res)
    low = msg.lower()
    if "authenticationfailed" in low or "authentication failed" in low or "authenticationcanceled" in low:
        return "Pairing was rejected. This device may need a PIN, so try pairing it once in bluetoothctl."
    if "connectionattemptfailed" in low or "page timeout" in low:
        return "Couldn't reach the device. Make sure it's on and in pairing mode."
    if "inprogress" in low:
        return "Another Bluetooth operation is still running. Try again in a moment."
    if "blocked" in low:
        return "Bluetooth is blocked. Try: rfkill unblock bluetooth"
    return msg or "Something went wrong."
