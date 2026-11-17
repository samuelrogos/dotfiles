import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An isolated HOME / XDG tree so tests never touch the real config."""
    for var in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "GLASS_HYPR_DIR", "HYPRLAND_INSTANCE_SIGNATURE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / ".cache"))
    run = tmp_path / "run"
    run.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    return tmp_path


@pytest.fixture(scope="session")
def fakewp_dir(tmp_path_factory):
    """A directory with `mpvpaper` and `swaybg` binaries that just wait for signals."""
    d = tmp_path_factory.mktemp("fakewp")
    exe = d / "mpvpaper"
    subprocess.run(["gcc", "-O1", "-o", str(exe), str(ROOT / "tests" / "fakebin" / "fakewp.c")], check=True)
    (d / "swaybg").write_bytes(exe.read_bytes())
    os.chmod(d / "swaybg", 0o755)
    return d


@pytest.fixture
def fake_path(monkeypatch, fakewp_dir):
    monkeypatch.setenv("PATH", f"{fakewp_dir}{os.pathsep}{os.environ['PATH']}")
    return fakewp_dir
