import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

from glass_settings import config, hypr
from glass_settings import wallpaper as wp


def make_file(tmp_path: Path, name: str) -> str:
    p = tmp_path / name
    p.write_bytes(b"x")
    return str(p)


@pytest.fixture
def cleanup():
    yield
    wp.terminate([r.pid for r in wp.running()], grace=2)
    for _ in range(20):
        try:
            if os.waitpid(-1, os.WNOHANG) == (0, 0):
                break
        except ChildProcessError:
            break


def test_kind_of():
    assert wp.kind_of("/a/b.MP4") == "video"
    assert wp.kind_of("/a/b.gif") == "video"      # animated, so it loops like a video
    assert wp.kind_of("/a/b.PNG") == "image"
    assert wp.kind_of("/a/b.txt") is None
    assert wp.kind_of("/a/noext") is None


def test_mpv_options_match_the_old_hand_written_autostart():
    # autostart.lua used: "no-audio loop hwdec=auto"
    assert wp.mpv_options("video", "fit", True) == "no-audio loop hwdec=auto"
    assert wp.mpv_options("video", "fill", True) == "no-audio loop hwdec=auto panscan=1.0"
    assert wp.mpv_options("video", "stretch", False) == "no-audio loop no-keepaspect"
    assert wp.mpv_options("image", "fill", True) == "no-audio image-display-duration=inf panscan=1.0"


def test_plan_video_uses_the_old_command_shape(tmp_path):
    video = make_file(tmp_path, "winter forest.mp4")  # a space in the name must survive (argv, not a shell string)
    pl = wp.plan({"path": video, "fit": "fit", "hwdec": True, "pause_fullscreen": True}, ["DP-1", "DP-2"], tools={"mpvpaper", "swaybg"})
    assert pl.backend == "mpvpaper" and pl.kind == "video" and pl.pause
    assert pl.argvs == [
        ["mpvpaper", "-o", "no-audio loop hwdec=auto", "DP-1", video],
        ["mpvpaper", "-o", "no-audio loop hwdec=auto", "DP-2", video],
    ]
    # the old watcher matched "^mpvpaper .* DP-1 " on the joined command line
    import re
    assert re.search(r"^mpvpaper .* DP-1 ", " ".join(pl.argvs[0]))


def test_plan_image_prefers_swaybg(tmp_path):
    img = make_file(tmp_path, "a.png")
    pl = wp.plan({"path": img, "fit": "fill", "pause_fullscreen": True}, ["DP-1"], tools={"mpvpaper", "swaybg"})
    assert pl.backend == "swaybg" and not pl.pause   # nothing to pause for a still picture
    assert pl.argvs == [["swaybg", "-o", "DP-1", "-i", img, "-m", "fill"]]


def test_plan_image_falls_back_to_mpvpaper(tmp_path):
    img = make_file(tmp_path, "a.jpg")
    pl = wp.plan({"path": img, "fit": "stretch"}, ["DP-1"], tools={"mpvpaper"})
    assert pl.backend == "mpvpaper"
    assert pl.argvs == [["mpvpaper", "-o", "no-audio image-display-duration=inf no-keepaspect", "DP-1", img]]


def test_plan_errors(tmp_path):
    img = make_file(tmp_path, "a.png")
    vid = make_file(tmp_path, "a.mp4")
    bad = make_file(tmp_path, "a.txt")
    for wallpaper, outputs, tools, text in [
        ({}, ["DP-1"], {"mpvpaper"}, "No wallpaper"),
        ({"path": str(tmp_path / "missing.mp4")}, ["DP-1"], {"mpvpaper"}, "File not found"),
        ({"path": bad}, ["DP-1"], {"mpvpaper"}, "Unsupported"),
        ({"path": vid}, [], {"mpvpaper"}, "monitors"),
        ({"path": vid}, ["DP-1"], {"swaybg"}, "mpvpaper is not installed"),
        ({"path": img}, ["DP-1"], set(), "swaybg"),
    ]:
        with pytest.raises(wp.WallpaperError, match=text):
            wp.plan(wallpaper, outputs, tools=tools)


def test_parse_cmdline_of_old_and_new_style_processes():
    old = ["mpvpaper", "-o", "no-audio loop hwdec=auto", "DP-1", "/home/samuel/Videos/winterforest.mp4"]
    r = wp._parse_cmdline(old)
    assert (r.prog, r.output, r.path) == ("mpvpaper", "DP-1", "/home/samuel/Videos/winterforest.mp4")
    r = wp._parse_cmdline(["/usr/bin/swaybg", "-o", "DP-2", "-i", "/p/a.png", "-m", "fill"])
    assert (r.prog, r.output, r.path) == ("swaybg", "DP-2", "/p/a.png")
    assert wp._parse_cmdline(["bash", "-c", "mpvpaper x y"]) is None
    assert wp._parse_cmdline([]) is None


def test_running_scans_a_proc_tree(tmp_path):
    root = tmp_path / "proc"
    for pid, args in {
        "100": ["mpvpaper", "-o", "no-audio loop", "DP-1", "/v.mp4"],
        "101": ["bash", "-c", "mpvpaper"],
        "102": ["swaybg", "-o", "DP-2", "-i", "/p.png", "-m", "fill"],
    }.items():
        (root / pid).mkdir(parents=True)
        (root / pid / "cmdline").write_bytes(b"\0".join(a.encode() for a in args) + b"\0")
    (root / "self").mkdir()
    found = sorted((r.pid, r.prog, r.output) for r in wp.running(str(root)))
    assert found == [(100, "mpvpaper", "DP-1"), (102, "swaybg", "DP-2")]


def test_terminate_resumes_a_paused_process_first():
    """A SIGSTOPped process ignores SIGTERM until it is continued (the fullscreen-pause case)."""
    child = subprocess.Popen(["sleep", "60"])
    os.kill(child.pid, signal.SIGSTOP)
    time.sleep(0.1)
    wp.terminate([child.pid], grace=3)
    # killed by SIGTERM (graceful) rather than the SIGKILL fallback
    assert child.wait(timeout=5) == -signal.SIGTERM


def test_apply_video_swaps_without_killing_first(home, fake_path, tmp_path, monkeypatch, cleanup):
    nudges = []
    monkeypatch.setattr(wp, "ensure_watcher", nudges.append)
    video = make_file(tmp_path, "new.mp4")
    old = subprocess.Popen(["mpvpaper", "-o", "x", "DP-1", "/old.mp4"])
    os.kill(old.pid, signal.SIGSTOP)  # paused by a fullscreen game
    time.sleep(0.15)

    res = wp.apply({"path": video, "fit": "fill", "hwdec": True, "pause_fullscreen": True}, ["DP-1", "DP-2"], settle=0.3)
    assert res.ok and res.backend == "mpvpaper"
    assert old.wait(timeout=5) == -signal.SIGTERM  # old one retired gracefully, even though it was stopped
    live = wp.running()
    assert sorted(r.output for r in live) == ["DP-1", "DP-2"]
    assert all(r.path == video for r in live)
    assert nudges == [True]


def test_apply_picture_uses_swaybg_and_stops_the_watcher(home, fake_path, tmp_path, monkeypatch, cleanup):
    nudges = []
    monkeypatch.setattr(wp, "ensure_watcher", nudges.append)
    img = make_file(tmp_path, "pic.png")
    res = wp.apply({"path": img, "fit": "fit", "pause_fullscreen": True}, ["DP-1"], settle=0.2)
    assert res.ok and res.backend == "swaybg"
    assert [r.prog for r in wp.running()] == ["swaybg"]
    assert nudges == [False]


def test_apply_failure_keeps_the_old_wallpaper(home, fake_path, tmp_path, monkeypatch, cleanup):
    monkeypatch.setattr(wp, "ensure_watcher", lambda enabled: None)
    video = make_file(tmp_path, "new.mp4")
    old = subprocess.Popen(["mpvpaper", "-o", "x", "DP-1", "/old.mp4"])
    time.sleep(0.1)
    monkeypatch.setenv("FAKEWP_FAIL", "1")
    res = wp.apply({"path": video}, ["DP-1"], settle=0.5)
    assert not res.ok
    assert "Wayland compositor" in res.message  # the daemon's own error is surfaced
    assert old.poll() is None  # still running


def test_restore_applies_saved_config(home, fake_path, tmp_path, monkeypatch, cleanup):
    monkeypatch.setattr(wp, "ensure_watcher", lambda enabled: None)
    video = make_file(tmp_path, "saved.mp4")
    cfg = config.load()
    cfg["wallpaper"].update(path=video, fit="fit")
    config.save(cfg)
    monkeypatch.setattr(hypr, "monitors", lambda: [hypr.Monitor("DP-1"), hypr.Monitor("DP-2")])
    orig = wp.apply
    monkeypatch.setattr(wp, "apply", lambda w, o, settle=None: orig(w, o, settle=0.2))
    res = wp.restore()
    assert res.ok
    assert sorted(r.output for r in wp.running()) == ["DP-1", "DP-2"]
    assert config.load()["last_monitors"] == ["DP-1", "DP-2"]


def test_restore_with_nothing_configured_does_nothing(home, monkeypatch):
    monkeypatch.setattr(wp, "apply", lambda *a, **k: pytest.fail("must not touch the running wallpaper"))
    res = wp.restore()
    assert res.ok and "No wallpaper" in res.message


def test_detect_outputs_falls_back_to_last_known(monkeypatch):
    monkeypatch.setattr(hypr, "monitors", lambda: [])
    assert wp.detect_outputs({"last_monitors": ["DP-9"]}) == ["DP-9"]
    monkeypatch.setattr(hypr, "monitors", lambda: [hypr.Monitor("DP-1")])
    assert wp.detect_outputs({"last_monitors": ["DP-9"]}) == ["DP-1"]


def test_config_roundtrip_and_recent(home):
    cfg = config.load()
    assert cfg["wallpaper"]["fit"] == "fill" and cfg["wallpaper"]["pause_fullscreen"] is True
    for i in range(12):
        config.push_recent(cfg, f"/x/{i}.mp4")
    config.push_recent(cfg, "/x/5.mp4")  # moves to front, no duplicates
    assert cfg["wallpaper"]["recent"][0] == "/x/5.mp4"
    assert len(cfg["wallpaper"]["recent"]) == config.MAX_RECENT
    assert len(set(cfg["wallpaper"]["recent"])) == config.MAX_RECENT
    config.save(cfg)
    assert config.load()["wallpaper"]["recent"] == cfg["wallpaper"]["recent"]


def test_config_survives_corrupt_file(home):
    path = config.paths.config_file()
    path.parent.mkdir(parents=True)
    path.write_text("{not json")
    assert config.load()["wallpaper"]["fit"] == "fill"
    path.write_text('{"wallpaper": {"fit": "bogus", "recent": 5}}')
    cfg = config.load()
    assert cfg["wallpaper"]["fit"] == "fill" and cfg["wallpaper"]["recent"] == []
