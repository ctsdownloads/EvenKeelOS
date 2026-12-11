import sys
import types

import evenkeel_os_network as net
import pytest
from panel_fakes import (
    STARTED_FLAGS,
    Program,
    Widget,
    choices_on,
    network,
    page_of,
    recorder,
    reply_window,
    window,
    words_of,
)

SECTIONS = 3        # the banner, Your networks, Also let in


def page_module():
    """The network page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_network_page"]


def show_network(panel, nets, default, services=None, let_in=None):
    """The Network page showing the network state, its cards as they are made."""
    banner = Widget()
    banner.title, banner.line = Widget(), Widget()
    shown = page_of(page_module().NetworkPage, window(panel, home=Widget()), banner=banner, fix=Widget(),
                    list=Widget(), let_in=Widget(), rows=[], switches={"ssh": Widget(), "ipp": Widget()})
    shown.save_place = recorder(calls := [], "save_place")
    shown.calls = calls
    shown.show(nets, default, services, let_in)
    return shown


def test_the_page_starts_checking_with_its_fix_button_hidden_and_both_switches_greyed_out(panel, monkeypatch):
    grids = []
    monkeypatch.setattr(page_module().tiles, "grid", lambda cards: grids.append(cards) or Widget())
    made = window(panel, narrowest_rows=[], go=recorder(opened := [], "go"))
    shown = page_module().NetworkPage(made)
    page = Widget()
    shown.fill(page)
    assert shown.banner.title.kwargs["label"] == "Checking the network…"
    assert shown.fix.kwargs["visible"] is False
    assert made.narrowest_rows == [shown.banner.words]
    assert [s.kwargs["sensitive"] for s in shown.switches.values()] == [False, False]
    assert list(shown.switches) == ["ssh", "ipp"]
    assert len(page.told("add")) == SECTIONS
    *switch_cards, ports = grids[-1]
    assert [card.name.kwargs["label"] for card in switch_cards] == ["Log in from another computer (SSH)",
                                                                    "Share my printer"]
    (_signal, pressed, _extra) = ports.press.handlers[0]
    pressed(ports.press)
    assert opened == [("go", ("ports",), {})]


def test_the_fix_button_sets_new_networks_to_a_public_place(panel):
    made = window(panel, admin_reply=recorder(calls := [], "admin_reply"))
    shown = page_module().NetworkPage(made)
    (_signal, clicked, _extra) = shown.fix.handlers[0]
    clicked(shown.fix)
    assert calls == [("admin_reply", (["firewall", "default"], "New networks are a Public place now."), {})]


def test_a_connected_home_network_is_shown_with_its_words_colour_and_card(panel):
    cafe = network("Cafe", zone=net.HOME)
    shown = show_network(panel, [cafe], net.PUBLIC, let_in=["entry"])
    assert shown.banner.title.told("set_label") == [("Cafe is your home network",)]
    assert shown.banner.line.told("set_label") == [(
        "Phones, file sharing and apps you run can reach this computer. System services stay closed unless switched "
        "on below.",)]
    assert shown.banner.told("colour") == [("ek-home",)]
    assert shown.fix.told("set_visible") == [(False,)]
    assert shown.list.told("remove_all") == [()]
    (card,) = shown.rows
    assert shown.list.told("append") == [(card,)]
    assert "ek-picked" in card.kwargs["css_classes"]        # the one connected now
    assert shown.let_in.told("show") == [(["entry"], net.HOME)]
    assert shown.window.home.told("show_network") == [(net.HOME, "Cafe")]
    assert shown.updating is False


def test_home_hears_of_no_network_when_none_is_connected(panel):
    shown = show_network(panel, [network("Away", zone=net.HOME, device="")], net.PUBLIC)
    assert shown.window.home.told("show_network") == [(None, "")]
    assert "ek-picked" not in shown.rows[0].kwargs["css_classes"]


def test_a_default_that_is_not_public_warns_and_shows_the_fix_button(panel):
    shown = show_network(panel, [network(zone=net.HOME)], net.HOME)
    assert shown.banner.told("colour") == [("ek-home", "ek-warn")]
    assert shown.fix.told("set_visible") == [(True,)]
    assert shown.banner.line.told("set_label") == [(
        "New networks on this computer aren't a Public place yet. Fix sets that.",)]


def test_a_firewall_that_does_not_answer_is_said_and_has_no_fix_button(panel):
    shown = show_network(panel, [], None)
    assert shown.banner.title.told("set_label") == [("The firewall isn't answering",)]
    assert shown.fix.told("set_visible") == [(False,)]
    assert shown.banner.told("colour") == [("ek-warn",)]
    assert shown.let_in.told("show") == [(None, None)]


def test_no_saved_network_gives_a_card_that_says_so(panel):
    shown = show_network(panel, [], net.PUBLIC)
    (card,) = shown.rows
    assert words_of(card) == ("No saved networks yet", "")
    assert shown.list.told("append") == [(card,)]


def test_a_password_network_gets_its_three_places_with_its_own_picked(panel):
    wired = network("Cable", kind=net.WIRED, device="eth0", zone=net.WORK)
    shown = show_network(panel, [wired], net.PUBLIC)
    (card,) = shown.rows
    assert words_of(card) == ("Cable", "Wired, connected now. Applies to every cable you plug in, not only this one")
    assert card.body.told("append")[0][0].kwargs["icon_name"] == "network-wired-symbolic"
    names, picked, buttons = choices_on(card)
    assert (names, picked) == (["Home", "Work", "Public place"], 1)
    assert [b.told("add_css_class") for b in buttons] == [[("ek-evenkeel-home",)], [("ek-evenkeel-work",)],
                                                          [("ek-evenkeel-public",)]]
    (_signal, toggled, _extra) = buttons[0].handlers[0]
    buttons[0].get_active = lambda: True
    toggled(buttons[0])
    assert shown.calls == [("save_place", (wired, net.HOME), {})]


def test_picking_a_place_while_showing_what_was_read_saves_nothing(panel):
    shown = show_network(panel, [network(zone=net.WORK)], net.PUBLIC)
    shown.updating = True
    shown.on_place(0, network())
    assert shown.calls == []


def test_a_zone_that_is_no_place_has_none_of_the_three_picked_and_says_its_name(panel):
    shown = show_network(panel, [network(zone="trusted")], net.PUBLIC)
    (card,) = shown.rows
    names, picked, _buttons = choices_on(card)
    assert (names, picked) == (["Home", "Work", "Public place"], None)
    assert words_of(card)[1] == "Wi-Fi, connected now. Other (trusted)"


def test_open_wifi_in_a_public_place_has_no_choice_and_no_button(panel):
    open_wifi = network("Open", secured=False, zone="")
    shown = show_network(panel, [open_wifi], net.PUBLIC)
    (card,) = shown.rows
    assert words_of(card) == ("Open", "Wi-Fi, connected now. Open Wi-Fi is always a Public place.")
    assert card.extra is None


def test_open_wifi_set_to_another_place_has_a_button_that_makes_it_public(panel):
    open_wifi = network("Open", secured=False, zone=net.HOME)
    shown = show_network(panel, [open_wifi], net.PUBLIC)
    (card,) = shown.rows
    assert words_of(card)[1] == (
        "Wi-Fi, connected now. Open Wi-Fi, but set to Home. Anyone can make a network with its name.")
    (button,) = [b for (b,) in card.extra.told("append")]
    assert button.kwargs["label"] == "Make it a Public place"
    (_signal, handler, _extra) = button.handlers[0]
    handler(button)
    assert shown.calls == [("save_place", (open_wifi, net.PUBLIC), {})]


@pytest.mark.parametrize(("done", "said"), [("now", "Cafe is Home now."),
                                            ("later", "Cafe is Home from the next time it connects."),
                                            (None, "Cafe didn't change. Try again.")])
def test_saving_a_place_happens_off_screen_then_says_how_it_went_and_reads_again(panel, monkeypatch, done, said):
    cafe = network("Cafe")
    made = window(panel)
    shown = page_of(page_module().NetworkPage, made)
    later, saved = [], []
    monkeypatch.setattr(page_module().GLib, "idle_add", lambda *args: later.append(args))
    monkeypatch.setattr(page_module().net, "set_place", lambda n, zone: saved.append((n, zone)) or done)
    monkeypatch.setattr(page_module().threading, "Thread", lambda target, daemon: types.SimpleNamespace(
        start=target))
    shown.save_place(cafe, net.HOME)
    assert saved == [(cafe, net.HOME)]
    assert later == [(made.toast, said), (made.refresh,)]


@pytest.mark.parametrize(("services", "sensitive", "ssh_on", "ipp_on"), [
    (None, False, False, False), (set(), True, False, False), ({"ssh"}, True, True, False),
    ({"ssh", "ipp"}, True, True, True)])
def test_the_firewall_switches_follow_the_services_that_run(panel, services, sensitive, ssh_on, ipp_on):
    shown = show_network(panel, [], net.PUBLIC, services)
    assert [(name, row.told("set_sensitive"), row.told("set_active")) for name, row in shown.switches.items()] == [
        ("ssh", [(sensitive,)], [(ssh_on,)]), ("ipp", [(sensitive,)], [(ipp_on,)])]


def switched(panel, monkeypatch, program, on):
    """The SSH switch on the Network page, turned on or off, with the helper answering as program does."""
    shown = reply_window(panel, monkeypatch, program)
    switch = Widget()
    switch.get_active = lambda: on
    page_of(page_module().NetworkPage, shown, updating=False).on_switch(switch, None, "ssh", "SSH")
    program.finish()
    return shown


@pytest.mark.parametrize(("on", "args", "done"), [(True, ["firewall", "ssh", "on"], "SSH: on."),
                                                  (False, ["firewall", "ssh", "off"], "SSH: off.")])
def test_a_firewall_switch_asks_the_helper_and_says_when_it_worked(panel, monkeypatch, on, args, done):
    program = Program()
    shown = switched(panel, monkeypatch, program, on)
    assert program.started == [(panel.ADMIN + args, STARTED_FLAGS)]
    assert shown.calls[0] == ("toast", (done,), {})


def test_a_firewall_switch_that_fails_shows_the_helpers_reason(panel, monkeypatch):
    shown = switched(panel, monkeypatch, Program(out="The firewall didn't reload.\n", rc=1), on=True)
    assert shown.calls[0] == ("toast", ("The firewall didn't reload.",), {})


def test_a_switch_set_from_what_was_read_asks_nothing(panel):
    shown = page_of(page_module().NetworkPage, window(panel), updating=True)
    shown.window.admin_reply = lambda *args: pytest.fail("the helper was asked")
    shown.on_switch(Widget(), None, "ssh", "SSH")
