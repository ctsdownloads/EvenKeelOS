import importlib
import sys
import types

import pytest

import evenkeel_os_ui
from panel_fakes import ToolkitError, Widget, install_toolkit

dialog = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-dialog", "dialog_program")


def test_a_question_with_no_as_the_default_is_shown_inside_the_window():
    req = dialog.parse(["--question", "--default-cancel", "--no-markup", "--text=Add it?", "--ok-label=Yes"])
    assert req["kind"] == "question"
    assert req["flags"] == ["default-cancel", "no-markup"]
    assert (req["text"], req["ok-label"]) == ("Add it?", "Yes")


def test_an_option_it_does_not_know_is_refused():
    assert dialog.parse(["--question", "--default-ok"]) is None


@pytest.fixture
def dialogs(monkeypatch):
    """The in-window dialogs' module, on the toolkit that notes every call; not kept after the test."""
    before = set(sys.modules)
    install_toolkit(monkeypatch)
    yield importlib.import_module("evenkeel_os_dialogs")
    for name in set(sys.modules) - before:
        del sys.modules[name]


def question(dialogs, flags):
    shown = dialogs.Request(None, None, None, {"kind": "question", "flags": flags, "ok-label": "Yes, add it",
                                               "cancel-label": "No"})
    row = shown.buttons()
    return shown, {b.kwargs["label"]: b for (b,) in row.told("append")}


@pytest.mark.parametrize(("flags", "first", "other"), [(["default-cancel"], "No", "Yes, add it"),
                                                       ([], "Yes, add it", "No")])
def test_enter_presses_no_only_when_no_is_the_default(dialogs, flags, first, other):
    shown, buttons = question(dialogs, flags)
    assert "suggested-action" in buttons[first].kwargs["css_classes"]
    assert "suggested-action" not in buttons[other].kwargs["css_classes"]
    shown.focus()
    assert buttons[first].told("grab_focus") == [()]
    assert buttons[other].told("grab_focus") == []
    assert shown.ok is buttons["Yes, add it"]


def test_a_file_window_starts_in_downloads_with_its_filter_and_hands_over_the_pick(dialogs, monkeypatch, tmp_path):
    made = Widget()
    monkeypatch.setattr(dialogs.Gtk, "FileDialog", lambda **_kwargs: made)
    monkeypatch.setattr(dialogs, "user_folder", lambda _name: tmp_path)
    got = []
    dialogs.open_file("window", "Pick a Windows program", ("Windows programs", ["*.exe", "*.msi"]), got.append)
    (f,), = made.told("set_default_filter")
    assert f.told("add_pattern") == [("*.exe",), ("*.msi",)]
    assert len(made.told("set_initial_folder")) == 1
    (window, cancellable, done), = made.told("open")
    assert (window, cancellable) == ("window", None)

    def cancelled(_result):
        raise ToolkitError
    done(types.SimpleNamespace(open_finish=lambda _result: types.SimpleNamespace(get_path=lambda: "/d/a.exe")), None)
    done(types.SimpleNamespace(open_finish=cancelled), None)
    assert got == ["/d/a.exe", None]


def test_a_file_window_with_no_patterns_has_no_filter(dialogs, monkeypatch, tmp_path):
    made = Widget()
    monkeypatch.setattr(dialogs.Gtk, "FileDialog", lambda **_kwargs: made)
    monkeypatch.setattr(dialogs, "user_folder", lambda _name: tmp_path / "missing")
    dialogs.open_file("window", "Pick a file", ("", []), print)
    assert made.told("set_default_filter") == []
    assert made.told("set_initial_folder") == []

