"""Tests for Hyprland animation settings, Lua generation, presets, and Waybar edge sync."""

from glass_settings import animations, config, hyprconf, waybar


def test_coerce_clamps_and_rejects_bad_values():
    c = animations.coerce({
        "enabled": True,
        "curve": "snappy",
        "speed_scale": 9.9,
        "window_open": "slide",
        "window_close": "fade",
        "fullscreen_close": "popin",
        "floating_anim": "slide",
        "window_speed": 0.1,
        "window_move": False,
        "window_move_speed": 12.0,
        "focus_fade": True,
        "focus_speed": -3.0,
        "workspace_style": "slidevert",
        "workspace_speed": 4.25,
        "special_style": "off",
        "waybar_style": "popin",
        "layer_style": "slide",
        "layer_speed": 0.0,
        "bogus": "ignored",
    })
    assert c["curve"] == "snappy"
    assert c["speed_scale"] == 2.0
    assert c["window_open"] == "slide"
    assert c["window_close"] == "fade"
    assert c["fullscreen_close"] == "popin"
    assert c["floating_anim"] == "slide"
    assert c["window_speed"] == 1.0
    assert c["window_move"] is False
    assert c["window_move_speed"] == 8.0
    assert c["focus_speed"] == 1.0
    assert c["workspace_style"] == "slidevert"
    assert c["workspace_speed"] == 4.25
    assert c["special_style"] == "off"
    assert c["waybar_style"] == "popin"
    assert c["layer_style"] == "slide"
    assert c["layer_speed"] == 1.0
    assert "bogus" not in c

    bad = animations.coerce({
        "enabled": 1,
        "curve": "bouncy",
        "speed_scale": "fast",
        "window_open": "gnomed",
        "waybar_style": "explode",
    })
    assert bad == animations.DEFAULTS


def test_matching_preset_recognises_all_presets_and_custom():
    for key, preset in animations.PRESET_VALUES.items():
        assert animations.matching_preset({**animations.DEFAULTS, **preset}) == key
    custom = {**animations.DEFAULTS, "speed_scale": 1.15}
    assert animations.matching_preset(custom) is None


def test_lua_text_handles_reset_disabled_and_styles():
    assert "(nothing set)" in animations.lua_text(None)
    assert "(nothing set)" in animations.lua_text({})

    off_lua = animations.lua_text({**animations.DEFAULTS, "enabled": False})
    assert "enabled = false" in off_lua
    assert "hl.animation" not in off_lua

    top_lua = animations.lua_text(animations.DEFAULTS, waybar_position="top")
    assert 'name      = "waybar-animation-override"' in top_lua
    assert 'animation = "slide"' in top_lua
    assert 'leaf = "windowsMove", enabled = true' in top_lua
    assert 'leaf = "fadeSwitch", enabled = true' in top_lua
    assert 'leaf = "borderangle", enabled = false' in top_lua
    assert 'leaf = "fadeShadow", enabled = false' in top_lua
    assert 'name      = "anim-fullscreen-window-override"' in top_lua
    assert 'match     = { fullscreen = true }' in top_lua
    assert 'name      = "anim-floating-window-override"' in top_lua
    assert 'match     = { float = true, fullscreen = false }' in top_lua
    assert 'animation = "popin 90%"' in top_lua

    rule_off_lua = animations.lua_text({**animations.DEFAULTS, "fullscreen_close": "off", "floating_anim": "slide"})
    assert 'name    = "anim-fullscreen-window-override"' in rule_off_lua
    assert "no_anim = true" in rule_off_lua
    assert 'name      = "anim-floating-window-override"' in rule_off_lua

    bot_lua = animations.lua_text(animations.DEFAULTS, waybar_position="bottom")
    assert 'animation = "slide"' in bot_lua

    wb_off_lua = animations.lua_text({**animations.DEFAULTS, "waybar_style": "off"})
    assert "no_anim = true" in wb_off_lua

    # Pure fade window open/close disables geometric windowsIn/Out while keeping fadeIn/Out enabled
    fade_lua = animations.lua_text({**animations.DEFAULTS, "window_open": "fade", "window_close": "off"})
    assert 'leaf = "windowsIn", enabled = false' in fade_lua
    assert 'leaf = "fadeIn", enabled = true' in fade_lua
    assert 'leaf = "windowsOut", enabled = false' in fade_lua
    assert 'leaf = "fadeOut", enabled = false' in fade_lua

    # Layers off with Waybar still animated disables other overlays without killing Waybar's animation
    only_wb = animations.lua_text({**animations.DEFAULTS, "layer_style": "off", "waybar_style": "slide"}, waybar_position="top")
    assert 'leaf = "layers", enabled = true' in only_wb
    assert 'animation = "slide"' in only_wb
    assert 'gs-no-anim-launcher' in only_wb


def test_apply_reset_and_waybar_position_sync(home, monkeypatch):
    hdir = home / ".config" / "hypr"
    hdir.mkdir(parents=True)
    (hdir / "look.lua").write_text('pcall(require, "glass_animations")\n')
    monkeypatch.setenv("GLASS_HYPR_DIR", str(hdir))

    wdir = home / ".config" / "waybar"
    wdir.mkdir(parents=True)
    (wdir / "style.css").write_text("window#waybar { background: transparent; }\n")
    (wdir / "config.jsonc").write_text('{\n    "layer": "top",\n    "position": "top",\n    "height": 38,\n    "margin-top": 0,\n    "margin-left": 0,\n    "margin-right": 0,\n    "spacing": 6\n}\n')
    monkeypatch.setenv("GLASS_WAYBAR_DIR", str(wdir))

    assert animations.hooked()

    res = animations.apply({**animations.DEFAULTS, "curve": "snappy", "speed_scale": 0.8}, reload=False)
    assert res.ok
    lua = (hdir / "glass_animations.lua").read_text()
    assert 'bezier = "gs_snappy"' in lua
    assert 'animation = "slide"' in lua
    assert animations.saved()["curve"] == "snappy"

    wres = waybar.apply({**waybar.DEFAULTS, "position": "bottom"}, reload=False)
    assert wres.ok
    assert 'animation = "slide"' in (hdir / "glass_animations.lua").read_text()

    res2 = animations.apply(None, reload=False)
    assert res2.ok
    assert "(nothing set)" in (hdir / "glass_animations.lua").read_text()
    assert animations.saved() == {}
    assert config.load()["animations"] == {}


def test_hyprconf_wires_and_cleans_glass_animations():
    text = hyprconf.rules_text("/x/glass-settings")
    assert 'pcall(require, "glass_animations")' in text
