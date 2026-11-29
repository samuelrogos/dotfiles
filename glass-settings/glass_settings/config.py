"""User configuration (~/.config/glass-settings/config.json)."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "wallpaper": {
        "path": "",
        "fit": "fill",              # fill | fit | stretch
        "pause_fullscreen": True,   # videos only
        "hwdec": True,              # videos only
        "recent": [],
    },
    "last_monitors": [],
    "hypr": {},                     # overrides written to glass_overrides.lua (see overrides.py)
    "animations": {},               # overrides written to glass_animations.lua (see animations.py)
    "waybar": {},                   # look overrides written to ~/.config/waybar/glass-waybar.css (see waybar.py)
}

MAX_RECENT = 8


def _merge(base: dict, extra: dict) -> dict:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value
    return base


def load() -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    try:
        with open(paths.config_file(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            _merge(cfg, data)
    except (OSError, ValueError):
        pass  # missing or corrupt -> defaults
    wp = cfg["wallpaper"]
    if wp.get("fit") not in ("fill", "fit", "stretch"):
        wp["fit"] = "fill"
    if not isinstance(wp.get("recent"), list):
        wp["recent"] = []
    return cfg


def save(cfg: dict) -> None:
    """Atomic write so a crash never leaves a half-written file."""
    target = paths.config_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".config-", suffix=".json", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def push_recent(cfg: dict, path: str) -> None:
    recent = [p for p in cfg["wallpaper"].get("recent", []) if p != path]
    recent.insert(0, path)
    cfg["wallpaper"]["recent"] = recent[:MAX_RECENT]
