import sys
import types

import pytest
from panel_fakes import Widget, page_of, window

TOOLS = "/usr/bin/evenkeel-os-tools"


def page_module():
    """The webcam page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_webcam_page"]


def webcam_page(panel):
    """Webcam Control's section, made on the noting toolkit, with its Apps card."""
    shown = page_module().WebcamPage(window(panel))
    shown.card = Widget()
    return shown


def test_the_webcam_section_is_a_switch_that_starts_greyed_out_with_both_installs_hidden(panel):
    shown = webcam_page(panel)
    assert shown.group.kwargs == {}
    assert shown.group.told("add") == [(shown.switch,)]
    assert shown.switch.kwargs == {"title": "Webcam Control", "sensitive": False, "use_markup": False}
    assert shown.switch.told("add_suffix") == [(b,) for b in shown.installs]
    assert [(b.kwargs["label"], b.kwargs["visible"]) for b in shown.installs] == [
        ("Install Brave", False), ("Install Chrome", False)]
    assert shown.switch.handlers[0][:2] == ("notify::active", shown.on_switch)
    assert (shown.updating, shown.busy) == (False, False)


def test_each_install_button_runs_its_own_install_inside_the_window(panel):
    shown = webcam_page(panel)
    ran = []
    shown.window.run_tool = lambda title, argv: ran.append((title, argv))
    for b in shown.installs:
        _signal, handler, _extra = b.handlers[0]
        handler(b)
    assert ran == [("Webcam Control", [TOOLS, "install-brave"]), ("Webcam Control", [TOOLS, "install-chrome"])]


@pytest.mark.parametrize(("state", "browsers", "brave_shown"), [
    ("on", ["com.brave.Browser"], False), ("off", [], True), ("mixed", ["com.google.Chrome"], False)])
def test_the_switch_shows_what_is_read(panel, state, browsers, brave_shown):
    shown = webcam_page(panel)
    shown.window.admin_reply = lambda *args, **kwargs: pytest.fail("the helper was asked")
    assert shown.show(state, browsers) is False
    assert shown.switch.told("set_sensitive") == [(True,)]
    assert shown.switch.told("set_active") == [(state == "on",)]
    assert shown.switch.told("set_subtitle") == [(panel.panel_words.webcam_line(state, browsers),)]
    assert shown.card.told("set_subtitle") == shown.switch.told("set_subtitle")
    assert [b.told("set_visible") for b in shown.installs] == [[(brave_shown,)]] * 2
    assert shown.updating is False


def flips_when_set(switch):
    """A switch that, like GTK's, tells its handler at once when it's set to the other position."""
    _signal, handler, _extra = switch.handlers[0]
    position = [False]

    def set_active(on):
        if on != position[0]:
            position[0] = on
            handler(types.SimpleNamespace(get_active=lambda: on, set_sensitive=lambda _s: None), None)
    switch.set_active = set_active


def test_setting_the_switch_from_what_was_read_never_asks_the_helper(panel):
    shown = webcam_page(panel)
    asked = []
    shown.window.admin_reply = lambda args, text, after_any: asked.append(args)
    flips_when_set(shown.switch)
    shown.show("on", ["com.brave.Browser"])
    shown.show("off", ["com.brave.Browser"])
    assert asked == []
    shown.switch.set_active(True)        # the person flipping it: the helper is asked
    assert asked == [["webcam-control", "on"]]


def test_while_a_change_waits_for_its_password_what_is_read_is_not_shown(panel):
    shown = webcam_page(panel)
    shown.busy = True
    assert shown.show("off", []) is False
    assert shown.switch.told("set_active") == []


@pytest.mark.parametrize(("active", "argv", "done"), [
    (True, ["webcam-control", "on"], "Webcam Control is on. If Brave or Chrome is open, close it and open it again."),
    (False, ["webcam-control", "off"], "Webcam Control is off. Brave and Chrome take it out by themselves.")])
def test_flipping_the_switch_greys_it_out_and_asks_the_admin_helper_once(panel, active, argv, done):
    shown = page_of(page_module().WebcamPage, window(panel), updating=False, busy=False)
    asked = []
    shown.window.admin_reply = lambda args, text, after_any: asked.append((args, text, after_any))
    row = Widget()
    row.get_active = lambda: active
    shown.on_switch(row, None)
    ((args, text, finished),) = asked
    assert (args, text) == (argv, done)
    assert row.told("set_sensitive") == [(False,)]
    assert shown.busy is True
    finished()
    assert shown.busy is False


def test_the_switch_set_from_what_was_read_asks_nothing(panel):
    shown = page_of(page_module().WebcamPage, window(panel), updating=True)
    shown.window.admin_reply = lambda *args, **kwargs: pytest.fail("the helper was asked")
    shown.on_switch(types.SimpleNamespace(get_active=lambda: True), None)
