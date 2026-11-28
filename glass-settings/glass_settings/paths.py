"""Where things live. Everything honours XDG variables so tests can redirect it."""

from __future__ import annotations

import os
from pathlib import Path


def _home() -> Path:
    return Path(os.environ.get("HOME") or os.path.expanduser("~"))


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else _home() / fallback


def tilde(path: str) -> str:
    """/home/me/x -> ~/x, for showing a path to a person."""
    home = str(_home())
    if path == home or path.startswith(home + os.sep):
        return "~" + path[len(home):]
    return path


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / "glass-settings"


def cache_dir() -> Path:
    return _xdg("XDG_CACHE_HOME", ".cache") / "glass-settings"


def config_file() -> Path:
    return config_dir() / "config.json"


def hypr_dir() -> Path:
    """The directory holding hyprland.lua (override with GLASS_HYPR_DIR)."""
    override = os.environ.get("GLASS_HYPR_DIR")
    if override:
        return Path(override)
    return _xdg("XDG_CONFIG_HOME", ".config") / "hypr"


def waybar_dir() -> Path:
    """The directory holding Waybar's config.jsonc and style.css (override with GLASS_WAYBAR_DIR)."""
    override = os.environ.get("GLASS_WAYBAR_DIR")
    if override:
        return Path(override)
    return _xdg("XDG_CONFIG_HOME", ".config") / "waybar"


def runtime_dir() -> Path:
    """Per-user runtime dir for pid/lock files."""
    value = os.environ.get("XDG_RUNTIME_DIR")
    if value and os.path.isdir(value):
        return Path(value)
    fallback = Path(f"/tmp/glass-settings-{os.getuid()}")
    fallback.mkdir(mode=0o700, exist_ok=True)
    return fallback


def launcher_path(explicit: str | None = None) -> str | None:
    """Absolute path of the installed `glass-settings` launcher, if there is one."""
    import shutil

    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    override = os.environ.get("GLASS_SETTINGS_BIN")
    if override:
        return override
    found = shutil.which("glass-settings")
    if found:
        return found
    fallback = _home() / ".local" / "bin" / "glass-settings"
    return str(fallback) if fallback.exists() else None


def package_parent() -> Path:
    """Directory that contains the `glass_settings` package (for PYTHONPATH)."""
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    return Path(__file__).resolve().parent / "data"
