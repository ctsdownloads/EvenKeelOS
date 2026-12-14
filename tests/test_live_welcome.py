"""The live USB welcome window: evenkeel-os-live-welcome, on a toolkit that notes every call."""
import re
import sys
import types
from pathlib import Path

import evenkeel_os_ui
import pytest
from conftest import ISO_SRC
from panel_fakes import Program, Widget, fresh_modules, install_toolkit
from recorder import recording

LEVELS = ["good", "limited", "bad"]
MODULES = ["data", "fitcheck", "fitcheck_power", "fitcheck_sound", "fitcheck_test", "i18n"]     # the program loads
RESULTS = [("good", "Memory", "16 GB.", ""), ("limited", "Wi-Fi", "Not found.", "Use a cable."),
           ("bad", "Disks", "None.", "")]


class Kept:
    """What the window made: every widget of the kinds the tests look at."""

    def __init__(self):
        self.buttons, self.rows, self.dialogs, self.groups = [], [], [], []

    def button(self, label):
        return next(b for b in self.buttons if b.kwargs["label"] == label)

    def press(self, label):
        (_name, handler, _args), = self.button(label).handlers
        handler(self.button(label))


@pytest.fixture
def live(monkeypatch):
    """The program's module, a fit check answering RESULTS, threads that run at once; gives (module, kept, make)."""
    toolkit = install_toolkit(monkeypatch)
    kept = Kept()
    toolkit.Gtk.Button = recording(toolkit.Gtk.Button, kept.buttons)
    toolkit.Adw.ActionRow = recording(toolkit.Adw.ActionRow, kept.rows)
    toolkit.Adw.AlertDialog = recording(toolkit.Adw.AlertDialog, kept.dialogs)
    toolkit.Adw.PreferencesGroup = recording(toolkit.Adw.PreferencesGroup, kept.groups)
    toolkit.GLib.idle_add = lambda function, *args: function(*args)
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.setitem(sys.modules, "langtable", types.ModuleType("langtable"))
    with fresh_modules(MODULES):
        module = evenkeel_os_ui.load_program("iso/src/evenkeel-os-live-welcome", "live_welcome")
        monkeypatch.setattr(module.fitcheck, "check", lambda: RESULTS)
        monkeypatch.setattr(module.fitcheck, "report", lambda results: f"report of {len(results)}\n")
        monkeypatch.setattr(module.threading, "Thread", lambda target, args=(), **_kw: types.SimpleNamespace(
            start=lambda: target(*args)))
        yield module, kept, lambda: module.Welcome(None)


def toasts(welcome):
    return [toast.kwargs["title"] for (toast,) in welcome.toasts.told("add_toast")]


def test_the_window_shows_each_part_with_what_was_found_and_what_to_do(live):
    module, kept, make = live
    welcome = make()
    assert welcome.results == RESULTS
    parts = kept.rows[:3]
    assert [row.kwargs["title"] for row in parts] == ["Memory", "Wi-Fi", "Disks"]
    assert [row.kwargs["subtitle"] for row in parts] == ["16 GB.", "Not found. Use a cable.", "None."]
    icons = [row.told("add_prefix")[0][0].kwargs for row in parts]
    assert [(i["icon_name"], i["css_classes"]) for i in icons] == [
        (module.ICONS[level][0], [module.ICONS[level][1]]) for level in LEVELS]


def test_a_bad_part_tells_the_person_to_read_before_installing(live):
    _module, kept, make = live
    make()
    group = kept.groups[1]
    assert group.told("set_description") == [("Something here won't work. Read it before installing.",)]
    assert len(group.told("remove")) == 1


def test_with_no_bad_part_the_description_points_to_install_or_try_it_first(live, monkeypatch):
    module, kept, make = live
    monkeypatch.setattr(module.fitcheck, "check", lambda: RESULTS[:2])
    make()
    (text,), = kept.groups[1].told("set_description")
    assert text.startswith("Install EvenKeelOS puts it on this computer.")


def test_save_the_results_waits_for_the_check_to_finish(live, monkeypatch):
    module, kept, make = live
    monkeypatch.setattr(module.threading, "Thread", lambda **_kw: types.SimpleNamespace(start=lambda: None))
    make()
    assert kept.button("Save the results").kwargs["sensitive"] is False
    assert kept.button("Save the results").told("set_sensitive") == []


def test_a_check_that_cannot_finish_shows_one_limited_line_with_the_reason(live, monkeypatch):
    module, _kept, make = live

    def broken():
        raise OSError("sysfs is unreadable")
    monkeypatch.setattr(module.fitcheck, "check", broken)
    welcome = make()
    (level, part, found, todo), = welcome.results
    assert (level, part.english, found.english, todo) == ("limited", "Fit check", "The check couldn't finish.",
                                                          "sysfs is unreadable")


def test_try_it_first_closes_the_window(live):
    _module, kept, make = live
    welcome = make()
    kept.press("Try it first")
    assert welcome.told("close") == [()]


def test_install_starts_the_installer_and_closes_the_window(live, monkeypatch):
    module, kept, make = live
    program = Program()
    monkeypatch.setattr(module.Gio, "Subprocess", program)
    welcome = make()
    kept.press("Install EvenKeelOS")
    assert program.started == [(["/usr/bin/evenkeel-os-installer"], module.Gio.SubprocessFlags.NONE)]
    assert welcome.told("close") == [()]


def test_an_installer_that_cannot_start_shows_a_message_and_keeps_the_window(live, monkeypatch):
    module, kept, make = live
    monkeypatch.setattr(module.Gio, "Subprocess", Program(start_error=True))
    welcome = make()
    kept.press("Install EvenKeelOS")
    assert toasts(welcome) == ["The installer couldn't open. Use Install EvenKeelOS in the dock."]
    assert welcome.told("close") == []


@pytest.mark.parametrize(("sticks", "message"), [
    ([], "Plug in a second USB stick, then click Save the results again."),
    (OSError("lsblk is missing"), "Not saved: lsblk is missing")])
def test_save_with_no_stick_or_a_failed_lookup_says_so_and_can_be_tried_again(live, monkeypatch, sticks, message):
    module, kept, make = live

    def find():
        if isinstance(sticks, Exception):
            raise sticks
        return sticks
    monkeypatch.setattr(module.data, "sticks", find)
    welcome = make()
    kept.press("Save the results")
    assert toasts(welcome) == [message]
    assert kept.button("Save the results").told("set_sensitive") == [(True,), (False,), (True,)]
    assert kept.dialogs == []


STICKS = [{"path": "/dev/sdb1", "name": "BACKUP", "size": "8 GB"},
          {"path": "/dev/sdc1", "name": "Photos", "size": "32 GB"}]


@pytest.fixture
def stick_dialog(live, monkeypatch):
    """The window after Save the results found two sticks; gives (welcome, dialog, saves made, answer of a save)."""
    module, kept, make = live
    saves, saves_result = [], [""]

    def save_to_stick(path, source, name):
        saves.append((path, name, Path(source).read_text()))
        return saves_result[0]
    monkeypatch.setattr(module.data, "sticks", lambda: STICKS)
    monkeypatch.setattr(module.data, "save_to_stick", save_to_stick)
    welcome = make()
    kept.press("Save the results")
    return welcome, kept.dialogs[0], saves, saves_result


def pick(dialog, response):
    (_name, on_response, args), = [h for h in dialog.handlers if h[0] == "response"]
    on_response(dialog, response, *args)


def test_each_stick_found_is_a_choice_next_to_cancel(stick_dialog):
    welcome, dialog, _saves, _result = stick_dialog
    assert dialog.told("add_response") == [("cancel", "Cancel"), ("0", "BACKUP, 8 GB"), ("1", "Photos, 32 GB")]
    assert dialog.told("set_close_response") == [("cancel",)]
    assert dialog.told("present") == [(welcome,)]
    assert dialog.kwargs == {"heading": "Save the results", "body": "Click the USB stick to save them on."}


def test_cancelling_the_stick_choice_saves_nothing(stick_dialog):
    welcome, dialog, saves, _result = stick_dialog
    pick(dialog, "cancel")
    assert saves == []
    assert toasts(welcome) == []


def test_picking_a_stick_saves_the_report_there_and_says_where(stick_dialog):
    welcome, dialog, saves, _result = stick_dialog
    pick(dialog, "1")
    (path, name, text), = saves
    assert (path, text) == ("/dev/sdc1", "report of 3\n")
    assert re.fullmatch(r"evenkeel-os-fit-check-\d{8}-\d{4}\.txt", name)
    assert toasts(welcome) == [f"Saved on Photos as {name}."]


def test_a_stick_that_could_not_be_written_shows_the_reason(stick_dialog):
    welcome, dialog, _saves, result = stick_dialog
    result[0] = "The file could not be written: Read-only file system."
    pick(dialog, "0")
    assert toasts(welcome) == ["Not saved: The file could not be written: Read-only file system."]


def test_the_temporary_report_is_removed_even_when_saving_fails_hard(live, stick_dialog, monkeypatch):
    module, _kept, _make = live
    _welcome, dialog, _saves, _result = stick_dialog
    sources = []

    def explode(_path, source, _name):
        sources.append(source)
        raise OSError("gone")
    monkeypatch.setattr(module.data, "save_to_stick", explode)
    with pytest.raises(OSError, match="gone"):
        pick(dialog, "0")
    assert not Path(sources[0]).exists()


def test_opening_the_app_shows_the_window_that_is_already_open_or_makes_one(live, monkeypatch):
    module, _kept, _make = live
    app = module.App()
    shown = []

    class FakeWelcome(Widget):
        def __init__(self, owner):
            super().__init__()
            self.owner = owner
            shown.append(self)
    monkeypatch.setattr(module, "Welcome", FakeWelcome)
    existing = Widget()
    app.get_active_window = lambda: existing
    app.do_activate()
    assert (shown, existing.told("present")) == ([], [()])
    app.get_active_window = lambda: None
    app.do_activate()
    assert shown[0].owner is app
    assert shown[0].told("present") == [()]


TESTED = [("good", "Sleep", "Sleeps and wake-ups that worked: 3.", ""), ("bad", "Camera picture", "None.", "")]


@pytest.fixture
def sound_and_sleep(live, monkeypatch):
    """The window after the quick check; gives (module, kept, welcome, the countdown's tick, test runs asked for)."""
    module, kept, make = live
    ticks, runs = [], []
    monkeypatch.setattr(module.GLib, "timeout_add_seconds", lambda _s, tick: ticks.append(tick))

    def fake_test(rounds, progress):
        runs.append(rounds)
        progress(module.fitcheck.words("Sleep 1 of 3..."))
        return TESTED
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", fake_test)
    welcome = make()
    return module, kept, welcome, ticks[0], runs


def test_the_test_counts_down_then_starts_by_itself_and_its_results_are_saved_too(sound_and_sleep):
    _module, kept, welcome, tick, runs = sound_and_sleep
    assert welcome.status.kwargs["title"] == "The test starts in: 10"
    assert [tick() for _ in range(9)] == [True] * 9
    assert welcome.status.told("set_title")[-1] == ("The test starts in: 1",)
    assert tick() is False
    assert runs == [3]
    assert welcome.status.told("set_subtitle")[0][0].english == "Sleep 1 of 3..."
    assert [row.kwargs["title"] for row in welcome.test_rows] == ["Sleep", "Camera picture"]
    assert welcome.results == RESULTS + TESTED
    assert welcome.status.told("set_title")[-1] == ("Test finished.",)
    assert welcome.more.told("set_visible")[-1] == (True,)
    assert tick() is False


def test_skipping_stops_the_countdown_and_offers_the_other_tests(sound_and_sleep):
    _module, kept, welcome, tick, runs = sound_and_sleep
    kept.press("Skip the test")
    assert tick() is False
    assert runs == []
    assert welcome.status.told("set_title") == [("Test skipped.",)]
    assert welcome.more.told("set_visible") == [(True,)]


def test_the_thorough_test_sleeps_ten_times_and_replaces_the_earlier_results(sound_and_sleep):
    _module, kept, welcome, tick, runs = sound_and_sleep
    for _ in range(10):
        tick()
    first = welcome.test_rows
    kept.press("Run the thorough test (10 sleeps)")
    assert runs == [3, 10]
    assert [args for args in welcome.test.told("remove")] == [(row,) for row in first]


def test_a_test_that_cannot_finish_shows_one_limited_line_with_the_reason(sound_and_sleep, monkeypatch):
    module, kept, welcome, _tick, _runs = sound_and_sleep

    def broken(_rounds, _progress):
        raise OSError("pkexec is missing")
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", broken)
    kept.press("Run the thorough test (10 sleeps)")
    (level, part, found, todo), = welcome.results[len(RESULTS):]
    assert (level, part.english, found.english, todo) == ("limited", "Sound and sleep test",
                                                          "The test couldn't finish.", "pkexec is missing")


@pytest.mark.parametrize(("button", "worked", "messages"), [
    (("Test sound", "play_tone"), True, ["The tone played. Did you hear it from the speakers?"]),
    (("Test sound", "play_tone"), False, ["The tone couldn't play."]),
    (("Test the mic", "mic_echo"), True, ["Speak now for 5 seconds. Then it plays back.", "Did you hear yourself?"]),
    (("Test the mic", "mic_echo"), False, ["Speak now for 5 seconds. Then it plays back.",
                                           "The mic couldn't record."])])
def test_test_sound_and_test_the_mic_say_how_it_went(sound_and_sleep, monkeypatch, button, worked, messages):
    module, kept, welcome, _tick, _runs = sound_and_sleep
    monkeypatch.setattr(module.fitcheck_test, button[1], lambda: worked)
    kept.press(button[0])
    assert toasts(welcome) == messages


def test_while_the_test_runs_the_window_can_t_close_and_install_and_try_wait(sound_and_sleep, monkeypatch):
    module, kept, welcome, _tick, _runs = sound_and_sleep
    (_name, can_close, _args), = [h for h in welcome.handlers if h[0] == "close-request"]
    during = []

    def watched(_rounds, _progress):
        during.append((can_close(welcome), [b.told("set_sensitive")[-1] for b in welcome.leave]))
        return TESTED
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", watched)
    assert can_close(welcome) is False
    kept.press("Run the thorough test (10 sleeps)")
    assert during == [(True, [(False,), (False,)])]
    assert [b.kwargs["label"] for b in welcome.leave] == ["Try it first", "Install EvenKeelOS"]
    assert [b.told("set_sensitive")[-1] for b in welcome.leave] == [(True,), (True,)]
    assert can_close(welcome) is False
