"""Tests for Waybar appearance settings, CSS generation, and config.jsonc patching."""

from glass_settings import config, waybar


def test_coerce_clamps_and_rejects_bad_values():
    c = waybar.coerce({
        "style": "pills",
        "position": "bottom",
        "height": 999,
        "radius": -5,
        "margin": 12.6,
        "spacing": 8,
        "font_size": 4,
        "opacity": 1.5,
        "padding": 10,
        "borders": True,
        "bogus": 42,
    })
    assert c["style"] == "pills"
    assert c["position"] == "bottom"
    assert c["height"] == 56
    assert c["radius"] == 0
    assert c["margin"] == 13
    assert c["font_size"] == 10
    assert c["opacity"] == 1.0
    assert c["borders"] is True
    assert "bogus" not in c

    bad = waybar.coerce({"style": "neon", "position": "left", "height": "tall", "borders": 1})
    assert bad == waybar.DEFAULTS


def test_css_text_covers_all_styles_and_reset():
    assert "(nothing set)" in waybar.css_text(None)
    assert "(nothing set)" in waybar.css_text({})
    for key, _label in waybar.STYLES:
        preset = {**waybar.DEFAULTS, "style": key, **waybar.STYLE_PRESETS[key]}
        css = waybar.css_text(preset)
        assert "window#waybar" in css
        assert "#workspaces" in css
        assert "#taskbar.empty" in css


def test_patch_config_jsonc_preserves_comments_and_updates_layout():
    src = (
        "// header comment\n"
        "{\n"
        '    "layer": "top",\n'
        '    "position": "top",\n'
        '    "height": 38,\n'
        '    "margin-top": 0,\n'
        '    "margin-left": 0,\n'
        '    "margin-right": 0,\n'
        '    "spacing": 6,\n'
        '    "modules-left": ["hyprland/workspaces"]\n'
        "}\n"
    )
    patched = waybar.patch_config_jsonc(src, {"style": "pills", "position": "bottom", "height": 42, "margin": 10, "spacing": 8})
    assert "// header comment" in patched
    assert '"position": "bottom"' in patched
    assert '"height": 42' in patched
    assert '"margin-top": 0' in patched
    assert '"margin-bottom": 10' in patched
    assert '"margin-left": 10' in patched
    assert '"margin-right": 10' in patched
    assert '"spacing": 8' in patched
    assert '"modules-left": ["hyprland/workspaces"]' in patched


def test_apply_and_reset_round_trip(home, monkeypatch):
    wdir = home / ".config" / "waybar"
    wdir.mkdir(parents=True)
    (wdir / "style.css").write_text("window#waybar { background: transparent; }\n")
    (wdir / "config.jsonc").write_text('{\n    "layer": "top",\n    "position": "top",\n    "height": 38,\n    "margin-top": 0,\n    "margin-left": 0,\n    "margin-right": 0,\n    "spacing": 6\n}\n')
    monkeypatch.setenv("GLASS_WAYBAR_DIR", str(wdir))

    res = waybar.apply({"style": "islands", "margin": 8, "radius": 16, "opacity": 0.55, "borders": True}, reload=False)
    assert res.ok
    assert waybar.hooked()
    assert waybar.IMPORT_LINE in (wdir / "style.css").read_text()
    assert ".modules-left" in (wdir / "glass-waybar.css").read_text()
    assert '"margin-top": 8' in (wdir / "config.jsonc").read_text()
    assert waybar.saved()["style"] == "islands"

    res2 = waybar.apply(None, reload=False)
    assert res2.ok
    assert "(nothing set)" in (wdir / "glass-waybar.css").read_text()
    assert '"margin-top": 0' in (wdir / "config.jsonc").read_text()
    assert waybar.saved() == {}
    assert config.load()["waybar"] == {}
