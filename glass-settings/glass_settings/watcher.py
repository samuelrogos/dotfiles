"""Pause video wallpapers while a window is really fullscreen on their monitor.

Same rule as the old wallpaper-pause.sh: only *fullscreen* (mode 2) counts,
maximized windows keep the wallpaper playing.  mpvpaper is paused with SIGSTOP and
resumed with SIGCONT.  Run with `glass-settings --watch-fullscreen`.
"""

from __future__ import annotations

import fcntl
import os
import select
import signal
import socket
import time
from typing import Iterable, Optional

from . import hypr, paths, wallpaper

# Hyprland socket2 events that can change what is fullscreen where.
RELEVANT = {
    "fullscreen",
    "workspace", "workspacev2",
    "focusedmon", "focusedmonv2",
    "openwindow", "closewindow",
    "movewindow", "movewindowv2",
    "moveworkspace", "moveworkspacev2",
    "monitoradded", "monitoraddedv2", "monitorremoved", "monitorremovedv2",
}
POLL_SECONDS = 3.0
DEBOUNCE = 0.04


def is_real_fullscreen(client: dict) -> bool:
    fs = client.get("fullscreen")
    if fs is True:                       # older hyprctl: bool + fullscreenMode
        return client.get("fullscreenMode") == 2
    return fs == 2                       # newer hyprctl: 0 none, 1 maximized, 2 fullscreen


def paused_outputs(clients: Iterable[dict], monitors: Iterable[hypr.Monitor]) -> set[str]:
    """Names of monitors whose active workspace contains a fullscreen window."""
    full_ws: set = set()
    for c in clients:
        if not c.get("mapped", True) or not is_real_fullscreen(c):
            continue
        ws = c.get("workspace")
        if isinstance(ws, dict):
            full_ws.add(ws.get("id"))
    return {m.name for m in monitors if m.workspace in full_ws}


def apply_pause_state(held: set[str], state: dict[int, bool], procs: Optional[list] = None) -> None:
    """SIGSTOP / SIGCONT the mpvpaper processes so they match `held`."""
    procs = wallpaper.running() if procs is None else procs
    seen = set()
    for r in procs:
        seen.add(r.pid)
        if r.prog != "mpvpaper":
            continue
        want = r.output in held
        if state.get(r.pid) != want:
            try:
                os.kill(r.pid, signal.SIGSTOP if want else signal.SIGCONT)
            except OSError:
                continue
            state[r.pid] = want
    for pid in [p for p in state if p not in seen]:
        del state[pid]


def _update(state: dict[int, bool]) -> None:
    mons = hypr.monitors()
    if not mons:
        return  # hyprctl hiccup; don't flip anything on bad data
    apply_pause_state(paused_outputs(hypr.clients(), mons), state)


def _resume_all() -> None:
    for r in wallpaper.running():
        if r.prog == "mpvpaper":
            try:
                os.kill(r.pid, signal.SIGCONT)
            except OSError:
                pass


def _event_socket() -> Optional[socket.socket]:
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not sig or not runtime:
        return None
    path = os.path.join(runtime, "hypr", sig, ".socket2.sock")
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(path)
        return s
    except OSError:
        return None


def run() -> int:
    lock_path = paths.runtime_dir() / "glass-settings-watch.lock"
    lock = open(lock_path, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0  # another watcher is already running

    events = _event_socket()
    if events is None:
        print("glass-settings: no Hyprland event socket; is Hyprland running?")
        return 1
    pidfile = wallpaper.watcher_pidfile()
    pidfile.write_text(str(os.getpid()))

    # Self-pipe so SIGUSR1 / SIGTERM wake select() immediately.
    wake_r, wake_w = socket.socketpair()
    wake_w.setblocking(False)
    signal.set_wakeup_fd(wake_w.fileno(), warn_on_full_buffer=False)
    flags = {"update": True, "stop": False}
    signal.signal(signal.SIGUSR1, lambda *_: flags.__setitem__("update", True))
    signal.signal(signal.SIGTERM, lambda *_: flags.__setitem__("stop", True))
    signal.signal(signal.SIGINT, lambda *_: flags.__setitem__("stop", True))

    state: dict[int, bool] = {}
    buf = b""
    pending_since: Optional[float] = None
    last = 0.0
    try:
        while not flags["stop"]:
            timeout = POLL_SECONDS
            if flags["update"] or pending_since is not None:
                timeout = DEBOUNCE
            ready, _, _ = select.select([events, wake_r], [], [], timeout)
            now = time.monotonic()
            if wake_r in ready:
                try:
                    wake_r.recv(4096)
                except OSError:
                    pass
            if events in ready:
                chunk = events.recv(65536)
                if not chunk:
                    break  # Hyprland went away
                buf += chunk
                *lines, buf = buf.split(b"\n")
                for line in lines:
                    name = line.split(b">>", 1)[0].decode("utf-8", "replace")
                    if name in RELEVANT:
                        pending_since = pending_since or now
            due = (
                flags["update"]
                or (pending_since is not None and now - pending_since >= DEBOUNCE)
                or now - last >= POLL_SECONDS
            )
            if due and not flags["stop"]:
                _update(state)
                flags["update"] = False
                pending_since = None
                last = time.monotonic()
    finally:
        _resume_all()
        try:
            pidfile.unlink()
        except OSError:
            pass
    return 0
