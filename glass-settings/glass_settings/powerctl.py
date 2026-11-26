"""Power, lock, screen-off and sleep settings backed by hypridle.conf and scripts/lock.sh."""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import paths, proc

LOCK_TIMEOUTS: tuple[tuple[int, str], ...] = (
    (120, "2m"),
    (300, "5m"),
    (600, "10m"),
    (900, "15m"),
    (1800, "30m"),
)
SCREEN_OFF_TIMEOUTS: tuple[tuple[int, str], ...] = (
    (0, "Never"),
    (30, "30s"),
    (60, "1m"),
    (120, "2m"),
    (300, "5m"),
)
SLEEP_TIMEOUTS: tuple[tuple[int, str], ...] = (
    (900, "15m"),
    (1800, "30m"),
    (3600, "1h"),
    (7200, "2h"),
)
# Backward-compatible alias
TIMEOUTS = SLEEP_TIMEOUTS

DEFAULT_LOCK_TIMEOUT = 600
DEFAULT_SCREEN_OFF = 120
DEFAULT_SLEEP_TIMEOUT = 3600
DEFAULT_TIMEOUT = DEFAULT_SLEEP_TIMEOUT

_LISTENER_START = re.compile(r"^\s*(?:#\s*)?listener\s*\{\s*$")
_LISTENER_END = re.compile(r"^\s*(?:#\s*)?\}\s*$")
_TIMEOUT_RE = re.compile(r"^\s*(?:#\s*)?timeout\s*=\s*(\d+)\b")
_LOCK_RE = re.compile(r"^\s*(?:#\s*)?on-timeout\s*=\s*.*(?:loginctl\s+lock-session|hyprlock|lock\.sh)\b")
_SUSPEND_RE = re.compile(r"^\s*(?:#\s*)?on-timeout\s*=\s*.*systemctl\s+suspend\b")
_SCREEN_OFF_RE = re.compile(r"^(\s*SCREEN_OFF_SECONDS\s*=\s*)(\d+)\b(.*)$", re.MULTILINE)


@dataclass(frozen=True)
class PowerState:
    lock_enabled: bool
    lock_timeout: int
    screen_off: int
    sleep_enabled: bool
    sleep_timeout: int
    conf_exists: bool


def conf_path() -> Path:
    return paths.hypr_dir() / "hypridle.conf"


def lock_script_path() -> Path:
    return paths.hypr_dir() / "scripts" / "lock.sh"


def _find_listener(lines: list[str], action_re: re.Pattern, default_timeout: int) -> Optional[tuple[int, int, bool, int]]:
    """Return (start, end_inclusive, enabled, timeout) for a listener matching `action_re`."""
    i = 0
    while i < len(lines):
        if _LISTENER_START.match(lines[i]):
            j = i + 1
            while j < len(lines) and not _LISTENER_END.match(lines[j]):
                j += 1
            if j < len(lines):
                body = lines[i : j + 1]
                if any(action_re.match(ln) for ln in body):
                    enabled = not any(ln.lstrip().startswith("#") for ln in body if ln.strip())
                    timeout = default_timeout
                    for ln in body:
                        tm = _TIMEOUT_RE.match(ln)
                        if tm:
                            timeout = int(tm.group(1))
                            break
                    return i, j, enabled, timeout
                i = j
        i += 1
    return None


def parse_hypridle(text: str) -> tuple[bool, int, bool, int]:
    """Read (lock_enabled, lock_timeout, sleep_enabled, sleep_timeout) from hypridle.conf text."""
    lines = text.splitlines()
    lock = _find_listener(lines, _LOCK_RE, DEFAULT_LOCK_TIMEOUT)
    slp = _find_listener(lines, _SUSPEND_RE, DEFAULT_SLEEP_TIMEOUT)
    lock_enabled, lock_timeout = (lock[2], lock[3]) if lock else (False, DEFAULT_LOCK_TIMEOUT)
    sleep_enabled, sleep_timeout = (slp[2], slp[3]) if slp else (False, DEFAULT_SLEEP_TIMEOUT)
    return lock_enabled, lock_timeout, sleep_enabled, sleep_timeout


def _render_listener(enabled: bool, timeout: int, cmd: str) -> list[str]:
    prefix = "" if enabled else "# "
    return [
        f"{prefix}listener {{",
        f"{prefix}    timeout    = {int(timeout)}",
        f"{prefix}    on-timeout = {cmd}",
        f"{prefix}}}",
    ]


def _patch_one_listener(
    lines: list[str], action_re: re.Pattern, default_timeout: int, enabled: bool, timeout: int, cmd: str, header: str
) -> list[str]:
    block = _render_listener(enabled, max(30, int(timeout)), cmd)
    found = _find_listener(lines, action_re, default_timeout)
    if found is not None:
        s, e, _, _ = found
        return lines[:s] + block + lines[e + 1 :]
    out = list(lines)
    if out and out[-1].strip():
        out.append("")
    out.append(header)
    out.extend(block)
    return out


def patch_hypridle(
    text: str,
    *,
    lock_enabled: Optional[bool] = None,
    lock_timeout: Optional[int] = None,
    sleep_enabled: Optional[bool] = None,
    sleep_timeout: Optional[int] = None,
) -> str:
    """Update lock and/or suspend listeners in hypridle.conf."""
    cur_le, cur_lt, cur_se, cur_st = parse_hypridle(text)
    lines = text.splitlines()
    if lock_enabled is not None or lock_timeout is not None:
        lines = _patch_one_listener(
            lines,
            _LOCK_RE,
            DEFAULT_LOCK_TIMEOUT,
            cur_le if lock_enabled is None else lock_enabled,
            cur_lt if lock_timeout is None else lock_timeout,
            "loginctl lock-session",
            "# Idle lock (managed by Glass Settings)",
        )
    if sleep_enabled is not None or sleep_timeout is not None:
        lines = _patch_one_listener(
            lines,
            _SUSPEND_RE,
            DEFAULT_SLEEP_TIMEOUT,
            cur_se if sleep_enabled is None else sleep_enabled,
            cur_st if sleep_timeout is None else sleep_timeout,
            "systemctl suspend",
            "# Idle suspend (managed by Glass Settings)",
        )
    return "\n".join(lines) + "\n"


def parse_screen_off(text: str) -> int:
    m = _SCREEN_OFF_RE.search(text)
    if m:
        return int(m.group(2))
    return DEFAULT_SCREEN_OFF


def patch_screen_off(text: str, seconds: int) -> str:
    seconds = max(0, int(seconds))
    if _SCREEN_OFF_RE.search(text):
        return _SCREEN_OFF_RE.sub(lambda m: f"{m.group(1)}{seconds}{m.group(3)}", text, count=1)
    lines = text.splitlines()
    if lines and lines[0].startswith("#!"):
        lines.insert(1, f"SCREEN_OFF_SECONDS={seconds}")
    else:
        lines.insert(0, f"SCREEN_OFF_SECONDS={seconds}")
    return "\n".join(lines) + "\n"


def _write_atomic(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = target.stat().st_mode & 0o777 if target.exists() else 0o644
    fd, tmp = tempfile.mkstemp(prefix=f".{target.name}-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def status() -> PowerState:
    cpath = conf_path()
    try:
        ctext = cpath.read_text(encoding="utf-8")
        conf_exists = True
    except OSError:
        ctext = ""
        conf_exists = False
    le, lt, se, st = parse_hypridle(ctext) if conf_exists else (False, DEFAULT_LOCK_TIMEOUT, False, DEFAULT_SLEEP_TIMEOUT)
    try:
        screen_off = parse_screen_off(lock_script_path().read_text(encoding="utf-8"))
    except OSError:
        screen_off = DEFAULT_SCREEN_OFF
    return PowerState(le, lt, screen_off, se, st, conf_exists)


def restart_hypridle() -> proc.Result:
    """Reload hypridle so changes in hypridle.conf take effect immediately."""
    if proc.have("systemctl"):
        active = proc.run(["systemctl", "--user", "is-active", "--quiet", "hypridle"], timeout=4)
        if active.ok:
            return proc.run(["systemctl", "--user", "restart", "hypridle"], timeout=6)
    if not proc.have("hypridle"):
        return proc.Result(0, "", "")
    proc.run(["pkill", "-x", "hypridle"], timeout=3)
    try:
        proc.spawn_detached(["hypridle"])
    except OSError as exc:
        return proc.Result(1, "", f"Couldn't restart hypridle: {exc}")
    return proc.Result(0, "", "")


def apply_idle(
    *,
    lock_enabled: Optional[bool] = None,
    lock_timeout: Optional[int] = None,
    sleep_enabled: Optional[bool] = None,
    sleep_timeout: Optional[int] = None,
    restart: bool = True,
) -> proc.Result:
    path = conf_path()
    if not path.parent.is_dir():
        return proc.Result(1, "", f"{paths.tilde(str(path.parent))} doesn't exist")
    try:
        existing = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        existing = ""
    except OSError as exc:
        return proc.Result(1, "", f"Couldn't read {paths.tilde(str(path))}: {exc}")
    updated = patch_hypridle(
        existing,
        lock_enabled=lock_enabled,
        lock_timeout=lock_timeout,
        sleep_enabled=sleep_enabled,
        sleep_timeout=sleep_timeout,
    )
    try:
        _write_atomic(path, updated)
    except OSError as exc:
        return proc.Result(1, "", f"Couldn't write {paths.tilde(str(path))}: {exc}")
    if not restart:
        return proc.Result(0, "", "")
    return restart_hypridle()


def apply_screen_off(seconds: int) -> proc.Result:
    path = lock_script_path()
    if not path.is_file():
        return proc.Result(1, "", f"{paths.tilde(str(path))} not found")
    try:
        existing = path.read_text(encoding="utf-8")
    except OSError as exc:
        return proc.Result(1, "", f"Couldn't read {paths.tilde(str(path))}: {exc}")
    updated = patch_screen_off(existing, seconds)
    try:
        _write_atomic(path, updated)
    except OSError as exc:
        return proc.Result(1, "", f"Couldn't write {paths.tilde(str(path))}: {exc}")
    return proc.Result(0, "", "")


def sleep_now() -> proc.Result:
    if not proc.have("systemctl"):
        return proc.Result(127, "", "systemctl isn't installed")
    return proc.run(["systemctl", "suspend"], timeout=10)
