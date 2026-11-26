"""Tests for lock, screen-off, and idle sleep management."""

from __future__ import annotations

import os

from glass_settings import powerctl

SAMPLE_HYPRIDLE = """\
general {
    lock_cmd         = /home/samuel/.config/hypr/scripts/lock.sh
    before_sleep_cmd = loginctl lock-session
    after_sleep_cmd  = hyprctl dispatch 'hl.dsp.dpms("on")'
}

# 10 minutes idle: lock
listener {
    timeout    = 600
    on-timeout = loginctl lock-session
}

# Idle suspend (managed by Glass Settings)
# listener {
#     timeout    = 3600
#     on-timeout = systemctl suspend
# }
"""

SAMPLE_LOCK_SH = """\
#!/usr/bin/env bash
SCREEN_OFF_SECONDS=120
exec hyprlock
"""


def test_parse_and_patch_lock_and_sleep():
    assert powerctl.parse_hypridle(SAMPLE_HYPRIDLE) == (True, 600, False, 3600)
    patched = powerctl.patch_hypridle(
        SAMPLE_HYPRIDLE, lock_enabled=True, lock_timeout=300, sleep_enabled=True, sleep_timeout=1800
    )
    assert powerctl.parse_hypridle(patched) == (True, 300, True, 1800)
    disabled = powerctl.patch_hypridle(patched, lock_enabled=False, sleep_enabled=False)
    assert powerctl.parse_hypridle(disabled) == (False, 300, False, 1800)
    assert "# listener {\n#     timeout    = 300\n#     on-timeout = loginctl lock-session\n# }" in disabled
    assert "# listener {\n#     timeout    = 1800\n#     on-timeout = systemctl suspend\n# }" in disabled


def test_parse_and_patch_screen_off():
    assert powerctl.parse_screen_off(SAMPLE_LOCK_SH) == 120
    updated = powerctl.patch_screen_off(SAMPLE_LOCK_SH, 60)
    assert powerctl.parse_screen_off(updated) == 60
    never = powerctl.patch_screen_off(updated, 0)
    assert powerctl.parse_screen_off(never) == 0


def test_apply_writes_files_and_keeps_lock_executable(home, monkeypatch):
    d = home / ".config" / "hypr"
    (d / "scripts").mkdir(parents=True)
    (d / "hypridle.conf").write_text(SAMPLE_HYPRIDLE)
    lock_sh = d / "scripts" / "lock.sh"
    lock_sh.write_text(SAMPLE_LOCK_SH)
    lock_sh.chmod(0o755)
    monkeypatch.setenv("GLASS_HYPR_DIR", str(d))

    assert powerctl.status() == powerctl.PowerState(True, 600, 120, False, 3600, True)

    assert powerctl.apply_idle(lock_enabled=True, lock_timeout=900, sleep_enabled=True, sleep_timeout=1800, restart=False).ok
    assert powerctl.apply_screen_off(60).ok
    assert os.access(lock_sh, os.X_OK)
    assert powerctl.status() == powerctl.PowerState(True, 900, 60, True, 1800, True)
