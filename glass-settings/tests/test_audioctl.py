import json

from glass_settings import audioctl, proc


def _vol(*percents):
    chans = ["front-left", "front-right"]
    return {c: {"value": round(p / 100 * 65536), "value_percent": f"{p}%", "db": "0 dB"} for c, p in zip(chans, percents)}


SINKS = json.dumps(
    [
        {
            "index": 52, "state": "RUNNING", "name": "alsa_output.pci-0000_00_1f.3.analog-stereo",
            "description": "Built-in Audio Analog Stereo", "mute": False, "volume": _vol(75, 75),
            "active_port": "analog-output-speaker", "properties": {"device.form_factor": "internal"},
        },
        {
            "index": 53, "state": "SUSPENDED", "name": "alsa_output.pci-0000_01_00.1.hdmi-stereo",
            "description": "GA102 High Definition Audio Controller Digital Stereo (HDMI)", "mute": True, "volume": _vol(100, 100),
            "active_port": "hdmi-output-0", "properties": {},
        },
        {
            "index": 60, "state": "RUNNING", "name": "easyeffects_sink", "description": "Easy Effects Sink",
            "mute": False, "volume": _vol(40, 60), "active_port": None, "properties": {},
        },
        {
            "index": 61, "name": "bluez_output.AA_BB_CC_DD_EE_FF.1", "description": "WH-1000XM4",
            "mute": False, "volume": {}, "properties": {"device.icon_name": "audio-headset-bluetooth"},
        },
        {
            "index": 62, "name": "bluez_output.11_22_33_44_55_66.1", "description": "Bluetooth Speaker",
            "mute": False, "volume": _vol(30, 30), "properties": {},
        },
    ]
)

SOURCES = json.dumps(
    [
        {"index": 1, "name": "alsa_output.pci-0000_00_1f.3.analog-stereo.monitor", "description": "Monitor of Built-in Audio",
         "mute": False, "volume": _vol(100, 100), "monitor_of_sink": 52, "properties": {"device.class": "monitor"}},
        {"index": 2, "name": "alsa_input.usb-Blue_Yeti-00.analog-stereo", "description": "Yeti Stereo Microphone",
         "mute": True, "volume": _vol(55, 55), "monitor_of_sink": None, "properties": {}},
        {"index": 3, "name": "easyeffects_source", "description": "Easy Effects Source",
         "mute": False, "volume": _vol(100, 100), "monitor_of_sink": None, "properties": {}},
    ]
)


def test_volume_percent_averages_channels():
    assert audioctl.volume_percent(_vol(40, 60)) == 50
    assert audioctl.volume_percent(_vol(100, 100)) == 100
    assert audioctl.volume_percent({}) is None
    assert audioctl.volume_percent(None) is None


def test_parse_sinks():
    devs = audioctl.parse_devices(SINKS, "sink", "easyeffects_sink")
    by_name = {d.name: d for d in devs}
    assert len(devs) == 5
    assert by_name["easyeffects_sink"].default and not by_name["alsa_output.pci-0000_00_1f.3.analog-stereo"].default
    assert by_name["alsa_output.pci-0000_00_1f.3.analog-stereo"].volume == 75
    assert by_name["alsa_output.pci-0000_01_00.1.hdmi-stereo"].mute
    assert by_name["alsa_output.pci-0000_01_00.1.hdmi-stereo"].icon == "monitor"
    assert by_name["easyeffects_sink"].icon == "sliders-horizontal"
    assert by_name["bluez_output.AA_BB_CC_DD_EE_FF.1"].icon == "headset"       # the device says "headset"
    assert by_name["bluez_output.11_22_33_44_55_66.1"].icon == "headphones"    # unknown bluetooth sink
    assert by_name["bluez_output.AA_BB_CC_DD_EE_FF.1"].volume is None  # no volume control
    assert by_name["alsa_output.pci-0000_00_1f.3.analog-stereo"].icon == "speaker-high"


def test_sources_hide_monitors():
    devs = audioctl.parse_devices(SOURCES, "source", "alsa_input.usb-Blue_Yeti-00.analog-stereo")
    assert [d.name for d in devs] == ["alsa_input.usb-Blue_Yeti-00.analog-stereo", "easyeffects_source"]
    assert devs[0].default and devs[0].mute and devs[0].volume == 55
    assert all(d.icon == "microphone" for d in devs)


def test_parse_garbage_is_empty():
    assert audioctl.parse_devices("not json", "sink", "") == []
    assert audioctl.parse_devices("{}", "sink", "") == []


def test_fetch_state(monkeypatch):
    def fake(argv, timeout=15, input=None):
        j = " ".join(argv)
        if "list sinks" in j:
            return proc.Result(0, SINKS, "")
        if "list sources" in j:
            return proc.Result(0, SOURCES, "")
        if "get-default-sink" in j:
            return proc.Result(0, "easyeffects_sink\n", "")
        if "get-default-source" in j:
            return proc.Result(0, "easyeffects_source\n", "")
        return proc.Result(1, "", "?")

    monkeypatch.setattr(proc, "run", fake)
    st = audioctl.fetch_state()
    assert st.ok and len(st.sinks) == 5 and len(st.sources) == 2
    assert [d.name for d in st.sinks if d.default] == ["easyeffects_sink"]


def test_fetch_state_errors(monkeypatch):
    monkeypatch.setattr(proc, "run", lambda *a, **k: proc.Result(127, "", "pactl: command not found"))
    assert "libpulse" in audioctl.fetch_state().error
    monkeypatch.setattr(proc, "run", lambda *a, **k: proc.Result(1, "", "Connection failure: Connection refused"))
    assert "audio server" in audioctl.fetch_state().error


def test_setters_build_the_right_commands(monkeypatch):
    calls = []
    monkeypatch.setattr(proc, "run", lambda argv, **k: calls.append(list(argv)) or proc.Result(0, "", ""))
    audioctl.set_volume("sink", "x", 63)
    audioctl.set_volume("source", "m", 250)   # clamped
    audioctl.set_volume("sink", "x", -5)      # clamped
    audioctl.set_mute("sink", "x", True)
    audioctl.set_mute("source", "m", None)
    audioctl.set_default("sink", "x")
    assert calls == [
        ["pactl", "set-sink-volume", "x", "63%"],
        ["pactl", "set-source-volume", "m", "100%"],
        ["pactl", "set-sink-volume", "x", "0%"],
        ["pactl", "set-sink-mute", "x", "1"],
        ["pactl", "set-source-mute", "m", "toggle"],
        ["pactl", "set-default-sink", "x"],
    ]
