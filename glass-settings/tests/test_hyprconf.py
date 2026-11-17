"""Patching a real Lua Hyprland config, checked by actually running the Lua."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from lupa import LuaRuntime

from glass_settings import config, hyprconf

FIXTURES = Path(__file__).parent / "fixtures" / "hypr"
BIN = "/home/samuel/.local/bin/glass-settings"


def read(name):
    return (FIXTURES / name).read_text()


def run_lua(source: str, plugin: bool = False):
    """Execute Lua with a stubbed `hl` API; return (exec_cmd calls, window rules, handlers fired)."""
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(
        """
        HANDLERS, EXEC, RULES, BINDS = {}, {}, {}, {}
        function setup(plugin_on)
          hl = {
            on = function(ev, fn) HANDLERS[#HANDLERS + 1] = { ev = ev, fn = fn } end,
            exec_cmd = function(c) EXEC[#EXEC + 1] = c end,
            window_rule = function(t) RULES[#RULES + 1] = t end,
            layer_rule = function(t) end,
            bind = function(k, a) BINDS[#BINDS + 1] = k end,
            dsp = { exec_cmd = function(c) return c end },
            plugin = plugin_on and { hyprliquid = true } or {},
          }
        end
        function fire(ev) for _, h in ipairs(HANDLERS) do if h.ev == ev then h.fn() end end end
        """
    )
    lua.globals().setup(plugin)
    lua.execute(source)
    lua.globals().fire("hyprland.start")
    g = lua.globals()
    cmds = [g.EXEC[i] for i in range(1, len(g.EXEC) + 1)]
    rules = [g.RULES[i] for i in range(1, len(g.RULES) + 1)]
    return cmds, rules


# --- the real autostart.lua ---------------------------------------------------------------------------


def test_harness_sees_the_original_wallpaper_commands():
    cmds, _ = run_lua(read("autostart.lua"))
    assert any(c.startswith("mpvpaper -o") and " DP-1 " in c for c in cmds)
    assert "~/.config/hypr/scripts/wallpaper-pause.sh" in cmds
    assert "waybar" in cmds


def test_patch_autostart_replaces_only_the_wallpaper_block():
    before = read("autostart.lua")
    res = hyprconf.patch_autostart(before, BIN)
    assert res.ok and res.changed
    cmds_before, _ = run_lua(before)
    cmds_after, _ = run_lua(res.text)

    assert not any("mpvpaper" in c or "wallpaper-pause" in c for c in cmds_after)
    assert f"{BIN} --restore-wallpaper" in cmds_after
    # everything that wasn't the wallpaper still runs, in the same order
    untouched = [c for c in cmds_before if "mpvpaper" not in c and "wallpaper-pause" not in c]
    assert [c for c in cmds_after if "restore-wallpaper" not in c] == untouched
    # the old lines are still there as comments, so nothing is lost
    assert '-- gs-off: hl.on("hyprland.start", function()' in res.text
    assert '-- gs-off:     local video = "/home/samuel/Videos/winterforest.mp4"' in res.text


def test_migration_reads_the_old_block():
    res = hyprconf.patch_autostart(read("autostart.lua"), BIN)
    mig = res.migration
    assert mig.path == "/home/samuel/Videos/winterforest.mp4"
    assert mig.opts == "no-audio loop hwdec=auto"
    assert mig.hwdec is True
    assert mig.fit == "fit"          # same look as before: no panscan in the old options
    assert mig.pause is True         # the old block started wallpaper-pause.sh
    assert mig.other_paths == []


def test_autostart_round_trip_is_byte_identical():
    before = read("autostart.lua")
    patched = hyprconf.patch_autostart(before, BIN).text
    assert patched != before
    assert hyprconf.unpatch_autostart(patched).text == before


def test_autostart_patch_is_idempotent_and_updates_the_path():
    once = hyprconf.patch_autostart(read("autostart.lua"), BIN)
    again = hyprconf.patch_autostart(once.text, BIN)
    assert not again.changed and again.text == once.text
    moved = hyprconf.patch_autostart(once.text, "/opt/gs dir/glass-settings")
    assert moved.changed
    cmds, _ = run_lua(moved.text)
    assert "'/opt/gs dir/glass-settings' --restore-wallpaper" in cmds   # shell-quoted for sh -c
    assert hyprconf.unpatch_autostart(moved.text).text == read("autostart.lua")


def test_autostart_without_a_wallpaper_block_gets_one_appended():
    plain = 'hl.on("hyprland.start", function()\n    hl.exec_cmd("waybar")\nend)\n'
    res = hyprconf.patch_autostart(plain, BIN)
    assert res.ok and res.changed and res.migration is None
    cmds, _ = run_lua(res.text)
    assert cmds == ["waybar", f"{BIN} --restore-wallpaper"]
    assert hyprconf.unpatch_autostart(res.text).text == plain
    # a missing file is handled too
    assert hyprconf.patch_autostart("", BIN).text.startswith(hyprconf.BEGIN)


def test_unreadable_wallpaper_block_is_left_alone():
    weird = 'hl.on("hyprland.start", function()\n    hl.exec_cmd("mpvpaper DP-1 " .. pick_video())\nend)\n'
    res = hyprconf.patch_autostart(weird, BIN)
    assert not res.ok and not res.changed and res.text == weird
    assert "left unchanged" in res.message


def test_two_wallpaper_blocks_are_left_alone():
    two = read("autostart.lua") + '\nhl.on("hyprland.start", function()\n    hl.exec_cmd("swaybg -i /a.png")\nend)\n'
    res = hyprconf.patch_autostart(two, BIN)
    assert not res.ok and res.text == two


def test_migration_variants():
    m = hyprconf.extract_migration(
        ['hl.on("hyprland.start", function()', '    hl.exec_cmd("mpvpaper -o \\"no-audio loop panscan=1.0\\" DP-1 ~/Videos/a.webm")', "end)"]
    )
    assert m.path == os.path.expanduser("~/Videos/a.webm") and m.fit == "fill" and not m.hwdec and not m.pause
    m = hyprconf.extract_migration(['local opts = "no-audio loop no-keepaspect hwdec=auto"', 'x("/v/a.mp4")', 'y("/v/b.mp4")'])
    assert m.fit == "stretch" and m.hwdec and m.other_paths == ["/v/b.mp4"]
    assert hyprconf.extract_migration(["nothing here"]).path is None


# --- hyprland.lua and the reload script -----------------------------------------------------------------


def test_hyprland_lua_gets_one_require_after_the_others():
    before = read("hyprland.lua")
    assert not before.endswith("\n")  # the real file has no trailing newline
    res = hyprconf.patch_hyprland(before)
    assert res.changed
    lines = res.text.split("\n")
    assert lines[-1] == hyprconf.REQUIRE_LINE and lines[-2] == 'require("autostart")'
    assert not hyprconf.patch_hyprland(res.text).changed          # idempotent
    assert hyprconf.unpatch_hyprland(res.text).text == before     # exact undo
    # a user-written require (no marker) is never removed
    own = before + '\nrequire("glass_settings")'
    assert not hyprconf.patch_hyprland(own).changed
    assert hyprconf.unpatch_hyprland(own).text == own


def test_reload_script_now_calls_the_app():
    before = read("scripts/wallpaper-reload.sh")
    res = hyprconf.patch_reload_script(before, BIN)
    assert res.changed
    lines = res.text.split("\n")
    assert lines[0] == "#!/usr/bin/env bash"
    assert lines[2] == f"exec {BIN} --restore-wallpaper"
    assert "# gs-off: pkill mpvpaper" in res.text
    syntax = subprocess.run(["bash", "-n"], input=res.text, text=True, capture_output=True)
    assert syntax.returncode == 0, syntax.stderr
    assert hyprconf.unpatch_reload_script(res.text).text == before
    assert not hyprconf.patch_reload_script(res.text, BIN).changed
    assert not hyprconf.patch_reload_script("#!/bin/sh\necho hi\n", BIN).changed  # unrelated script untouched


# --- the generated rules file --------------------------------------------------------------------------


def test_rules_with_and_without_the_glass_plugin():
    src = hyprconf.rules_text(BIN)
    _, rules = run_lua(src, plugin=False)
    assert len(rules) == 1
    base = rules[0]
    assert base["float"] is True and base["center"] is True
    assert base["size"][1] == 1040 and base["size"][2] == 700
    assert base["match"]["class"] == "^dev\\.glass\\.Settings$"

    _, rules = run_lua(src, plugin=True)
    assert len(rules) == 2
    glass = rules[1]
    assert glass["match"]["class"] == base["match"]["class"]
    assert glass["hyprliquid:effect"] == "liquid_glass"
    assert glass["hyprliquid:rounding_lua"] == 24
    assert glass["hyprliquid:glass_dispersion"] is False
    assert glass["no_blur"] is True and glass["border_size"] == 0


def test_rules_class_matches_the_app_id():
    from glass_settings import APP_ID
    import re
    _, rules = run_lua(hyprconf.rules_text(BIN))
    assert re.search(rules[0]["match"]["class"], APP_ID)


def test_lua_quote():
    assert hyprconf.lua_quote('a"b\\c') == '"a\\"b\\\\c"'
    with pytest.raises(ValueError):
        hyprconf.lua_quote("a\nb")
    # and a quoted value survives a trip through Lua
    lua = LuaRuntime()
    assert lua.eval(hyprconf.lua_quote('/x y/"z"\\w')) == '/x y/"z"\\w'


# --- the whole thing ---------------------------------------------------------------------------------------


@pytest.fixture
def hypr_copy(tmp_path, home, monkeypatch):
    d = tmp_path / "hypr"
    shutil.copytree(FIXTURES, d)
    monkeypatch.setenv("GLASS_HYPR_DIR", str(d))
    return d


def snapshot(d: Path) -> dict:
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}


def test_setup_then_remove_restores_every_file(hypr_copy):
    before = snapshot(hypr_copy)
    rep = hyprconf.setup(hypr_copy, BIN)
    assert rep.ok, rep.warnings
    after = snapshot(hypr_copy)
    assert set(after) - set(before) == {"glass_settings.lua"}
    assert {k for k in before if before[k] != after[k]} == {"autostart.lua", "hyprland.lua", "scripts/wallpaper-reload.sh"}

    st = hyprconf.status(hypr_copy)
    assert st["found"] and st["autostart"] and st["rules"]

    # your current wallpaper was imported so nothing disappears at the next login
    wp = config.load()["wallpaper"]
    assert wp["path"] == "/home/samuel/Videos/winterforest.mp4" and wp["fit"] == "fit" and wp["pause_fullscreen"] is True
    assert wp["recent"] == ["/home/samuel/Videos/winterforest.mp4"]

    rep2 = hyprconf.setup(hypr_copy, BIN)       # second run: nothing left to do
    assert rep2.actions == [] and snapshot(hypr_copy) == after

    hyprconf.remove(hypr_copy)
    assert snapshot(hypr_copy) == before
    assert not hyprconf.status(hypr_copy)["autostart"]


def test_setup_keeps_an_existing_saved_wallpaper(hypr_copy):
    cfg = config.load()
    cfg["wallpaper"].update(path="/already/chosen.png", fit="stretch")
    config.save(cfg)
    hyprconf.setup(hypr_copy, BIN)
    wp = config.load()["wallpaper"]
    assert wp["path"] == "/already/chosen.png" and wp["fit"] == "stretch"


def test_dry_run_changes_nothing(hypr_copy):
    before = snapshot(hypr_copy)
    rep = hyprconf.setup(hypr_copy, BIN, dry_run=True)
    assert rep.actions and all(a.startswith("Would") for a in rep.actions)
    assert snapshot(hypr_copy) == before
    assert not config.paths.config_file().exists()


def test_setup_refuses_a_non_lua_config(tmp_path):
    rep = hyprconf.setup(tmp_path, BIN)
    assert not rep.ok and "Lua" in rep.warnings[0]
    assert list(tmp_path.iterdir()) == []


def test_setup_keeps_file_permissions(hypr_copy):
    script = hypr_copy / "scripts" / "wallpaper-reload.sh"
    script.chmod(0o755)   # don't depend on how the fixture was packaged
    hyprconf.setup(hypr_copy, BIN)
    assert os.access(script, os.X_OK)
    assert script.stat().st_mode & 0o777 == 0o755


# --- backups ---------------------------------------------------------------------------------------------


def test_backup_holds_the_originals_of_the_files_that_change(hypr_copy, tmp_path):
    before = snapshot(hypr_copy)
    backup = tmp_path / "state" / "backups" / "t1"
    rep = hyprconf.setup(hypr_copy, BIN, backup_dir=backup)
    assert rep.ok, rep.warnings
    assert snapshot(backup) == {k: before[k] for k in ("autostart.lua", "hyprland.lua", "scripts/wallpaper-reload.sh")}
    assert any(a.startswith("Did: back up ") and str(backup) in a for a in rep.actions)

    # putting the backup back is a complete undo, even without `remove()`
    for rel, data in snapshot(backup).items():
        (hypr_copy / rel).write_bytes(data)
    (hypr_copy / "glass_settings.lua").unlink()
    assert snapshot(hypr_copy) == before


def test_no_backup_folder_when_there_is_nothing_to_change(hypr_copy, tmp_path):
    hyprconf.setup(hypr_copy, BIN)
    again = tmp_path / "backups" / "t2"
    rep = hyprconf.setup(hypr_copy, BIN, backup_dir=again)
    assert rep.actions == [] and not again.exists()


def test_dry_run_with_a_backup_folder_writes_nothing(hypr_copy, tmp_path):
    before = snapshot(hypr_copy)
    backup = tmp_path / "backups" / "t3"
    rep = hyprconf.setup(hypr_copy, BIN, dry_run=True, backup_dir=backup)
    assert all(a.startswith("Would") for a in rep.actions)
    line = next(a for a in rep.actions if "back up" in a)
    assert all(name in line for name in ("hyprland.lua", "autostart.lua", "scripts/wallpaper-reload.sh"))
    assert not backup.exists() and snapshot(hypr_copy) == before


def test_a_backup_that_cannot_be_made_stops_before_the_file_is_edited(hypr_copy, tmp_path):
    before = snapshot(hypr_copy)
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    with pytest.raises(OSError):
        hyprconf.setup(hypr_copy, BIN, backup_dir=blocker / "sub")
    after = snapshot(hypr_copy)
    for name in ("hyprland.lua", "autostart.lua", "scripts/wallpaper-reload.sh"):
        assert after[name] == before[name]
    hyprconf.remove(hypr_copy)                 # whatever was written before the failure is still removable
    assert snapshot(hypr_copy) == before


def test_backup_follows_a_symlinked_config_file(hypr_copy, tmp_path):
    """Dotfile managers symlink ~/.config/hypr/*.lua into a repo: edit in place, back up the content."""
    repo = tmp_path / "repo"
    repo.mkdir()
    real = repo / "autostart.lua"
    real.write_bytes((hypr_copy / "autostart.lua").read_bytes())
    original = real.read_bytes()
    (hypr_copy / "autostart.lua").unlink()
    (hypr_copy / "autostart.lua").symlink_to(real)

    backup = tmp_path / "backups" / "t4"
    hyprconf.setup(hypr_copy, BIN, backup_dir=backup)
    assert (hypr_copy / "autostart.lua").is_symlink()          # still a link
    assert real.read_bytes() != original                      # the repo file was edited through it
    saved = backup / "autostart.lua"
    assert saved.read_bytes() == original and not saved.is_symlink()
    hyprconf.remove(hypr_copy)
    assert real.read_bytes() == original


@pytest.mark.skipif(not os.environ.get("GLASS_REAL_HYPR_DIR"), reason="set GLASS_REAL_HYPR_DIR to a checkout of your hypr config")
def test_against_the_real_checkout(tmp_path, home, monkeypatch):
    d = tmp_path / "hypr"
    shutil.copytree(os.environ["GLASS_REAL_HYPR_DIR"], d, ignore=shutil.ignore_patterns(".git"))
    monkeypatch.setenv("GLASS_HYPR_DIR", str(d))
    before = snapshot(d)
    rep = hyprconf.setup(d, BIN)
    assert rep.ok, rep.warnings
    for lua_file in ("autostart.lua", "glass_settings.lua"):
        run_lua((d / lua_file).read_text(), plugin=True)       # must at least execute cleanly
    hyprconf.remove(d)
    assert snapshot(d) == before
