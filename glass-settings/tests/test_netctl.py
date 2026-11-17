from glass_settings import netctl, proc

WIFI_LIST = (
    "*:HomeNet:82:WPA2\n"
    " :Neighbor 5G:61:WPA2\n"
    " :Cafe\\: Free WiFi:44:--\n"
    " :HomeNet:55:WPA2\n"
    " ::30:WPA2\n"
    " :Corp:70:WPA2 802.1X\n"
    " :Back\\\\slash:20:WPA3\n"
    " :Weird:abc:WPA2\n"
)

DEVICES = (
    "wlan0:wifi:connected:HomeNet\n"
    "enp5s0:ethernet:unavailable:\n"
    "p2p-dev-wlan0:wifi-p2p:disconnected:\n"
    "lo:loopback:connected (externally):lo\n"
)

SAVED_OLD = "HomeNet:802-11-wireless\nWired connection 1:802-3-ethernet\nCafe\\: Free WiFi:802-11-wireless\nlo:loopback\n"
SAVED_NEW = "HomeNet:wifi\nWired connection 1:ethernet\n"


def test_split_terse_unescapes():
    assert netctl.split_terse("a:b:c") == ["a", "b", "c"]
    assert netctl.split_terse("AA\\:BB\\:CC:x") == ["AA:BB:CC", "x"]
    assert netctl.split_terse("back\\\\slash:x") == ["back\\slash", "x"]
    assert netctl.split_terse("::") == ["", "", ""]
    assert netctl.split_terse("") == [""]


def test_parse_wifi_list():
    aps = {a.ssid: a for a in netctl.parse_wifi_list(WIFI_LIST)}
    assert set(aps) == {"HomeNet", "Neighbor 5G", "Cafe: Free WiFi", "Corp", "Back\\slash", "Weird"}
    home = aps["HomeNet"]
    assert home.signal == 82 and home.in_use and home.secured and not home.enterprise  # strongest AP wins
    assert not aps["Cafe: Free WiFi"].secured
    assert aps["Corp"].enterprise
    assert aps["Weird"].signal == 0
    assert not aps["Neighbor 5G"].in_use


def test_signal_icons():
    ap = netctl.AccessPoint
    assert ap("a", 90).icon == "wifi-high"
    assert ap("a", 67).icon == "wifi-high"
    assert ap("a", 50).icon == "wifi-medium"
    assert ap("a", 30).icon == "wifi-low"
    assert ap("a", 5).icon == "wifi-none"


def test_parse_devices_and_saved():
    devs = netctl.parse_devices(DEVICES)
    wifi = [d for d in devs if d.type in netctl.WIFI_TYPES]
    assert [d.name for d in wifi] == ["wlan0"]  # not the p2p device
    assert netctl.parse_saved(SAVED_OLD) == {"HomeNet", "Cafe: Free WiFi"}
    assert netctl.parse_saved(SAVED_NEW) == {"HomeNet"}


class Script:
    """Replaces proc.run with canned answers keyed by a command fragment."""

    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def __call__(self, argv, timeout=15, input=None):
        self.calls.append(list(argv))
        joined = " ".join(argv)
        for key, res in self.answers.items():
            if key in joined:
                return res if isinstance(res, proc.Result) else proc.Result(0, res, "")
        return proc.Result(0, "", "")


def test_fetch_state_happy_path(monkeypatch):
    script = Script(
        {
            "device status": DEVICES,
            "radio wifi": "enabled\n",
            "device wifi list": WIFI_LIST,
            "connection show": SAVED_OLD,
        }
    )
    monkeypatch.setattr(proc, "run", script)
    st = netctl.fetch_state()
    assert st.ok and st.radio and st.device == "wlan0"
    assert st.active.ssid == "HomeNet"
    assert "HomeNet" in st.saved
    # a plain refresh must not trigger a rescan
    assert not any(c[-3:] == ["device", "wifi", "rescan"] for c in script.calls)
    assert any(c[-2:] == ["--rescan", "no"] for c in script.calls)


def test_fetch_state_radio_off(monkeypatch):
    monkeypatch.setattr(proc, "run", Script({"device status": DEVICES, "radio wifi": "disabled\n"}))
    st = netctl.fetch_state()
    assert st.ok and not st.radio and st.aps == []


def test_fetch_state_errors(monkeypatch):
    monkeypatch.setattr(proc, "run", Script({"device status": proc.Result(127, "", "nmcli: command not found")}))
    assert "networkmanager" in netctl.fetch_state().error.lower()
    monkeypatch.setattr(proc, "run", Script({"device status": proc.Result(8, "", "Error: NetworkManager is not running.")}))
    assert "not running" in netctl.fetch_state().error
    monkeypatch.setattr(proc, "run", Script({"device status": "enp5s0:ethernet:connected:Wired\n"}))
    assert "No Wi-Fi adapter" in netctl.fetch_state().error


def test_connect_uses_saved_profile_without_password(monkeypatch):
    script = Script({})
    monkeypatch.setattr(proc, "run", script)
    netctl.connect("HomeNet", None, saved={"HomeNet"})
    assert script.calls[0][-4:] == ["connection", "up", "id", "HomeNet"]


def test_connect_new_network_passes_password_as_argument(monkeypatch):
    script = Script({})
    monkeypatch.setattr(proc, "run", script)
    netctl.connect("Cafe", "p@ss word", saved=set())
    assert script.calls[0][-3:] == ["Cafe", "password", "p@ss word"]  # argv, never a shell string


def test_failed_new_connection_is_cleaned_up(monkeypatch):
    script = Script({"device wifi connect": proc.Result(4, "", "Error: Connection activation failed: (7) Secrets were required, but not provided.")})
    monkeypatch.setattr(proc, "run", script)
    res = netctl.connect("Cafe", "wrong", saved=set())
    assert not res.ok
    assert script.calls[-1][-4:] == ["connection", "delete", "id", "Cafe"]


def test_failed_saved_connection_is_kept(monkeypatch):
    script = Script({"connection up": proc.Result(4, "", "Error: Connection activation failed")})
    monkeypatch.setattr(proc, "run", script)
    netctl.connect("HomeNet", None, saved={"HomeNet"})
    assert not any("delete" in c for c in script.calls)


def test_friendly_errors():
    assert "Wrong password" in netctl.friendly_error("Error: Connection activation failed: (7) Secrets were required, but not provided.")
    assert "not found" in netctl.friendly_error("Error: No network with SSID 'x' found.")
    assert netctl.friendly_error("Error: Something odd happened.\nmore") == "Something odd happened."
