"""The Wi-Fi list in the live welcome's test dialog: says how the computer is connected, and joins a network."""
import importlib
import sys
import types

import pytest
from conftest import ISO_SRC
from panel_fakes import fresh_modules, install_toolkit
from recorder import recording

CAFE = {"ssid": "Cafe", "signal": 80, "secured": True, "connected": False, "sign_in": False}
GUEST = {"ssid": "Guest", "signal": 40, "secured": False, "connected": False, "sign_in": False}


@pytest.fixture
def panel(monkeypatch):
    """A panel over a fake network list and Wi-Fi join; gives (panel, world)."""
    toolkit = install_toolkit(monkeypatch)
    rows = []
    toolkit.Adw.ActionRow = recording(toolkit.Adw.ActionRow, rows)
    toolkit.GLib.idle_add = lambda function, *args: function(*args)
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.setitem(sys.modules, "langtable", types.ModuleType("langtable"))
    world = types.SimpleNamespace(network=(False, [CAFE, GUEST]), joins=[], changed=[], rows=rows)
    with fresh_modules(["data", "i18n", "wifi_join", "wifi_panel"]):
        wifi_panel = importlib.import_module("wifi_panel")
        monkeypatch.setattr(wifi_panel.data, "network", lambda: world.network)
        monkeypatch.setattr(wifi_panel.wifi_join, "join", lambda *args: world.joins.append(list(args)))
        monkeypatch.setattr(wifi_panel.threading, "Thread", lambda target, **_kw: types.SimpleNamespace(
            start=target))
        made = wifi_panel.WifiPanel(lambda: world.changed.append(True))
        made.password.get_text = lambda: "hunter2"
        yield made, world


def status(panel):
    return panel.status.told("set_label")[-1][0]


def listed(world):
    return [(r.kwargs["title"], r.kwargs["subtitle"], r.kwargs["activatable"]) for r in world.rows]


def test_the_list_shows_each_network_and_asks_the_person_to_pick_theirs(panel):
    made, world = panel
    assert listed(world) == [("Cafe", "Needs a password. Signal 80%.", True),
                             ("Guest", "No password needed. Signal 40%.", True)]
    assert status(made) == "Click the name of your Wi-Fi network."
    assert world.changed and made.settled() and not made.decided()
    assert made.skip_button.told("set_visible")[-1] == (True,)


@pytest.mark.parametrize(("network", "words"), [
    ((False, [{**CAFE, "connected": True}, GUEST]), "Connected to Cafe."),
    ((True, [CAFE]), "Connected by cable. To test Wi-Fi too, click the name of your Wi-Fi network."),
    ((True, []), "Connected by cable. No Wi-Fi networks were found, so Wi-Fi won't be tested."),
    ((False, []), "Not connected, and no Wi-Fi networks were found, so Wi-Fi won't be tested.")])
def test_the_line_at_the_top_says_how_the_computer_is_connected(panel, network, words):
    made, world = panel
    world.network = network
    made.refresh()
    assert status(made) == words


def test_a_network_already_joined_is_marked_and_can_t_be_clicked(panel):
    made, world = panel
    world.network = (False, [{**CAFE, "connected": True}])
    world.rows.clear()
    made.refresh()
    assert listed(world) == [("Cafe", "Connected", False)]


def test_a_secured_network_asks_for_its_password_then_joins_with_it(panel):
    made, world = panel
    made.pick(0)
    assert status(made) == ("Type the password for Cafe in the box below. It's the same password your phone or other "
                            "computers use for this network. It's often printed on a sticker on your Wi-Fi router.")
    assert made.password.told("set_title") == [("Wi-Fi password for Cafe",)]
    assert made.password_box.told("set_visible")[-1] == (True,)
    assert world.joins == []
    made.join()
    assert world.joins[0][:2] == ["Cafe", "hunter2"]
    assert status(made) == "Connecting to Cafe..."


def test_an_open_network_joins_at_once_without_a_password(panel):
    made, world = panel
    made.pick(1)
    assert world.joins[0][:2] == ["Guest", ""]


def test_a_join_that_worked_looks_again_and_shows_the_network_as_connected(panel):
    made, world = panel
    made.pick(1)
    world.network = (False, [CAFE, {**GUEST, "connected": True}])
    assert not made.settled()
    world.joins[0][2](True)
    assert status(made) == "Connected to Guest."
    assert made.settled() and made.decided()
    assert made.skip_button.told("set_visible")[-1] == (False,)


def test_a_join_that_failed_says_so_and_goes_back_to_the_list(panel):
    made, world = panel
    made.pick(0)
    made.join()
    world.joins[0][2](False)
    assert status(made) == ("Couldn't connect to Cafe. The password may be wrong. Click the network to try again. "
                            "Click the name of your Wi-Fi network.")
    assert made.chosen is None
    assert made.password.told("set_text")[-1] == ("",)


def press(widget, signal="clicked", *args):
    (_name, handler, _args), = [h for h in widget.handlers if h[0] == signal]
    handler(widget, *args)


def test_back_enter_connect_refresh_and_clicking_a_row_do_what_they_say(panel):
    made, world = panel
    made.pick(0)
    press(made.back)
    assert made.chosen is None and world.joins == []
    made.pick(0)
    press(made.password, "entry-activated")
    press(made.list, "row-activated", types.SimpleNamespace(get_index=lambda: 1))   # waits while joining
    world.joins[0][2](False)
    made.pick(0)
    press(made.connect_button)
    assert [j[:2] for j in world.joins] == [["Cafe", "hunter2"]] * 2
    world.joins[1][2](False)
    press(made.list, "row-activated", types.SimpleNamespace(get_index=lambda: 1))
    assert world.joins[2][:2] == ["Guest", ""]
    world.joins[2][2](False)
    assert status(made).startswith("Couldn't connect to Guest. Click it to try again.")
    world.network = (True, [])
    press(made.refresh_button)
    assert status(made) == "Connected by cable. No Wi-Fi networks were found, so Wi-Fi won't be tested."


def test_a_work_or_school_network_and_the_one_already_joined_can_t_be_clicked(panel):
    made, world = panel
    world.network = (False, [{**CAFE, "sign_in": True}, {**GUEST, "connected": True}])
    world.rows.clear()
    made.refresh()
    assert listed(world)[0] == ("Cafe", "Needs a work or school sign-in. Join it from the menu at the top right of "
                                        "the screen.", False)
    made.pick(0)
    made.pick(1)
    assert world.joins == [] and made.chosen is None


def test_one_join_at_a_time_and_a_password_network_waits_for_its_password(panel):
    made, world = panel
    made.pick(0)
    made.password.get_text = lambda: ""
    made.join()
    assert world.joins == []
    made.password.get_text = lambda: "hunter2"
    made.join()
    made.join()
    assert len(world.joins) == 1
    assert made.refresh_button.told("set_sensitive")[-1] == (False,)


def test_the_panel_explains_why_to_connect_before_the_list(panel):
    made, _world = panel
    intro = made.told("append")[0][0].kwargs["label"]
    assert intro == ("Connecting lets the test check that Wi-Fi works by downloading a small test file. If you "
                     "install EvenKeelOS afterwards, this computer stays connected to this network. If you skip it, "
                     "Wi-Fi isn't tested and the rest of the test still runs.")


def test_skip_wifi_hides_the_list_says_so_and_can_be_undone(panel):
    made, world = panel
    press(made.skip_button)
    assert made.skipped and made.decided()
    assert status(made) == "You skipped Wi-Fi, so Wi-Fi won't be tested."
    assert made.scroll.told("set_visible")[-1] == (False,)
    assert made.unskip.told("set_visible")[-1] == (True,)
    made.refresh()                  # looking again keeps it skipped
    assert made.skipped and status(made).startswith("You skipped Wi-Fi")
    press(made.unskip)
    assert not made.skipped and not made.decided()
    assert status(made) == "Click the name of your Wi-Fi network."
    world.network = (False, [{**CAFE, "connected": True}])
    press(made.skip_button)
    made.refresh()                  # connected after all: no longer skipped
    assert not made.skipped and made.decided()


def test_with_no_wifi_networks_there_is_nothing_to_decide(panel):
    made, world = panel
    world.network = (False, [])
    made.refresh()
    assert made.decided()
    assert made.skip_button.told("set_visible")[-1] == (False,)


def test_skip_wifi_waits_while_a_join_runs_and_works_while_looking(panel):
    made, world = panel
    made.pick(1)                    # an open network joins at once
    assert made.skip_button.told("set_sensitive")[-1] == (False,)
    made.skip()
    assert not made.skipped
    world.joins[0][2](False)
    assert made.skip_button.told("set_sensitive")[-1] == (True,)
    made.looking = True
    made.skip()
    assert made.decided()           # skipping needn't wait for the list
