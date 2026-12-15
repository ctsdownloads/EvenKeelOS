"""The installer's list of networks: a cable, and each Wi-Fi network with whether this computer is on it."""
import sys
import types
from pathlib import Path

import pytest
from conftest import ISO_SRC

sys.path.insert(0, str(Path(ISO_SRC) / "evenkeel-os-installer"))
sys.modules.setdefault("langtable", types.ModuleType("langtable"))     # only the language screens use it
import data  # noqa: E402  # after the path above


def test_each_wifi_network_says_its_signal_password_and_whether_this_computer_is_on_it(monkeypatch):
    answers = {("-f", "TYPE,STATE", "device"): ["ethernet:unavailable", "wifi:connected"],
               ("-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list"): [
                   " :Guest:40:", " :Cafe:80:WPA2", "*:Cafe:60:WPA2", " ::90:WPA2", " :Old\\:Net:20:--",
                   " :Library:30:OWE", " :Office:70:WPA2 802.1X", " :Station:10:OWE-TM"]}
    monkeypatch.setattr(data.net, "nmcli", lambda *args: answers[args])
    wired, wifi = data.network()
    assert wired is False
    assert [(w["ssid"], w["signal"], w["secured"], w["connected"], w["sign_in"]) for w in wifi] == [
        ("Cafe", 80, True, True, False),          # on the weaker of its two access points, still connected
        ("Office", 70, True, False, True),
        ("Guest", 40, False, False, False),
        ("Library", 30, False, False, False),     # Enhanced Open: no password
        ("Old:Net", 20, False, False, False),
        ("Station", 10, False, False, False)]     # Enhanced Open's transition kind: no password either


@pytest.mark.parametrize(("wifi", "words"), [
    ({"connected": True}, "Connected"),
    ({"connected": False, "sign_in": True}, "Needs a work or school sign-in. Join it from the menu at the top right "
                                            "of the screen."),
    ({"connected": False, "sign_in": False, "secured": True, "signal": 80}, "Needs a password. Signal 80%."),
    ({"connected": False, "sign_in": False, "secured": False, "signal": 40}, "No password needed. Signal 40%.")])
def test_each_network_s_line_says_what_joining_it_needs(wifi, words):
    assert data.wifi_about(wifi) == words


def test_a_connected_cable_is_found_and_nothing_from_nmcli_is_no_networks(monkeypatch):
    answers = {("-f", "TYPE,STATE", "device"): ["ethernet:connected"]}
    monkeypatch.setattr(data.net, "nmcli", lambda *args: answers.get(args))
    assert data.network() == (True, [])
