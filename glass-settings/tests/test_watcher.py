import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from glass_settings import hypr, watcher
from glass_settings import wallpaper as wp

ROOT = Path(__file__).resolve().parent.parent


def test_is_real_fullscreen_handles_both_hyprctl_dialects():
    assert watcher.is_real_fullscreen({"fullscreen": 2})
    assert not watcher.is_real_fullscreen({"fullscreen": 1})          # maximized keeps the wallpaper playing
    assert not watcher.is_real_fullscreen({"fullscreen": 0})
    assert not watcher.is_real_fullscreen({"fullscreen": False})
    assert watcher.is_real_fullscreen({"fullscreen": True, "fullscreenMode": 2})
    assert not watcher.is_real_fullscreen({"fullscreen": True, "fullscreenMode": 1})
    assert not watcher.is_real_fullscreen({})


def test_paused_outputs():
    clients = [
        {"mapped": True, "fullscreen": 2, "workspace": {"id": 1}},
        {"mapped": True, "fullscreen": 1, "workspace": {"id": 2}},
        {"mapped": True, "fullscreen": True, "fullscreenMode": 2, "workspace": {"id": 4}},
        {"mapped": False, "fullscreen": 2, "workspace": {"id": 5}},
        {"fullscreen": 2, "workspace": {"id": 7}},   # on a workspace nobody is looking at
    ]
    monitors = [
        hypr.Monitor("DP-1", workspace=1),
        hypr.Monitor("DP-2", workspace=2),
        hypr.Monitor("HDMI-A-1", workspace=4),
        hypr.Monitor("DP-3", workspace=5),
    ]
    assert watcher.paused_outputs(clients, monitors) == {"DP-1", "HDMI-A-1"}


def test_apply_pause_state_only_signals_on_change(monkeypatch):
    sent = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: sent.append((pid, sig)))
    procs = [wp.Running(1, "mpvpaper", "DP-1", "/v"), wp.Running(2, "mpvpaper", "DP-2", "/v"), wp.Running(3, "swaybg", "DP-1", "/p")]
    state: dict = {}
    watcher.apply_pause_state({"DP-1"}, state, procs)
    assert (1, signal.SIGSTOP) in sent and (2, signal.SIGCONT) in sent
    assert all(pid != 3 for pid, _ in sent)          # a still picture is never paused
    sent.clear()
    watcher.apply_pause_state({"DP-1"}, state, procs)
    assert sent == []                                  # unchanged -> no signals
    watcher.apply_pause_state(set(), state, procs[:1])
    assert sent == [(1, signal.SIGCONT)]
    assert 2 not in state                              # forgotten once the process is gone


def _proc_state(pid: int) -> str:
    with open(f"/proc/{pid}/stat", "rb") as fh:
        return fh.read().rsplit(b")", 1)[1].split()[0].decode()


def _wait_for(pred, timeout=6.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


def test_watcher_end_to_end(fake_path, tmp_path):
    """Real watcher process, fake Hyprland socket + hyprctl, fake wallpaper daemons."""
    base = Path(tempfile.mkdtemp(prefix="gsw"))        # short path: AF_UNIX limit is ~108 chars
    run_dir = base / "run"
    sock_dir = run_dir / "hypr" / "testsig"
    sock_dir.mkdir(parents=True)
    state_dir = base / "state"
    state_dir.mkdir()
    bin_dir = base / "bin"
    bin_dir.mkdir()
    hyprctl = bin_dir / "hyprctl"
    hyprctl.write_text(
        "#!/bin/sh\n"
        'case "$1" in\n'
        '  monitors) cat "$FAKE_HYPR/monitors.json";;\n'
        '  clients) cat "$FAKE_HYPR/clients.json";;\n'
        "esac\n"
    )
    hyprctl.chmod(0o755)
    (state_dir / "monitors.json").write_text(
        json.dumps([{"name": "DP-1", "width": 2560, "height": 1440, "activeWorkspace": {"id": 1}},
                    {"name": "DP-2", "width": 1920, "height": 1080, "activeWorkspace": {"id": 2}}])
    )
    (state_dir / "clients.json").write_text("[]")

    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(sock_dir / ".socket2.sock"))
    server.listen(1)
    server.settimeout(10)

    dp1 = subprocess.Popen(["mpvpaper", "-o", "no-audio loop", "DP-1", "/v.mp4"])
    dp2 = subprocess.Popen(["mpvpaper", "-o", "no-audio loop", "DP-2", "/v.mp4"])
    env = dict(
        os.environ,
        PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        XDG_RUNTIME_DIR=str(run_dir),
        HYPRLAND_INSTANCE_SIGNATURE="testsig",
        FAKE_HYPR=str(state_dir),
        PYTHONPATH=str(ROOT),
    )
    w = subprocess.Popen([sys.executable, "-m", "glass_settings", "--watch-fullscreen"], env=env, cwd=str(ROOT))
    try:
        conn, _ = server.accept()
        assert _wait_for(lambda: wp.watcher_pidfile().exists() or (run_dir / "glass-settings-watch.pid").exists())

        def fullscreen(on: bool):
            data = [{"mapped": True, "fullscreen": 2, "workspace": {"id": 1}}] if on else []
            (state_dir / "clients.json").write_text(json.dumps(data))
            conn.sendall(b"fullscreen>>%d\n" % (1 if on else 0))

        assert _wait_for(lambda: _proc_state(dp1.pid) != "T")
        fullscreen(True)
        assert _wait_for(lambda: _proc_state(dp1.pid) == "T"), "DP-1 should pause under a fullscreen window"
        assert _proc_state(dp2.pid) != "T", "DP-2 has no fullscreen window and must keep playing"
        fullscreen(False)
        assert _wait_for(lambda: _proc_state(dp1.pid) != "T"), "DP-1 should resume"
        fullscreen(True)
        assert _wait_for(lambda: _proc_state(dp1.pid) == "T")

        w.send_signal(signal.SIGTERM)  # shutting down must never leave a wallpaper frozen
        assert w.wait(timeout=6) == 0
        assert _wait_for(lambda: _proc_state(dp1.pid) != "T"), "watcher exit must resume paused wallpapers"
    finally:
        for p in (w, dp1, dp2):
            if p.poll() is None:
                p.kill()
            p.wait(timeout=5)
        server.close()
