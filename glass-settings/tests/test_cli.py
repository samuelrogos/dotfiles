"""The command line, run the way the installer and Hyprland run it (a real subprocess)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from glass_settings import __version__

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "hypr"
BIN = "/home/samuel/.local/bin/glass-settings"


def cli(*args, env=None):
    full = {**os.environ, "PYTHONPATH": str(ROOT), **(env or {})}
    return subprocess.run([sys.executable, "-m", "glass_settings", *args], env=full, text=True, capture_output=True, timeout=60)


def snap(d: Path) -> dict:
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}


@pytest.fixture
def hypr(tmp_path, home, monkeypatch):
    import shutil

    d = tmp_path / "hypr"
    shutil.copytree(FIXTURES, d)
    monkeypatch.setenv("GLASS_HYPR_DIR", str(d))
    return d


def test_version():
    res = cli("--version")
    assert res.returncode == 0 and res.stdout.strip() == f"Glass Settings {__version__}"


def test_setup_dry_run_setup_remove(hypr, tmp_path):
    before = snap(hypr)
    backup = tmp_path / "backups" / "now"

    res = cli("--setup-hyprland", "--bin", BIN, "--dry-run", "--backup-dir", str(backup))
    assert res.returncode == 0, res.stderr
    assert "Would: write glass_settings.lua" in res.stdout and "Would: back up" in res.stdout
    assert snap(hypr) == before and not backup.exists()

    res = cli("--setup-hyprland", "--bin", BIN, "--backup-dir", str(backup))
    assert res.returncode == 0, res.stderr
    assert "Did: write glass_settings.lua" in res.stdout and "import your current wallpaper" in res.stdout
    assert (hypr / "glass_settings.lua").is_file() and (backup / "autostart.lua").is_file()

    res = cli("--setup-hyprland", "--bin", BIN)
    assert res.returncode == 0 and "nothing to do" in res.stdout

    res = cli("--remove-hyprland")
    assert res.returncode == 0, res.stderr
    assert snap(hypr) == before


def test_setup_without_any_launcher_is_a_usage_error(hypr, monkeypatch):
    monkeypatch.delenv("GLASS_SETTINGS_BIN", raising=False)
    res = cli("--setup-hyprland", env={"PATH": "/usr/bin:/bin"})
    assert res.returncode == 2 and "--bin" in res.stderr


def test_setup_in_a_folder_without_hyprland_lua_fails_politely(tmp_path, home, monkeypatch):
    monkeypatch.setenv("GLASS_HYPR_DIR", str(tmp_path / "empty"))
    (tmp_path / "empty").mkdir()
    res = cli("--setup-hyprland", "--bin", BIN)
    assert res.returncode == 1 and "Lua" in res.stdout and "Traceback" not in res.stderr


def test_an_unwritable_backup_location_is_reported_not_a_traceback(hypr, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    res = cli("--setup-hyprland", "--bin", BIN, "--backup-dir", str(blocker / "sub"))
    assert res.returncode == 1
    assert "couldn't update the Hyprland config" in res.stderr and "Traceback" not in res.stderr


def test_stop_watcher_with_none_running_is_fine(home):
    res = cli("--stop-watcher")
    assert res.returncode == 0 and res.stderr == ""
