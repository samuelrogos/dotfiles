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
