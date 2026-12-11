import sys
import types

import evenkeel_os_network as net
import pytest
from panel_fakes import ToolkitError, Widget, choices_on, network, page_of, recorder, window

SECTIONS = 3        # the banner, Sharing, Folders


def page_module():
    """The sharing page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_sharing_page"]


def sharing_window(panel, folders, passwords=("root",), nets=()):
    """Shared folders showing these folders, its helper calls noted."""
    banner = Widget()
    banner.title, banner.line = Widget(), Widget()
    calls = []
    made = window(panel, home=Widget(), admin_reply=recorder(calls, "admin_reply"))
    shown = page_of(page_module().SharingPage, made, rows=[], banner=banner, **{name: Widget() for name in (
        "switch", "tile", "password", "password_button", "list")})
    shown.ask_password = recorder(calls, "ask_password")
    shown.calls = calls
    shown.show({"on": True, "passwords": dict.fromkeys(passwords, "x"), "folders": folders}, list(nets), True, True)
    return shown


def test_the_page_starts_checking_with_its_switch_greyed_out_and_three_sections(panel, monkeypatch):
    monkeypatch.setattr(page_module().sharing, "load", lambda: {"loaded": True})
    shown = page_module().SharingPage(window(panel))
    page = Widget()
    shown.fill(page)
    assert shown.state == {"loaded": True}
    assert shown.banner.title.kwargs["label"] == "Checking sharing…"
    assert shown.switch.kwargs["sensitive"] is False
    assert len(page.told("add")) == SECTIONS


def test_home_hears_what_the_sharing_banner_says(panel):
    shown = sharing_window(panel, [], passwords=(), nets=[network("Away", zone=net.WORK)])
    assert shown.window.home.told("show_sharing")[0][0] == shown.banner.title.told("set_label")[0][0]


def test_away_from_home_the_switch_is_off_and_says_where_you_are(panel, monkeypatch):
    monkeypatch.setattr(panel.GLib, "get_user_name", lambda: "root")
    shown = sharing_window(panel, [], nets=[network("Cafe", zone=net.WORK)])
    assert shown.switch.told("set_sensitive") == [(False,)]
    assert shown.switch.told("set_active") == [(False,)]
    assert shown.tile.told("set_subtitle") == [(
        "Off here: Cafe is a Work network. It comes back on by itself on a Home network.",)]
    assert shown.password_button.told("set_label") == [("Change",)]


def test_each_shared_folder_is_a_card_with_its_mode_picked_and_a_button_to_stop(panel, monkeypatch, tmp_path):
    monkeypatch.setattr(panel.GLib, "get_user_name", lambda: "root")
    here = {"owner": "root", "name": "Here", "path": str(tmp_path), "mode": "rw"}
    gone = {"owner": "root", "name": "Gone", "path": str(tmp_path / "gone"), "mode": "ro"}
    shown = sharing_window(panel, [here, gone, {**here, "owner": "someone else"}])
    first, second = shown.rows
    assert first.line.kwargs["label"] == str(tmp_path)
    assert second.line.kwargs["label"].endswith(". Folder not found: it was moved or deleted.")
    names, picked, buttons = choices_on(first)
    assert (names, picked) == (["Read only", "Read and write"], 1)
    (trash,) = first.top.told("add_overlay")[0]
    (_signal, stop, _extra) = trash.handlers[0]
    stop(trash)
    buttons[0].get_active = lambda: True
    (_signal, toggled, _extra) = buttons[0].handlers[0]
    toggled(buttons[0])
    shown.updating = True
    toggled(buttons[0])
    assert shown.calls == [("admin_reply", (["sharing", "remove", str(tmp_path)], "Here isn't shared now."), {}),
                           ("admin_reply", (["sharing", "mode", str(tmp_path), "ro"], "Here: Read only."), {})]


def test_no_folder_shared_gives_a_card_that_says_so(panel, monkeypatch):
    monkeypatch.setattr(panel.GLib, "get_user_name", lambda: "root")
    (card,) = sharing_window(panel, []).rows
    assert card.name.kwargs["label"] == "No folders shared yet"


@pytest.mark.parametrize(("active", "passwords", "expected"), [
    (True, ("root",), [("admin_reply", (["sharing", "on"], "Sharing is on."), {})]),
    (False, ("root",), [("admin_reply", (["sharing", "off"], "Sharing is off."), {})]),
    (True, (), [("ask_password", (True,), {})])])
def test_the_sharing_switch_turns_sharing_on_or_off_or_asks_for_a_password_first(panel, monkeypatch, active,
                                                                                  passwords, expected):
    monkeypatch.setattr(panel.GLib, "get_user_name", lambda: "root")
    shown = sharing_window(panel, [], passwords)
    switch = Widget()
    switch.get_active = lambda: active
    shown.on_switch(switch, None)
    shown.updating = True
    shown.on_switch(switch, None)
    assert shown.calls == expected


def test_a_folder_that_was_moved_or_deleted_has_only_stop_sharing_it(panel, monkeypatch, tmp_path):
    monkeypatch.setattr(panel.GLib, "get_user_name", lambda: "root")
    gone = {"owner": "root", "name": "Gone", "path": str(tmp_path / "gone"), "mode": "ro"}
    shown = sharing_window(panel, [gone])
    (card,) = shown.rows
    assert card.kwargs["css_classes"] == ["card", "ek-tile", "ek-missing"]
    assert card.line.kwargs["label"].endswith(". Folder not found: it was moved or deleted.")
    (stop,) = [b for (b,) in card.extra.told("append")]
    assert stop.kwargs["label"] == "Stop sharing it"
    (_signal, clicked, _extra) = stop.handlers[0]
    clicked(stop)
    assert shown.calls == [("admin_reply", (["sharing", "remove", str(tmp_path / "gone")], "Gone isn't shared now."),
                            {})]


def picked_folder(panel, monkeypatch, result):
    """Add a folder: the folder window opened and answered with result (a path, or an error)."""
    dialogs = []
    monkeypatch.setattr(page_module().Gtk, "FileDialog", lambda **kwargs: dialogs.append(Widget(**kwargs))
                        or dialogs[-1])
    made = window(panel, admin_reply=recorder(calls := [], "admin_reply"))
    page_of(page_module().SharingPage, made).pick_folder()
    ((parent, _cancel, picked),) = dialogs[0].told("select_folder")
    assert parent is made

    def finish(_result):
        if isinstance(result, Exception):
            raise result
        return types.SimpleNamespace(get_path=lambda: result)
    picked(types.SimpleNamespace(select_folder_finish=finish), None)
    return calls


def test_a_folder_picked_is_shared_read_only(panel, monkeypatch):
    assert picked_folder(panel, monkeypatch, "/home/a/Photos") == [
        ("admin_reply", (["sharing", "add", "/home/a/Photos", "ro"],
                         "Photos is shared, read only. Change it in the list."), {})]


@pytest.mark.parametrize("result", [ToolkitError("dismissed"), None])
def test_closing_the_folder_window_or_picking_nothing_shares_nothing(panel, monkeypatch, result):
    assert picked_folder(panel, monkeypatch, result) == []


def password_dialog(panel, monkeypatch, then_on):
    """The sharing password window, with its two boxes; answer(response, typed) answers it."""
    dialogs, entries = [], []
    monkeypatch.setattr(page_module().Adw, "AlertDialog", lambda **kwargs: dialogs.append(Widget(**kwargs))
                        or dialogs[-1])
    monkeypatch.setattr(page_module().Adw, "PasswordEntryRow", lambda **kwargs: entries.append(Widget(
        **kwargs)) or entries[-1])
    made = window(panel, admin_reply=recorder(calls := [], "admin_reply"))
    page_of(page_module().SharingPage, made).ask_password(then_on)
    (d,) = dialogs
    assert d.told("present") == [(made,)]
    return d, entries, calls


def typed_into(d, entries, first, again):
    entries[0].get_text, entries[1].get_text = (lambda: first), (lambda: again)
    (_signal, typed, _extra) = entries[0].handlers[0]
    typed(entries[0])
    return d.told("set_response_enabled")[-1]


def test_save_is_only_possible_when_both_boxes_match_and_the_password_is_long_enough(panel, monkeypatch):
    d, entries, _calls = password_dialog(panel, monkeypatch, then_on=False)
    assert d.told("set_response_enabled") == [("save", False)]
    assert typed_into(d, entries, "longenough", "longenough") == ("save", True)
    assert typed_into(d, entries, "longenough", "different") == ("save", False)
    assert typed_into(d, entries, "x", "x") == ("save", False)


@pytest.mark.parametrize("then_on", [False, True])
def test_a_saved_password_goes_to_the_helper_and_sharing_goes_on_after_when_asked(panel, monkeypatch, then_on):
    d, entries, calls = password_dialog(panel, monkeypatch, then_on)
    entries[0].get_text = lambda: "longenough"
    (_signal, answered, _extra) = d.handlers[0]
    answered(d, "cancel")
    assert calls == []
    answered(d, "save")
    ((name, (args, done, text, after), _kwargs),) = calls
    assert (name, args, done, text) == ("admin_reply", ["sharing", "password"], "Sharing password saved.",
                                        "longenough")
    assert (after is None) is not then_on
    if then_on:
        after()
        assert calls[-1] == ("admin_reply", (["sharing", "on"], "Sharing is on."), {})
