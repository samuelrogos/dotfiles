"""Wi-Fi through NetworkManager's `nmcli`.

All parsing uses nmcli's terse mode (-t), where ':' and '\\' inside values are
backslash-escaped.  The parsers are pure functions so they can be unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Optional

from . import proc

WIFI_TYPES = {"wifi", "802-11-wireless"}  # newer / older nmcli spelling


def split_terse(line: str) -> list[str]:
    """Split one terse nmcli line on unescaped ':' and unescape the fields."""
    fields: list[str] = []
    cur: list[str] = []
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            cur.append(line[i + 1])
            i += 2
            continue
        if ch == ":":
            fields.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    fields.append("".join(cur))
    return fields


@dataclass
class AccessPoint:
    ssid: str
    signal: int = 0
    security: str = ""
    in_use: bool = False

    @property
    def secured(self) -> bool:
        return self.security.strip() not in ("", "--")

    @property
    def enterprise(self) -> bool:
        return "802.1X" in self.security

    @property
    def icon(self) -> str:
        if self.signal >= 67:
            return "wifi-high"
        if self.signal >= 45:
            return "wifi-medium"
        if self.signal >= 25:
            return "wifi-low"
        return "wifi-none"


@dataclass
class Device:
    name: str
    type: str
    state: str
    connection: str = ""


@dataclass
class NetState:
    ok: bool = False
    error: str = ""
    device: str = ""
    device_state: str = ""
    radio: bool = False
    aps: list[AccessPoint] = field(default_factory=list)
    saved: set[str] = field(default_factory=set)

    @property
    def active(self) -> Optional[AccessPoint]:
        for ap in self.aps:
            if ap.in_use:
                return ap
        return None


def parse_wifi_list(text: str) -> list[AccessPoint]:
    """`nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list`."""
    best: dict[str, AccessPoint] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = split_terse(line)
        if len(parts) < 4:
            continue
        in_use = parts[0].strip() == "*"
        ssid = parts[1]
        if not ssid:
            continue  # hidden network
        try:
            signal = int(parts[2])
        except ValueError:
            signal = 0
        security = parts[3].strip()
        cur = best.get(ssid)
        if cur is None:
            best[ssid] = AccessPoint(ssid, signal, security, in_use)
        else:
            # Several access points share one SSID: keep the strongest signal.
            if signal > cur.signal:
                cur.signal = signal
                cur.security = security
            cur.in_use = cur.in_use or in_use
    return list(best.values())


def parse_devices(text: str) -> list[Device]:
    """`nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device status`."""
    out: list[Device] = []
    for line in text.splitlines():
        parts = split_terse(line)
        if len(parts) >= 3 and parts[0]:
            out.append(Device(parts[0], parts[1], parts[2], parts[3] if len(parts) > 3 else ""))
    return out


def parse_saved(text: str) -> set[str]:
    """Names of saved Wi-Fi profiles from `nmcli -t -f NAME,TYPE connection show`."""
    names: set[str] = set()
    for line in text.splitlines():
        parts = split_terse(line)
        if len(parts) >= 2 and parts[1] in WIFI_TYPES:
            names.add(parts[0])
    return names


def friendly_error(text: str, saved: Optional[bool] = None) -> str:
    """Turn nmcli's error text into something a person can act on. `saved` says whether the
    network already had a saved profile (None: don't know)."""
    low = text.lower()
    if "secrets were required" in low or "no secrets" in low or "802.1x supplicant" in low:
        if saved is True:
            return "The saved password didn't work. Forget this network and join it again."
        if saved is False:
            return "Wrong password."
        return "Wrong password. If this network is saved, forget it and try again."
    if "no network with ssid" in low:
        return "Network not found. It may be out of range."
    if "timeout" in low or "timed out" in low:
        return "Timed out while connecting."
    if "no suitable device" in low or "no wi-fi device" in low:
        return "No Wi-Fi adapter is available."
    first = text.strip().splitlines()[0] if text.strip() else "Something went wrong."
    return first.removeprefix("Error: ").strip()


def fetch_state(rescan_first: bool = False) -> NetState:
    st = NetState()
    res = proc.run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"], timeout=8)
    if res.rc == 127:
        st.error = "nmcli was not found. Install networkmanager."
        return st
    if not res.ok:
        st.error = friendly_error(res.text) or "NetworkManager is not running."
        return st
    wifi = next((d for d in parse_devices(res.out) if d.type in WIFI_TYPES), None)
    if wifi is None:
        st.error = "No Wi-Fi adapter found."
        return st
    st.ok = True
    st.device = wifi.name
    st.device_state = wifi.state

    radio = proc.run(["nmcli", "radio", "wifi"], timeout=5)
    st.radio = radio.ok and radio.out.strip() == "enabled"
    if not st.radio:
        return st

    if rescan_first:
        rescan()
    lst = proc.run(
        ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no"],
        timeout=10,
    )
    if lst.ok:
        st.aps = parse_wifi_list(lst.out)
    saved = proc.run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"], timeout=8)
    if saved.ok:
        st.saved = parse_saved(saved.out)
    return st


def set_radio(on: bool) -> proc.Result:
    return proc.run(["nmcli", "radio", "wifi", "on" if on else "off"], timeout=8)


def rescan() -> proc.Result:
    # Fails harmlessly when a scan just ran ("Scanning not allowed immediately...").
    return proc.run(["nmcli", "device", "wifi", "rescan"], timeout=8)


def connect(ssid: str, password: Optional[str] = None, saved: Iterable[str] = ()) -> proc.Result:
    """Join a network. Uses the saved profile when there is one."""
    saved = set(saved)
    if password is None and ssid in saved:
        res = proc.run(["nmcli", "-w", "30", "connection", "up", "id", ssid], timeout=45)
    else:
        argv = ["nmcli", "-w", "30", "device", "wifi", "connect", ssid]
        if password:
            argv += ["password", password]
        res = proc.run(argv, timeout=45)
    if not res.ok and ssid not in saved:
        # NetworkManager keeps the half-made profile (with the bad password) around.
        proc.run(["nmcli", "connection", "delete", "id", ssid], timeout=10)
    return res


def disconnect(device: str) -> proc.Result:
    return proc.run(["nmcli", "device", "disconnect", device], timeout=15)


def forget(name: str) -> proc.Result:
    return proc.run(["nmcli", "connection", "delete", "id", name], timeout=10)
