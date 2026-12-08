import evenkeel_os_network as net
import evenkeel_os_panel_words as words
import evenkeel_os_sharing as sharing
import pytest
from panel_fakes import network

HOST = "laptop"
PUBLIC_INDEX = 2
OTHER_INDEX = 3
DEFAULT_ZONE_NOT_PUBLIC = "New networks on this computer aren't a Public place yet. Fix sets that."
HOME_LINE = ("Phones, file sharing and apps you run can reach this computer. System services stay closed unless "
             "switched on below.")
NOTHING_IN_LINE = "Nothing can reach this computer from the network. Finding printers still works."
USER = "pat"


def state(on=True, folders=(), passwords=()):
    return {"on": on, "folders": list(folders), "passwords": list(passwords)}


def shared_folder(owner=USER):
    return {"path": "/home/pat/Photos", "owner": owner, "mode": "ro", "name": "Photos"}


@pytest.fixture
def host(monkeypatch):
    monkeypatch.setattr(words.socket, "gethostname", lambda: HOST)


@pytest.mark.parametrize(("action", "page"), [
    ("layout", "look"), ("network", "network"), ("sharing", "sharing"), ("bootopts", "boot"), ("webcam", "webcam"),
    ("ports", "ports"), ("dark", "dark"), ("slides", "slides"), ("fonts", "fonts"), ("look", None), ("guide", None),
    ("guide-welcome", None), ("windows", None), ("zoom", None), ("codecs-remove", None),
    (["/usr/bin/evenkeel-os-tools", "setup"], None)])
def test_a_tool_opens_a_page_only_when_its_action_names_a_section(action, page):
    assert words.section_page(action) == page


@pytest.mark.parametrize(("zone", "phrase"), [
    (net.WORK, "a Work network"), (net.PUBLIC, "a Public place"), (net.HOME, "not a Home network"),
    ("trusted", "not a Home network")])
def test_a_place_is_said_as_a_phrase_for_a_sentence(zone, phrase):
    assert words.place_words(zone) == phrase


def test_shared_folders_cannot_start_when_the_samba_settings_were_replaced():
    assert words.sharing_banner(state(), [], False, True, []) == (
        "Shared folders can't start",
        f"{sharing.SMB_CONF} was changed on this computer. Put back the EvenKeelOS version to use Shared folders.",
        True)


def test_sharing_that_is_off_says_how_to_turn_it_on_and_needs_no_attention():
    assert words.sharing_banner(state(on=False), [], True, True, []) == (
        "Sharing is off",
        "Turn it on below, and computers on your Home network can open the folders you pick.", False)


@pytest.mark.parametrize(("nets", "line"), [
    ([network("Office", zone=net.WORK)], "Office is a Work network, so nothing is shared here."),
    ([network("Cafe", zone=net.PUBLIC)], "Cafe is a Public place, so nothing is shared here."),
    ([network("Cafe", zone="")], "Cafe is a Public place, so nothing is shared here."),
    ([network("Old", device=""), network("Office", zone=net.WORK)],
     "Office is a Work network, so nothing is shared here."),
    ([], "Not connected."), ([network("Old", device="", zone=net.HOME)], "Not connected.")])
def test_sharing_waits_when_no_connected_network_is_a_home_one(nets, line):
    assert words.sharing_banner(state(), nets, True, True, []) == (
        "Sharing waits for a Home network", f"{line} Sharing starts by itself on a Home network.", False)


@pytest.mark.parametrize("folders", [[], [shared_folder("someone")]])
def test_nothing_is_shared_until_a_folder_of_a_person_with_a_sharing_password_is_listed(folders):
    home = [network(zone=net.HOME)]
    assert words.sharing_banner(state(folders=folders, passwords=[USER]), home, True, True, home) == (
        "Nothing is shared yet", "Add a folder and set the sharing password below.", False)


def test_a_folder_whose_owner_has_no_sharing_password_does_not_count_as_shared():
    home = [network(zone=net.HOME)]
    assert words.sharing_banner(state(folders=[shared_folder()]), home, True, True, home)[0] == (
        "Nothing is shared yet")


def test_sharing_that_does_not_run_says_to_turn_it_off_and_on_and_needs_attention():
    home = [network(zone=net.HOME)]
    assert words.sharing_banner(state(folders=[shared_folder()], passwords=[USER]), home, True, False, home) == (
        "Sharing didn't start",
        "Turn sharing off and on again. If this stays, use Save problem details in Help.", True)


def find_line(host_name=HOST):
    return (f"Other computers find this one as {host_name}: in Files under Network on Linux, in Finder under "
            "Network on a Mac, and under Network in File Explorer on Windows.")


def test_sharing_that_runs_names_the_home_networks_and_how_to_find_this_computer(host):
    home = [network("Home Wi-Fi", zone=net.HOME), network("Flat", zone=net.HOME)]
    assert words.sharing_banner(state(folders=[shared_folder()], passwords=[USER]), home, True, True, home) == (
        "Sharing on Home Wi-Fi, Flat", find_line(), False)


def test_a_wired_home_network_adds_that_any_cable_is_shared_and_needs_attention(host):
    home = [network("Home Wi-Fi", zone=net.HOME), network("Cable", kind=net.WIRED, device="eth0", zone=net.HOME)]
    title, line, warn = words.sharing_banner(state(folders=[shared_folder()], passwords=[USER]), home, True, True,
                                             home)
    assert title == "Sharing on Home Wi-Fi, Cable"
    assert line == find_line() + " A wired network is set to Home, so this happens on any cable you plug in."
    assert warn is True


def test_the_firewall_not_answering_is_said_without_a_place(host):
    assert words.network_banner([], None) == words.NetworkBanner(
        "The firewall isn't answering",
        "Network safety can't check or change it right now. Restart the computer. If this stays, use Save problem "
        "details in Help.", ("ek-warn",), False, None)


def test_the_firewall_not_answering_still_colours_the_banner_by_the_connected_network():
    banner = words.network_banner([network(zone=net.HOME)], None)
    assert banner.title == "The firewall isn't answering"
    assert banner.colours == ("ek-home", "ek-warn")
    assert banner.can_fix is False
    assert banner.here == net.HOME


@pytest.mark.parametrize(("zone", "title", "line", "colours"), [
    (net.HOME, "Cafe is your home network", HOME_LINE, ("ek-home",)),
    (net.WORK, "Cafe is your work network",
     "Nothing can reach this computer from the network, and your folders aren't shared. Office shared drives and "
     "printers still work.", ()),
    (net.PUBLIC, "Cafe is a public place", NOTHING_IN_LINE, ("ek-public",)),
    ("trusted", "Cafe uses another firewall setting: trusted", "Pick Home, Work or Public place for it below.", ())])
def test_a_connected_network_is_named_by_its_place_when_new_networks_are_public(zone, title, line, colours):
    assert words.network_banner([network(zone=zone)], net.PUBLIC) == words.NetworkBanner(
        title, line, colours, False, zone)


def test_a_network_with_no_place_takes_the_default_one():
    banner = words.network_banner([network(zone="")], net.PUBLIC)
    assert (banner.title, banner.line, banner.colours, banner.here) == (
        "Cafe is a public place", NOTHING_IN_LINE, ("ek-public",), net.PUBLIC)


def test_a_default_that_is_not_public_warns_offers_the_fix_and_replaces_the_line():
    banner = words.network_banner([network(zone=net.HOME)], net.WORK)
    assert banner == words.NetworkBanner("Cafe is your home network", DEFAULT_ZONE_NOT_PUBLIC,
                                         ("ek-home", "ek-warn"), True, net.HOME)


def test_a_default_that_is_not_public_replaces_the_line_when_not_connected_too():
    assert words.network_banner([], net.HOME) == words.NetworkBanner(
        "Not connected", DEFAULT_ZONE_NOT_PUBLIC, ("ek-warn",), True, None)


def test_no_connected_network_says_the_next_one_starts_public():
    assert words.network_banner([network(device="")], net.PUBLIC) == words.NetworkBanner(
        "Not connected", "The next network you join starts as a Public place.", (), False, None)


def test_the_first_connected_network_speaks_for_the_banner():
    nets = [network("Old", device="", zone=net.WORK), network("Now", zone=net.HOME),
            network("Later", device="eth0", zone=net.WORK)]
    assert words.network_banner(nets, net.PUBLIC).title == "Now is your home network"


@pytest.mark.parametrize(("device", "line"), [("wlan0", "Wi-Fi, connected now"), ("", "Wi-Fi")])
def test_a_saved_network_is_described_by_its_kind_and_whether_it_is_connected(device, line):
    assert words.connection_line(network(device=device)) == line


def test_open_wifi_set_to_public_says_it_is_always_public():
    assert words.open_wifi_line(network(secured=False), net.PUBLIC) == (
        "Wi-Fi, connected now. Open Wi-Fi is always a Public place.")


@pytest.mark.parametrize(("zone", "place"), [(net.HOME, "Home"), (net.WORK, "Work"), ("trusted", "trusted")])
def test_open_wifi_set_to_another_place_says_so(zone, place):
    assert words.open_wifi_line(network(secured=False, device=""), zone) == (
        f"Wi-Fi. Open Wi-Fi, but set to {place}. Anyone can make a network with its name.")


def test_a_wired_network_says_it_applies_to_every_cable():
    assert words.place_line(network(kind=net.WIRED, device="eth0")) == (
        "Wired, connected now. Applies to every cable you plug in, not only this one")


def test_a_wifi_network_has_only_its_kind_and_connection_in_the_line():
    assert words.place_line(network(device="")) == "Wi-Fi"


@pytest.mark.parametrize(("zone", "picked"), [(net.HOME, 0), (net.WORK, 1), (net.PUBLIC, PUBLIC_INDEX)])
def test_a_place_the_system_knows_picks_its_own_entry(zone, picked):
    assert words.place_choices(zone) == (["Home", "Work", "Public place"], picked)


def test_a_zone_that_is_no_place_gets_an_entry_of_its_own_picked_last():
    assert words.place_choices("trusted") == (["Home", "Work", "Public place", "Other (trusted)"], OTHER_INDEX)


@pytest.mark.parametrize(("state", "browsers", "line"), [
    ("on", ["com.brave.Browser"], "On. It's in the browser's extensions menu, the puzzle piece."),
    ("off", ["com.google.Chrome"], "Off. Adds your camera's size, frame rate, light, color and framing to meetings "
                                   "in Brave and Chrome."),
    ("on", [], "On. Brave and Chrome from Flathub aren't installed, so there's nothing to show it in yet. "
                 "Chrome from Flathub is Google's own Chrome, put in its package by volunteers, not by Google."),
    ("off", [], "Off. Brave and Chrome from Flathub aren't installed, so there's nothing to show it in yet. "
                 "Chrome from Flathub is Google's own Chrome, put in its package by volunteers, not by Google."),
    ("mixed", [], "In one browser only, or its file was changed. Turn it on or off to set both.")])
def test_the_webcam_switch_says_if_it_is_on_and_when_neither_browser_is_there(state, browsers, line):
    assert words.webcam_line(state, browsers) == line
