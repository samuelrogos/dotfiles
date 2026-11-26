"""Setting a video / picture wallpaper with mpvpaper (video) or swaybg (picture).

Processes are launched in the exact shape the old autostart used
(`mpvpaper -o "<opts>" DP-1 /path`), so existing tooling that matches on that
command line keeps working.
"""

from __future__ import annotations

import os
import signal
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from . import config, hypr, paths, proc

VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".ogv", ".flv", ".wmv", ".gif"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".avif", ".jxl"}
FITS = ("fill", "fit", "stretch")


class WallpaperError(Exception):
    pass


def kind_of(path: str) -> Optional[str]:
    ext = Path(path).suffix.lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in IMAGE_EXT:
        return "image"
    return None


def ipc_socket(output: str, runtime_dir: Optional[Path] = None) -> Path:
    """Per-output mpvpaper JSON IPC socket path (used by lock.sh for live wallpaper frames)."""
    base = runtime_dir if runtime_dir is not None else paths.runtime_dir()
    return base / f"glass-mpvpaper-{_safe(output)}.sock"


def mpv_options(kind: str, fit: str, hwdec: bool, ipc_path: Optional[str] = None) -> str:
    """The string handed to `mpvpaper -o`."""
    parts = ["no-audio"]
    if kind == "video":
        parts.append("loop")
        if hwdec:
            parts.append("hwdec=auto")
    else:
        parts.append("image-display-duration=inf")
    if fit == "fill":
        parts.append("panscan=1.0")
    elif fit == "stretch":
        parts.append("no-keepaspect")
    if ipc_path:
        parts.append(f"input-ipc-server={ipc_path}")
    return " ".join(parts)


@dataclass
class Plan:
    kind: str                 # "video" | "image"
    backend: str              # "mpvpaper" | "swaybg"
    argvs: list[list[str]]
    outputs: list[str]
    pause: bool               # should the fullscreen watcher run?


def plan(wp: dict, outputs: Iterable[str], tools: Optional[set[str]] = None, ipc_dir: Optional[Path] = None) -> Plan:
    path = os.path.expanduser(str(wp.get("path") or ""))
    outputs = list(outputs)
    if not path:
        raise WallpaperError("No wallpaper selected.")
    if not os.path.isfile(path):
        raise WallpaperError(f"File not found: {path}")
    kind = kind_of(path)
    if kind is None:
        raise WallpaperError("Unsupported file type. Pick a video or a picture.")
    if not outputs:
        raise WallpaperError("Couldn't detect any monitors. Is Hyprland running?")
    if tools is None:
        tools = {t for t in ("mpvpaper", "swaybg") if proc.have(t)}
    fit = wp.get("fit") if wp.get("fit") in FITS else "fill"
    hwdec = bool(wp.get("hwdec", True))

    if kind == "image" and "swaybg" in tools:
        backend = "swaybg"
        mode = {"fill": "fill", "fit": "fit", "stretch": "stretch"}[fit]
        argvs = [["swaybg", "-o", out, "-i", path, "-m", mode] for out in outputs]
    elif "mpvpaper" in tools:
        backend = "mpvpaper"
        argvs = [
            [
                "mpvpaper",
                "-o",
                mpv_options(kind, fit, hwdec, str(ipc_socket(out, ipc_dir)) if ipc_dir is not None else None),
                out,
                path,
            ]
            for out in outputs
        ]
    else:
        need = "mpvpaper" if kind == "video" else "swaybg (or mpvpaper)"
        raise WallpaperError(f"{need} is not installed.")
    pause = kind == "video" and bool(wp.get("pause_fullscreen", True))
    return Plan(kind, backend, argvs, outputs, pause)


# --- finding / stopping running wallpaper processes ------------------------------------------


@dataclass
class Running:
    pid: int
    prog: str
    output: str
    path: str


def _parse_cmdline(args: list[str]) -> Optional[Running]:
    if not args:
        return None
    prog = os.path.basename(args[0])
    if prog == "mpvpaper" and len(args) >= 3:
        return Running(0, prog, args[-2], args[-1])
    if prog == "swaybg":
        out = path = ""
        for i, a in enumerate(args[:-1]):
            if a in ("-o", "--output"):
                out = args[i + 1]
            elif a in ("-i", "--image"):
                path = args[i + 1]
        return Running(0, prog, out, path)
    return None


def running(proc_root: str = "/proc") -> list[Running]:
    """Wallpaper processes of the current user, found by scanning /proc."""
    found: list[Running] = []
    me = os.getuid()
    try:
        entries = os.listdir(proc_root)
    except OSError:
        return found
    for name in entries:
        if not name.isdigit():
            continue
        base = os.path.join(proc_root, name)
        try:
            if os.stat(base).st_uid != me:
                continue
            with open(os.path.join(base, "cmdline"), "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        info = _parse_cmdline(args)
        if info is not None:
            info.pid = int(name)
            found.append(info)
    return found


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # A zombie still "exists"; treat it as gone.
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            return fh.read().rsplit(b")", 1)[1].split()[0] != b"Z"
    except (OSError, IndexError):
        return True


def terminate(pids: Iterable[int], grace: float = 2.0) -> None:
    """Stop processes politely. They may be SIGSTOPped (paused during fullscreen) and a
    stopped process ignores SIGTERM until it is resumed, so resume first."""
    pids = list(pids)
    for pid in pids:
        for sig in (signal.SIGCONT, signal.SIGTERM):
            try:
                os.kill(pid, sig)
            except OSError:
                break
    deadline = time.monotonic() + grace
    while pids and time.monotonic() < deadline:
        pids = [p for p in pids if _alive(p)]
        if pids:
            time.sleep(0.05)
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


# --- fullscreen-pause watcher -------------------------------------------------------------------


def watcher_pidfile() -> Path:
    return paths.runtime_dir() / "glass-settings-watch.pid"


def watcher_pid() -> Optional[int]:
    try:
        pid = int(watcher_pidfile().read_text().strip())
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            if b"watch-fullscreen" not in fh.read():
                return None
        return pid if _alive(pid) else None
    except (OSError, ValueError):
        return None


def ensure_watcher(enabled: bool) -> None:
    pid = watcher_pid()
    if enabled:
        if pid:
            try:
                os.kill(pid, signal.SIGUSR1)  # nudge: look at the new wallpaper processes now
            except OSError:
                pass
            return
        env = dict(os.environ)
        env["PYTHONPATH"] = str(paths.package_parent()) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        env["PYTHONSAFEPATH"] = "1"   # a folder called glass_settings in the current directory must not win
        proc.spawn_detached([sys.executable, "-m", "glass_settings", "--watch-fullscreen"], env=env)
    elif pid:
        try:
            os.kill(pid, signal.SIGTERM)  # the watcher resumes paused wallpapers on its way out
        except OSError:
            pass


# --- applying -------------------------------------------------------------------------------------


@dataclass
class ApplyResult:
    ok: bool
    message: str = ""
    backend: str = ""

    @property
    def text(self) -> str:
        return self.message


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name) or "output"


def _failure_text(log: Path, prog: str, rc: Optional[int]) -> str:
    try:
        lines = [ln.strip() for ln in log.read_text(errors="replace").splitlines() if ln.strip()]
        if lines:
            return f"{prog}: {lines[-1]}"
    except OSError:
        pass
    return f"{prog} exited right away (code {rc})."


def detect_outputs(cfg: Optional[dict] = None, retries: int = 1, delay: float = 0.5) -> list[str]:
    """Monitor names from Hyprland; falls back to the last known list.
    At login Hyprland may need a moment, hence the retries."""
    for attempt in range(max(1, retries)):
        names = [m.name for m in hypr.monitors()]
        if names:
            return names
        if attempt + 1 < retries:
            time.sleep(delay)
    return list((cfg or {}).get("last_monitors") or [])


def apply(wp: dict, outputs: Iterable[str], settle: Optional[float] = None) -> ApplyResult:
    """Start the new wallpaper, and only once it is up retire the old one (no flicker).
    If the new one dies immediately the old wallpaper is left alone."""
    rt = paths.runtime_dir()
    try:
        pl = plan(wp, outputs, ipc_dir=rt)
    except WallpaperError as exc:
        return ApplyResult(False, str(exc))

    old = running()
    launched: list[tuple] = []
    for argv, out in zip(pl.argvs, pl.outputs):
        if pl.backend == "mpvpaper":
            try:
                ipc_socket(out, rt).unlink()
            except OSError:
                pass
        log = paths.cache_dir() / f"wallpaper-{_safe(out)}.log"
        try:
            child = proc.spawn_detached(argv, log=log)
        except OSError as exc:
            _drop(launched)
            return ApplyResult(False, f"Couldn't start {argv[0]}: {exc}")
        launched.append((child, log, argv[0]))

    wait = settle if settle is not None else (1.5 if pl.kind == "video" else 0.6)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        for child, log, prog in launched:
            if child.poll() is not None:
                msg = _failure_text(log, prog, child.returncode)
                _drop(launched)
                return ApplyResult(False, msg)
        time.sleep(0.05)

    new_pids = {child.pid for child, _, _ in launched}
    terminate([r.pid for r in old if r.pid not in new_pids])
    proc.run(["pkill", "-f", "wallpaper-pause.sh"], timeout=3)  # the old hand-written watcher
    ensure_watcher(pl.pause)
    return ApplyResult(True, "", pl.backend)


def _drop(launched: list[tuple]) -> None:
    terminate([c.pid for c, _, _ in launched if c.poll() is None])


def restore() -> ApplyResult:
    """Apply the saved wallpaper (used at login and by `--restore-wallpaper`)."""
    cfg = config.load()
    wp = cfg["wallpaper"]
    if not wp.get("path"):
        return ApplyResult(True, "No wallpaper has been chosen yet. Open Glass Settings > Wallpaper.")
    outputs = detect_outputs(cfg, retries=10)
    res = apply(wp, outputs)
    if res.ok and outputs and outputs != cfg.get("last_monitors"):
        cfg["last_monitors"] = outputs
        try:
            config.save(cfg)
        except OSError:
            pass
    return res


def stop_all() -> None:
    terminate([r.pid for r in running()])
    ensure_watcher(False)
