"""Joining Wi-Fi through NetworkManager's library, the way nmcli does, without the password on a command line."""
import importlib
import sys
import types

import pytest
from conftest import ISO_SRC

ACTIVATED, DEACTIVATING, DEACTIVATED, ACTIVATING = "activated", "deactivating", "deactivated", "activating"
NEED_AUTH, CONFIG = "need-auth", "config"
PRIVACY, PSK, SAE, OWE, OWE_TM = 1, 0x100, 0x400, 0x800, 0x1000      # the kinds an access point offers
WPA2, WPA3, WEP, OPEN, ENHANCED_OPEN = (PRIVACY, 0, PSK), (PRIVACY, 0, SAE), (PRIVACY, 0, 0), (0, 0, 0), (0, 0, OWE)


class Error(Exception):
    """Stands in for GLib.Error."""


class Watched:
    """Something whose state the test moves on, as an active connection or a Wi-Fi device."""

    def __init__(self, state):
        self.state, self.handlers, self.disconnected = state, [], []
        self.disconnect = self.disconnected.append

    def get_state(self):
        return self.state

    def connect(self, signal, handler):
        self.handlers.append((signal, handler))
        return len(self.handlers)

    def move(self, state):
        self.state = state
        for _signal, handler in self.handlers:
            handler()


class AP:
    def __init__(self, name, strength, path, kind=WPA2):
        self.name, self.strength, self.path = name, strength, path
        self.flags, self.wpa, self.rsn = kind

    def get_ssid(self):
        return types.SimpleNamespace(get_data=self.name.encode) if self.name else None

    def get_strength(self):
        return self.strength

    def get_path(self):
        return self.path

    def get_flags(self):
        return self.flags

    def get_wpa_flags(self):
        return self.wpa

    def get_rsn_flags(self):
        return self.rsn

    def connection_valid(self, connection):
        return connection.ssid == self.name


WORLD = types.SimpleNamespace()     # what the fake NetworkManager has and was asked; set afresh by the fixture


class DeviceWifi(Watched):
    def __init__(self):
        super().__init__(CONFIG)

    def get_access_points(self):
        return WORLD.aps

    def get_available_connections(self):
        return WORLD.saved


class Client:
    @staticmethod
    def new(_cancellable):
        if WORLD.fail_client:
            raise Error("no NetworkManager")
        return Client()

    def get_devices(self):
        return [object(), WORLD.device]

    def add_and_activate_connection_async(self, connection, device, path, _cancel, callback, data):
        WORLD.asked.append(("add", connection, device, path))
        callback(self, "result", data)

    def activate_connection_async(self, connection, device, path, _cancel, callback, data):
        WORLD.asked.append(("use", connection, device, path))
        callback(self, "result", data)

    @staticmethod
    def add_and_activate_connection_finish(_result):
        if WORLD.fail_add:
            raise Error("refused")
        return WORLD.active

    activate_connection_finish = add_and_activate_connection_finish

    def deactivate_connection_async(self, active, *_rest):
        WORLD.asked.append(("stop", active))


class Made:
    """Made with new(), as libnm's objects are."""

    @classmethod
    def new(cls):
        return cls()


class Setting(Made):
    def __init__(self):
        self.values = {}

    def set_property(self, key, value):
        self.values[key] = value

    def set_wep_key(self, index, key):
        self.values[f"wep-key{index}"] = key


class Connection(Made):
    def __init__(self, ssid=""):
        self.ssid, self.settings = ssid, []
        self.add_setting = self.settings.append

    def get_setting_wireless_security(self):
        return self.settings[0] if self.settings else None

    def to_dbus(self, flags):
        return ("all settings", flags, dict(self.settings[0].values) if self.settings else {})

    def update2(self, settings, flags, _args, _cancel, callback, data):
        WORLD.asked.append(("update", self, settings, flags))
        callback(self, "result", data)

    def update2_finish(self, _result):
        if WORLD.fail_update:
            raise Error("not allowed")


def ssid_text(data):
    return data.decode()


@pytest.fixture
def nm(monkeypatch):
    """A fake NetworkManager with one Wi-Fi device; gives (module, world)."""
    WORLD.__dict__.update(aps=[], saved=[], fail_client=False, fail_add=False, fail_update=False, asked=[], timers=[],
                          removed=[], idle=[], active=Watched(ACTIVATING), device=DeviceWifi())
    fake_nm = types.SimpleNamespace(
        Client=Client, DeviceWifi=DeviceWifi, SimpleConnection=Connection, SettingWirelessSecurity=Setting,
        SETTING_WIRELESS_SECURITY_PSK="psk", SETTING_WIRELESS_SECURITY_WEP_KEY_TYPE="wep-key-type",
        WepKeyType=types.SimpleNamespace(KEY="key"), utils_ssid_to_utf8=ssid_text,
        ActiveConnectionState=types.SimpleNamespace(ACTIVATED=ACTIVATED, DEACTIVATING=DEACTIVATING,
                                                    DEACTIVATED=DEACTIVATED),
        DeviceState=types.SimpleNamespace(NEED_AUTH=NEED_AUTH),
        ConnectionSerializationFlags=types.SimpleNamespace(ALL="all"),
        SettingsUpdate2Flags=types.SimpleNamespace(BLOCK_AUTOCONNECT="block-autoconnect"),
        **{"80211ApFlags": types.SimpleNamespace(PRIVACY=PRIVACY),
           "80211ApSecurityFlags": types.SimpleNamespace(KEY_MGMT_PSK=PSK, KEY_MGMT_SAE=SAE, KEY_MGMT_OWE=OWE,
                                                         KEY_MGMT_OWE_TM=OWE_TM)})
    fake_glib = types.SimpleNamespace(Error=Error, idle_add=lambda f, *a: WORLD.idle.append(f(*a)),
                                      timeout_add_seconds=lambda s, f, *a: WORLD.timers.append((s, f, a)) or 7,
                                      source_remove=WORLD.removed.append)
    gi = types.ModuleType("gi")
    gi.require_version = lambda *_a: None
    repository = types.ModuleType("gi.repository")
    repository.NM, repository.GLib = fake_nm, fake_glib
    monkeypatch.setitem(sys.modules, "gi", gi)
    monkeypatch.setitem(sys.modules, "gi.repository", repository)
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.delitem(sys.modules, "wifi_join", raising=False)
    return importlib.import_module("wifi_join"), WORLD


def joined(module, world, ssid, password):
    told = []
    module.join(ssid, password, told.append)
    return told


def test_a_wpa_password_goes_to_networkmanager_in_the_connection_not_on_a_command_line(nm):
    module, world = nm
    world.aps = [AP("Cafe", 40, "/ap/1"), AP("Cafe", 80, "/ap/2"), AP("Home", 90, "/ap/3"), AP("", 99, "/ap/4")]
    told = joined(module, world, "Cafe", "hunter2")
    (kind, connection, _device, path), = world.asked
    setting, = connection.settings
    assert (kind, setting.values, path) == ("add", {"psk": "hunter2"}, "/ap/2")       # the strongest Cafe
    assert len(module.JOINING) == 1           # kept, so NetworkManager's news keeps coming
    world.active.move(ACTIVATED)
    assert told == [True]
    assert module.JOINING == [] and world.active.disconnected == [1] and world.device.handlers == []
    assert world.removed == [7]


@pytest.mark.parametrize(("kind", "values"), [
    (WPA3, {"psk": "pw"}), (WEP, {"wep-key0": "pw", "wep-key-type": "key"}), (OPEN, None), (ENHANCED_OPEN, None)])
def test_each_kind_of_network_gets_its_password_the_way_nmcli_gives_it(nm, kind, values):
    module, world = nm
    world.aps = [AP("Cafe", 40, "/ap/1", kind)]
    joined(module, world, "Cafe", "pw")
    connection = world.asked[0][1]
    assert (connection.settings[0].values if connection.settings else None) == values


def test_a_saved_profile_for_the_network_gets_the_new_password_and_is_used_instead_of_a_new_one(nm):
    module, world = nm
    saved = Connection("Cafe")
    world.aps, world.saved = [AP("Cafe", 40, "/ap/1")], [Connection("Home"), saved]
    joined(module, world, "Cafe", "hunter2")
    update, use = world.asked
    assert update == ("update", saved, ("all settings", "all", {"psk": "hunter2"}), "block-autoconnect")
    assert use[:2] == ("use", saved)


def test_a_saved_profile_for_an_open_network_is_used_as_it_is(nm):
    module, world = nm
    saved = Connection("Guest")
    world.aps, world.saved = [AP("Guest", 40, "/ap/1", OPEN)], [saved]
    told = joined(module, world, "Guest", "")
    assert [a[:2] for a in world.asked] == [("use", saved)]
    world.active.move(ACTIVATED)
    assert told == [True]


def test_a_saved_profile_that_can_t_be_changed_is_a_failure(nm):
    module, world = nm
    world.aps, world.saved, world.fail_update = [AP("Cafe", 40, "/ap/1")], [Connection("Cafe")], True
    assert joined(module, world, "Cafe", "pw") == [False]
    assert module.JOINING == []


def test_a_password_box_from_gnome_isn_t_read_as_a_failure(nm):
    module, world = nm
    world.aps = [AP("Cafe", 40, "/ap/1")]
    told = joined(module, world, "Cafe", "maybe wrong")
    world.device.move(NEED_AUTH)      # GNOME's own box asks; typing the right password there still connects
    assert told == []
    world.active.move(ACTIVATED)
    assert told == [True]


@pytest.mark.parametrize("end", [DEACTIVATED, DEACTIVATING])
def test_a_connection_that_goes_down_is_a_failure_told_once(nm, end):
    module, world = nm
    world.aps = [AP("Cafe", 40, "/ap/1")]
    told = joined(module, world, "Cafe", "pw")
    world.active.move(end)
    world.active.move(ACTIVATED)
    assert told == [False]


def test_a_connection_that_never_comes_up_is_stopped_after_the_wait(nm):
    module, world = nm
    world.aps = [AP("Cafe", 40, "/ap/1")]
    told = joined(module, world, "Cafe", "pw")
    (seconds, tick, args), = world.timers
    assert seconds == module.WAIT_SECONDS
    assert tick(*args) is False
    assert told == [False] and world.removed == []
    assert world.asked[-1] == ("stop", world.active)
    assert tick(*args) is False and told == [False]


def test_a_connection_already_up_is_told_at_once(nm):
    module, world = nm
    world.aps = [AP("Cafe", 40, "/ap/1")]
    world.active.state = ACTIVATED
    assert joined(module, world, "Cafe", "pw") == [True]


@pytest.mark.parametrize("problem", ["no NetworkManager", "network gone", "refused"])
def test_networkmanager_missing_a_network_gone_or_a_refusal_is_a_failure(nm, problem):
    module, world = nm
    world.aps = [] if problem == "network gone" else [AP("Cafe", 40, "/ap/1")]
    world.fail_client = problem == "no NetworkManager"
    world.fail_add = problem == "refused"
    assert joined(module, world, "Cafe", "pw") == [False]
    assert module.JOINING == []
