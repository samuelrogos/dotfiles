"""Thin wrappers around `hyprctl -j`."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Optional

from . import proc


def hyprctl_json(*args: str) -> Optional[Any]:
    res = proc.run(["hyprctl", *args, "-j"], timeout=5)
    if not res.ok:
        return None
    try:
        return json.loads(res.out)
    except ValueError:
        return None


@dataclass
class Monitor:
    name: str
    width: int = 0
    height: int = 0
    workspace: int = 0
    focused: bool = False


def parse_monitors(data: Any) -> list[Monitor]:
    out: list[Monitor] = []
    if not isinstance(data, list):
        return out
    for m in data:
        if not isinstance(m, dict) or not m.get("name"):
            continue
        ws = m.get("activeWorkspace") or {}
        out.append(
            Monitor(
                name=str(m["name"]),
                width=int(m.get("width") or 0),
                height=int(m.get("height") or 0),
                workspace=int(ws.get("id") or 0) if isinstance(ws, dict) else 0,
                focused=bool(m.get("focused")),
            )
        )
    return out


def monitors() -> list[Monitor]:
    return parse_monitors(hyprctl_json("monitors"))


def clients() -> list[dict]:
    data = hyprctl_json("clients")
    return data if isinstance(data, list) else []


def version() -> str:
    data = hyprctl_json("version")
    if isinstance(data, dict):
        return str(data.get("tag") or data.get("version") or "")
    return ""


# --- key bindings (for the Shortcuts page) ------------------------------------------------------------------

_MODS = ((64, "Super"), (8, "Alt"), (4, "Ctrl"), (1, "Shift"))


@dataclass
class Bind:
    keys: str
    action: str
    description: str = ""


def parse_binds(data: Any) -> list[Bind]:
    out: list[Bind] = []
    if not isinstance(data, list):
        return out
    for b in data:
        if not isinstance(b, dict):
            continue
        key = str(b.get("key") or "")
        if not key and b.get("keycode"):
            key = f"code:{b['keycode']}"
        if not key:
            continue
        mask = int(b.get("modmask") or 0)
        mods = [name for bit, name in _MODS if mask & bit]
        action = " ".join(x for x in (str(b.get("dispatcher") or ""), str(b.get("arg") or "")) if x)
        out.append(Bind(" + ".join(mods + [key]), action, str(b.get("description") or "")))
    return out


def binds() -> Optional[list[Bind]]:
    data = hyprctl_json("binds")
    return None if data is None else parse_binds(data)
