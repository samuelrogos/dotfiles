"""The generated glass_overrides.lua: its Lua is run for real, and the values round-trip."""

import json
import os
import stat

import pytest
from lupa import LuaRuntime

from glass_settings import config, hypr, hyprconf, overrides, paths


def run_config(source: str) -> dict:
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute("CALLS = {}\nhl = { config = function(t) CALLS[#CALLS + 1] = t end }")
    lua.execute(source)

    def conv(v):
        if hasattr(v, "keys"):
            return {k: conv(v[k]) for k in v.keys()}
        return v

    return conv(lua.globals().CALLS[1]) if len(lua.globals().CALLS) else {}


@pytest.fixture
def hypr_home(home, monkeypatch):
    d = home / ".config" / "hypr"
    d.mkdir(parents=True)
    (d / "hyprland.lua").write_text('require("look")\n')
    monkeypatch.setenv("GLASS_HYPR_DIR", str(d))
    stub = home / "bin"
    stub.mkdir()
    log = home / "hyprctl.log"
    exe = stub / "hyprctl"
    exe.write_text(f'#!/bin/sh\necho "$@" >> {log}\nexit 0\n')
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{stub}{os.pathsep}{os.environ['PATH']}")
    return d, log


def test_lua_is_valid_and_nested():
    text = overrides.lua_text({"general:gaps_in": 7, "decoration:blur:enabled": False,
                               "decoration:active_opacity": 0.9, "input:follow_mouse": 2})
    cfg = run_config(text)
    assert cfg["general"]["gaps_in"] == 7
    assert cfg["decoration"]["blur"]["enabled"] is False
    assert cfg["decoration"]["active_opacity"] == pytest.approx(0.9)
    assert cfg["input"]["follow_mouse"] == 2


def test_empty_overrides_are_a_harmless_file():
    assert run_config(overrides.lua_text({})) == {}


def test_every_option_renders_to_runnable_lua():
    values = {k: overrides.coerce(o, o.default if o.default is not None else o.lo) for k, o in overrides.OPTIONS.items()}
    assert run_config(overrides.lua_text(values))


def test_coerce_clamps_and_rejects():
    o = overrides.OPTIONS
    assert overrides.coerce(o["general:gaps_in"], 999) == 40
    assert overrides.coerce(o["general:gaps_in"], 3.6) == 4
    assert overrides.coerce(o["decoration:active_opacity"], 0) == pytest.approx(0.3)
    assert overrides.coerce(o["input:follow_mouse"], "2") == 2
    with pytest.raises(ValueError):
        overrides.coerce(o["input:follow_mouse"], 9)
    with pytest.raises(ValueError):
        overrides.coerce(o["animations:enabled"], 1)
    with pytest.raises(ValueError):
        overrides.coerce(o["general:gaps_in"], "wide")


def test_apply_writes_file_saves_config_and_reloads(hypr_home):
    d, log = hypr_home
    res = overrides.apply({"general:gaps_in": 9, "bogus:key": 1})
    assert res.ok
    assert run_config((d / "glass_overrides.lua").read_text())["general"]["gaps_in"] == 9
    assert "bogus" not in (d / "glass_overrides.lua").read_text()
    assert overrides.saved() == {"general:gaps_in": 9}
    assert log.read_text().strip() == "reload"


def test_reset_removes_values(hypr_home):
    d, _ = hypr_home
    overrides.apply({"general:gaps_in": 9})
    overrides.apply({})
    assert overrides.saved() == {}
    assert run_config((d / "glass_overrides.lua").read_text()) == {}


def test_saved_ignores_corrupt_entries(home):
    cfg = config.load()
    cfg["hypr"] = {"general:gaps_in": "x", "nope": 1, "decoration:rounding": 12}
    config.save(cfg)
    assert overrides.saved() == {"decoration:rounding": 12}


def test_missing_hypr_dir_is_an_error_not_a_crash(home, monkeypatch):
    monkeypatch.setenv("GLASS_HYPR_DIR", str(home / "nope"))
    assert not overrides.apply({"general:gaps_in": 1}).ok


def test_rules_file_loads_overrides_last_and_safely():
    text = hyprconf.rules_text("/x/glass-settings")
    assert 'pcall(require, "glass_overrides")' in text


def test_parse_option_shapes():
    assert overrides.parse_option({"option": "a", "int": 5}) == 5
    assert overrides.parse_option({"float": 0.5}) == 0.5
    assert overrides.parse_option([]) is None


def test_parse_binds_names_modifiers():
    data = [{"modmask": 65, "key": "S", "dispatcher": "exec", "arg": "grim", "description": "shot"},
            {"modmask": 0, "key": "", "keycode": 12, "dispatcher": "x", "arg": ""},
            {"key": ""}, "junk"]
    b = hypr.parse_binds(data)
    assert [x.keys for x in b] == ["Super + Shift + S", "code:12"]
    assert b[0].action == "exec grim" and b[0].description == "shot"
