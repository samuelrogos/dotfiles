"""Audio through `pactl` (PulseAudio protocol, served by pipewire-pulse)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional

from . import proc

PA_VOLUME_NORM = 65536  # 100%


@dataclass
class AudioDevice:
    kind: str                 # "sink" | "source"
    name: str
    description: str
    volume: Optional[int]     # percent, None when the device has no volume control
    mute: bool = False
    default: bool = False
    icon: str = "speaker-high"


@dataclass
class AudioState:
    ok: bool = False
    error: str = ""
    sinks: list[AudioDevice] = field(default_factory=list)
    sources: list[AudioDevice] = field(default_factory=list)


def volume_percent(volume: Any) -> Optional[int]:
    """Average channel volume of a pactl JSON `volume` object, in percent."""
    if not isinstance(volume, dict):
        return None
    values = [c["value"] for c in volume.values() if isinstance(c, dict) and isinstance(c.get("value"), (int, float))]
    if not values:
        return None
    return round(sum(values) / len(values) / PA_VOLUME_NORM * 100)


def guess_icon(kind: str, name: str, description: str, props: dict, active_port: str) -> str:
    if kind == "source":
        return "microphone"
    blob = " ".join(
        str(x) for x in (name, description, props.get("device.form_factor", ""), props.get("device.icon_name", ""), active_port or "")
    ).lower()
    if "easyeffects" in blob or "easy effects" in blob:
        return "sliders-horizontal"
    if "headset" in blob:
        return "headset"
    if "headphone" in blob or "bluez" in blob or "earbud" in blob:
        return "headphones"
    if "hdmi" in blob or "displayport" in blob or "display" in blob:
        return "monitor"
    return "speaker-high"


def _is_monitor_source(item: dict) -> bool:
    name = str(item.get("name", ""))
    props = item.get("properties") or {}
    if name.endswith(".monitor") or props.get("device.class") == "monitor":
        return True
    monitor_of = item.get("monitor_of_sink")
    return monitor_of not in (None, "", "n/a", 4294967295)


def parse_devices(text: str, kind: str, default_name: str) -> list[AudioDevice]:
    """`pactl --format=json list sinks|sources` -> devices."""
    try:
        data = json.loads(text)
    except ValueError:
        return []
    out: list[AudioDevice] = []
    if not isinstance(data, list):
        return out
    for item in data:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        if kind == "source" and _is_monitor_source(item):
            continue
        props = item.get("properties") if isinstance(item.get("properties"), dict) else {}
        name = str(item["name"])
        desc = str(item.get("description") or props.get("device.description") or name)
        out.append(
            AudioDevice(
                kind=kind,
                name=name,
                description=desc,
                volume=volume_percent(item.get("volume")),
                mute=bool(item.get("mute")),
                default=(name == default_name),
                icon=guess_icon(kind, name, desc, props, str(item.get("active_port") or "")),
            )
        )
    return out


def fetch_state() -> AudioState:
    st = AudioState()
    sinks = proc.run(["pactl", "--format=json", "list", "sinks"], timeout=8)
    if sinks.rc == 127:
        st.error = "pactl was not found. Install libpulse and pipewire-pulse."
        return st
    if not sinks.ok:
        st.error = "Can't reach the audio server. Is pipewire-pulse running?"
        return st
    sources = proc.run(["pactl", "--format=json", "list", "sources"], timeout=8)
    default_sink = proc.run(["pactl", "get-default-sink"], timeout=5).out.strip()
    default_source = proc.run(["pactl", "get-default-source"], timeout=5).out.strip()
    st.ok = True
    st.sinks = parse_devices(sinks.out, "sink", default_sink)
    if sources.ok:
        st.sources = parse_devices(sources.out, "source", default_source)
    return st


def set_default(kind: str, name: str) -> proc.Result:
    return proc.run(["pactl", f"set-default-{kind}", name], timeout=5)


def set_volume(kind: str, name: str, percent: int) -> proc.Result:
    percent = max(0, min(100, int(percent)))
    return proc.run(["pactl", f"set-{kind}-volume", name, f"{percent}%"], timeout=5)


def set_mute(kind: str, name: str, mute: Optional[bool] = None) -> proc.Result:
    value = "toggle" if mute is None else ("1" if mute else "0")
    return proc.run(["pactl", f"set-{kind}-mute", name, value], timeout=5)
