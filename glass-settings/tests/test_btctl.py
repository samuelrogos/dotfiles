from glass_settings import btctl, proc

SHOW = """Controller 00:1A:7D:DA:71:13 (public)
\tName: archbox
\tAlias: archbox
\tClass: 0x0000010c
\tPowered: yes
\tPowerState: on
\tDiscoverable: no
\tPairable: yes
\tUUID: Audio Source              (0000110a-0000-1000-8000-00805f9b34fb)
\tModalias: usb:v1D6Bp0246d0540
\tDiscovering: no
\tRoles: central
\tRoles: peripheral
Advertising Features:
\tActiveInstances: 0x00 (0)
"""

DEVICES = """Device AA:BB:CC:DD:EE:FF WH-1000XM4
Device 11:22:33:44:55:66 Keyboard K380
Device 77:88:99:AA:BB:CC 77-88-99-AA-BB-CC
Device DE:AD:BE:EF:00:01 Living Room Speaker
"""

PAIRED = "Device AA:BB:CC:DD:EE:FF WH-1000XM4\nDevice 11:22:33:44:55:66 Keyboard K380\n"
CONNECTED = "Device AA:BB:CC:DD:EE:FF WH-1000XM4\n"

INFO_HEADSET = """Device AA:BB:CC:DD:EE:FF (public)
\tName: WH-1000XM4
\tAlias: Sony Headphones
\tClass: 0x00240404
\tIcon: audio-headset
\tPaired: yes
\tBonded: yes
\tTrusted: yes
\tBlocked: no
\tConnected: yes
\tUUID: Audio Sink                (0000110b-0000-1000-8000-00805f9b34fb)
\tUUID: A/V Remote Control        (0000110e-0000-1000-8000-00805f9b34fb)
\tBattery Percentage: 0x64 (100)
"""

INFO_KEYBOARD = """Device 11:22:33:44:55:66 (random)
\tName: Keyboard K380
\tAlias: Keyboard K380
\tIcon: input-keyboard
\tPaired: yes
\tTrusted: yes
\tConnected: no
"""


def test_parse_show():
    info = btctl.parse_show(SHOW)
    assert info["controller"] == "00:1A:7D:DA:71:13"
    assert info["Powered"] == "yes" and info["Discovering"] == "no"
    assert info["Roles"] == "central"  # first occurrence wins
    assert btctl.parse_show("No default controller available\n") == {}


def test_parse_devices_strips_ansi_and_normalises_mac():
    raw = "\x1b[0;94m[NEW]\x1b[0m Device AA:BB:CC:DD:EE:FF X\nDevice aa:bb:cc:dd:ee:00 Lowercase\n"
    assert btctl.parse_devices(raw) == [("AA:BB:CC:DD:EE:00", "Lowercase")]
    assert len(btctl.parse_devices(DEVICES)) == 4


def test_parse_info_and_battery():
    info = btctl.parse_info(INFO_HEADSET)
    assert info["Alias"] == "Sony Headphones" and info["Icon"] == "audio-headset"
    assert btctl.parse_battery(info) == 100
    assert btctl.parse_battery({"Battery Percentage": "0x32"}) == 50
    assert btctl.parse_battery({}) is None


def test_glyph_choice():
    assert btctl.BtDevice("m", "n", icon="audio-headset").glyph == "headset"
    assert btctl.BtDevice("m", "n", icon="audio-headphones").glyph == "headphones"
    assert btctl.BtDevice("m", "n", icon="input-keyboard").glyph == "keyboard"
    assert btctl.BtDevice("m", "n", icon="phone").glyph == "device-mobile"
    assert btctl.BtDevice("m", "n", icon="").glyph == "bluetooth"


def _script(answers):
    calls = []

    def fake(argv, timeout=15, input=None):
        calls.append(list(argv))
        key = " ".join(argv[1:])
        for k, v in answers.items():
            if key == k:
                return v if isinstance(v, proc.Result) else proc.Result(0, v, "")
        return proc.Result(0, "", "")

    fake.calls = calls
    return fake


def test_fetch_state_splits_paired_and_nearby(monkeypatch):
    fake = _script(
        {
            "show": SHOW,
            "devices": DEVICES,
            "devices Paired": PAIRED,
            "devices Connected": CONNECTED,
            "info AA:BB:CC:DD:EE:FF": INFO_HEADSET,
            "info 11:22:33:44:55:66": INFO_KEYBOARD,
        }
    )
    monkeypatch.setattr(proc, "run", fake)
    st = btctl.fetch_state()
    assert st.ok and st.powered and not st.discovering
    assert [d.name for d in st.paired] == ["Sony Headphones", "Keyboard K380"]  # connected first
    assert st.paired[0].connected and st.paired[0].battery == 100 and st.paired[0].trusted
    assert not st.paired[1].connected
    # unnamed (address-as-name) device is hidden; the speaker is listed as nearby
    assert [d.name for d in st.nearby] == ["Living Room Speaker"]


def test_fetch_state_powered_off_skips_device_queries(monkeypatch):
    fake = _script({"show": SHOW.replace("Powered: yes", "Powered: no")})
    monkeypatch.setattr(proc, "run", fake)
    st = btctl.fetch_state()
    assert st.ok and not st.powered
    assert len(fake.calls) == 1


def test_fetch_state_no_adapter_and_missing_tool(monkeypatch):
    monkeypatch.setattr(proc, "run", _script({"show": proc.Result(1, "No default controller available\n", "")}))
    assert "No Bluetooth adapter" in btctl.fetch_state().error
    monkeypatch.setattr(proc, "run", _script({"show": proc.Result(127, "", "bluetoothctl: command not found")}))
    assert "bluez-utils" in btctl.fetch_state().error


def test_pair_registers_noinput_agent_then_trusts_and_connects(monkeypatch):
    fake = _script(
        {
            "--agent NoInputNoOutput --timeout 40 pair AA:BB:CC:DD:EE:FF": "Attempting to pair with AA:BB:CC:DD:EE:FF\nPairing successful\n",
            "--timeout 20 connect AA:BB:CC:DD:EE:FF": "Attempting to connect\nConnection successful\n",
        }
    )
    monkeypatch.setattr(proc, "run", fake)
    res = btctl.pair("AA:BB:CC:DD:EE:FF")
    assert res.ok
    assert [c[1:] for c in fake.calls][1:] == [["trust", "AA:BB:CC:DD:EE:FF"], ["--timeout", "20", "connect", "AA:BB:CC:DD:EE:FF"]]


def test_pair_failure_reports_reason(monkeypatch):
    fake = _script({"--agent NoInputNoOutput --timeout 40 pair X": proc.Result(1, "Failed to pair: org.bluez.Error.AuthenticationFailed\n", "")})
    monkeypatch.setattr(proc, "run", fake)
    res = btctl.pair("X")
    assert not res.ok
    assert "PIN" in btctl.friendly_error(res)
    assert not any("trust" in c for c in fake.calls)  # nothing more is attempted


def test_pair_retries_without_agent_flag_on_old_bluez(monkeypatch):
    calls = []

    def fake(argv, timeout=15, input=None):
        calls.append(list(argv))
        if "--agent" in argv:
            return proc.Result(1, "", "bluetoothctl: unrecognized option '--agent'\nUsage: ...")
        if "pair" in argv:
            return proc.Result(0, "Pairing successful\n", "")
        return proc.Result(0, "Connection successful\n", "")

    monkeypatch.setattr(proc, "run", fake)
    assert btctl.pair("X").ok
    assert ["bluetoothctl", "--timeout", "40", "pair", "X"] in calls


def test_already_paired_still_connects(monkeypatch):
    def fake(argv, timeout=15, input=None):
        if "pair" in argv:
            return proc.Result(1, "Failed to pair: org.bluez.Error.AlreadyExists\n", "")
        return proc.Result(0, "Connection successful\n", "")

    monkeypatch.setattr(proc, "run", fake)
    assert btctl.pair("X").ok


def test_set_power_unblocks_rfkill_and_retries(monkeypatch):
    seq = []

    def fake(argv, timeout=15, input=None):
        seq.append(argv[0])
        if argv[0] == "rfkill":
            return proc.Result(0, "", "")
        if seq.count("bluetoothctl") == 1:
            return proc.Result(1, "Failed to set power on: org.bluez.Error.Blocked\n", "")
        return proc.Result(0, "Changing power on succeeded\n", "")

    monkeypatch.setattr(proc, "run", fake)
    assert btctl.set_power(True).ok
    assert seq == ["bluetoothctl", "rfkill", "bluetoothctl"]


def test_judge_trusts_text_over_exit_code():
    ok = btctl._judge(proc.Result(0, "Failed to connect: org.bluez.Error.Failed\n", ""), "Connection successful")
    assert not ok.ok
    ok = btctl._judge(proc.Result(1, "Connection successful\n", ""), "Connection successful")
    assert ok.ok
