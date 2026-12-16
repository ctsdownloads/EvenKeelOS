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

MODULES = ["data", "fitcheck", "fitcheck_power", "fitcheck_sound", "fitcheck_test", "i18n", "test_dialog",
           "touchpad_check", "touchpad_picture", "wifi_join", "wifi_panel"]     # the program loads
RESULTS = [("good", "Memory", "16 GB.", ""), ("limited", "Wi-Fi", "Not found.", "Use a cable."),
           ("bad", "Disk", "None.", "")]


class Kept:
    """What the window made: every widget of the kinds the tests look at."""

    def __init__(self):
        self.buttons, self.rows, self.dialogs, self.groups, self.tests = [], [], [], [], []

    def button(self, label):
        return next(b for b in self.buttons if b.kwargs["label"] == label)

    def press(self, label):
        """Clicks the newest button with this label (each test dialog makes its own Start the test)."""
        button = [b for b in self.buttons if b.kwargs["label"] == label][-1]
        (_name, handler, _args), = button.handlers
        handler(button)


@pytest.fixture
def live(monkeypatch):
    """The program's module, a fit check answering RESULTS, threads that run at once; gives (module, kept, make)."""
    toolkit = install_toolkit(monkeypatch)
    kept = Kept()
    toolkit.Gtk.Button = recording(toolkit.Gtk.Button, kept.buttons)
    toolkit.Adw.ActionRow = recording(toolkit.Adw.ActionRow, kept.rows)
    toolkit.Adw.AlertDialog = recording(toolkit.Adw.AlertDialog, kept.dialogs)
    toolkit.Adw.PreferencesGroup = recording(toolkit.Adw.PreferencesGroup, kept.groups)
    toolkit.Adw.Dialog = recording(toolkit.Adw.Dialog, kept.tests)
    toolkit.GLib.idle_add = lambda function, *args: function(*args)
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.setitem(sys.modules, "langtable", types.ModuleType("langtable"))
    with fresh_modules(MODULES):
        module = evenkeel_os_ui.load_program("iso/src/evenkeel-os-live-welcome", "live_welcome")
        monkeypatch.setattr(module.fitcheck, "check", lambda: RESULTS)
        monkeypatch.setattr(module.fitcheck, "report", lambda results: f"report of {len(results)}\n")
        monkeypatch.setattr(module.data, "network", lambda: (True, []))
        monkeypatch.setattr(module.test_dialog.fitcheck_power, "untestable", lambda: None)
        monkeypatch.setattr(module.threading, "Thread", lambda target, args=(), **_kw: types.SimpleNamespace(
            start=lambda: target(*args)))
        yield module, kept, lambda: module.Welcome(None)


def toasts(welcome):
    return [toast.kwargs["title"] for (toast,) in welcome.toasts.told("add_toast")]


def test_the_window_shows_each_part_in_its_own_section_with_what_was_found_and_what_to_do(live):
    module, kept, make = live
    welcome = make()
    assert welcome.results == RESULTS
    assert [g.kwargs["title"] for g in welcome.sections] == ["Wi-Fi", "Disk and memory"]
    parts = kept.rows[:3]
    assert [row.kwargs["title"] for row in parts] == ["Wi-Fi", "Memory", "Disk"]
    assert [row.kwargs["subtitle"] for row in parts] == ["Not found. Use a cable.", "16 GB.", "None."]
    icons = [row.told("add_prefix")[0][0].kwargs for row in parts]
    assert [(i["icon_name"], i["css_classes"]) for i in icons] == [
        (module.ICONS[level][0], [module.ICONS[level][1]]) for level in ("limited", "good", "bad")]


def test_a_bad_part_is_named_at_the_top_so_the_person_reads_it_before_installing(live):
    _module, kept, make = live
    make()
    group = kept.groups[1]
    assert group.told("set_description") == [("Something here won't work: Disk and memory. Read it before "
                                              "installing.",)]
    assert len(group.told("remove")) == 1


def test_with_no_bad_part_the_description_points_to_install_or_try_it_first(live, monkeypatch):
    module, kept, make = live
    monkeypatch.setattr(module.fitcheck, "check", lambda: RESULTS[:2])
    make()
    (text,), = kept.groups[1].told("set_description")
    assert text.startswith("Install EvenKeelOS puts it on this computer.")


def test_a_part_with_no_section_of_its_own_goes_under_other(live, monkeypatch):
    module, _kept, make = live
    monkeypatch.setattr(module.fitcheck, "check", lambda: [("good", "Something new", "Fine.", "")])
    assert [g.kwargs["title"] for g in make().sections] == ["Other"]


def test_save_the_results_waits_for_the_check_to_finish(live, monkeypatch):
    module, kept, make = live
    monkeypatch.setattr(module.threading, "Thread", lambda **_kw: types.SimpleNamespace(start=lambda: None))
    make()
    assert kept.button("Save the results").kwargs["sensitive"] is False
    assert kept.button("Save the results").told("set_sensitive") == []


def unreadable():
    """A quick check that can't read the hardware."""
    raise OSError("sysfs is unreadable")


def test_a_check_that_cannot_finish_shows_one_limited_line_with_the_reason(live, monkeypatch):
    module, _kept, make = live
    monkeypatch.setattr(module.fitcheck, "check", unreadable)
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
TOUCHPAD = ("good", "Touchpad", "Touchpad found.", "")
FOUND = [("good", "Sound", "Sound found.", ""), ("good", "Camera", "Camera found.", ""),
         ("good", "Bluetooth", "Bluetooth found.", "")]
SWITCHES = ["Speakers and microphone", "Camera", "Wi-Fi and Bluetooth", "Sleep"]


@pytest.fixture
def sound_and_sleep(live, monkeypatch):
    """The window after the quick check, its test dialog open; gives (module, kept, welcome, test runs asked for)."""
    module, kept, make = live
    runs = []
    kept.switches = []
    module.Adw.SwitchRow = recording(module.Adw.SwitchRow, kept.switches)

    def fake_test(rounds, progress, chosen, wifi_skipped, woke):
        runs.append((rounds, sorted(chosen), wifi_skipped))
        progress("Sleep 1 of 3. The screen turns off for about 20 seconds.")
        woke.append(1)
        return TESTED
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", fake_test)
    monkeypatch.setattr(module.fitcheck, "check", lambda: RESULTS + FOUND)
    welcome = make()
    return module, kept, welcome, runs


def label_texts(dialog):
    """Every label in the dialog, in order."""
    box = dialog.told("set_child")[0][0].kwargs["content"].kwargs["child"]
    return [w.kwargs["label"] for (w,) in box.told("append") if "label" in w.kwargs]


def switch(kept, title, on):
    row = next(r for r in kept.switches[::-1] if r.kwargs["title"] == title)
    row.get_active = lambda: on
    (_name, handler, _args), = row.handlers
    handler(row, None)


def waiting(welcome):
    return welcome.test.waiting.told("set_label")[-1][0]


def test_after_the_quick_check_a_dialog_asks_before_testing_and_says_what_each_part_does(sound_and_sleep):
    _module, kept, welcome, runs = sound_and_sleep
    dialog, = kept.tests
    assert dialog.told("present") == [(welcome,)]
    assert label_texts(dialog) == ["Run the sound and sleep test?", "Step 1: Connect to Wi-Fi (you can skip this)",
                                   "Step 2: Choose what to test"]
    assert [(r.kwargs["title"], r.kwargs["active"]) for r in kept.switches] == [(t, True) for t in SWITCHES]
    about = {r.kwargs["title"]: r.kwargs["subtitle"] for r in kept.switches}
    assert about["Camera"] == ("The camera takes a few pictures to check they aren't black. Its light may turn on. "
                               "The pictures are deleted right away and never shown, saved or sent.")
    assert "The recordings are deleted right away and never saved or sent." in about["Speakers and microphone"]
    assert about["Sleep"].startswith("The screen turns off 3 times for about 20 seconds")
    assert welcome.test.time.told("set_label")[-1] == ("This takes about 3 min.",)
    assert runs == []
    view = dialog.told("set_child")[0][0]
    assert [b.kwargs.get("label") for (b,) in view.told("add_bottom_bar")[0][0].told("append")] == [
        None, "Not now", "Start the test"]          # fixed at the bottom, never scrolled away
    assert kept.button("Start the test").told("set_sensitive")[-1] == (True,)


def test_start_waits_while_the_wifi_list_is_busy_and_until_wifi_is_joined_or_skipped(sound_and_sleep):
    _module, kept, welcome, _runs = sound_and_sleep
    welcome.test.wifi.chosen = {"ssid": "Cafe", "secured": True}
    welcome.test.wifi.changed()
    assert kept.button("Start the test").told("set_sensitive")[-1] == (False,)
    welcome.test.wifi.chosen, welcome.test.wifi.wifi = None, [{"ssid": "Cafe", "connected": False}]
    welcome.test.wifi.changed()
    assert kept.button("Start the test").told("set_sensitive")[-1] == (False,)
    assert waiting(welcome) == "Connect to Wi-Fi or click Skip Wi-Fi first."
    switch(kept, "Wi-Fi and Bluetooth", False)       # Wi-Fi isn't being tested, so it needn't wait
    assert kept.button("Start the test").told("set_sensitive")[-1] == (True,)
    switch(kept, "Wi-Fi and Bluetooth", True)
    welcome.test.wifi.skipped = True
    welcome.test.wifi.changed()
    assert kept.button("Start the test").told("set_sensitive")[-1] == (True,)
    assert waiting(welcome) == ""


def test_with_everything_switched_off_start_waits_and_says_why(sound_and_sleep):
    _module, kept, welcome, _runs = sound_and_sleep
    for title in SWITCHES:
        switch(kept, title, False)
    assert kept.button("Start the test").told("set_sensitive")[-1] == (False,)
    assert waiting(welcome) == "Switch on at least one part to test."
    switch(kept, "Camera", True)
    assert welcome.test.time.told("set_label")[-1] == ("This takes about 1 min.",)


def test_where_sleep_can_t_be_tested_there_is_no_sleep_switch_and_the_reason_is_shown(live, monkeypatch):
    module, kept, make = live
    kept.switches = []
    module.Adw.SwitchRow = recording(module.Adw.SwitchRow, kept.switches)
    reason = module.fitcheck.words("Sleep isn't tested in a virtual machine.")
    monkeypatch.setattr(module.test_dialog.fitcheck_power, "untestable", lambda: ("limited", "Sleep", reason, ""))
    runs = []
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep",
                        lambda _r, _p, chosen, _s, _w: runs.append(sorted(chosen)) or [])
    monkeypatch.setattr(module.fitcheck, "check", lambda: RESULTS + FOUND)
    welcome = make()
    assert [r.kwargs["title"] for r in kept.switches] == SWITCHES[:3]
    assert label_texts(kept.tests[0])[-1] == "Sleep isn't tested in a virtual machine."
    assert welcome.test.time.told("set_label")[-1] == ("This takes about 1 min.",)
    kept.press("Start the test")
    assert "sleep" in runs[0]       # so the result says why sleep wasn't tested


def test_not_now_closes_the_dialog_and_runs_nothing(sound_and_sleep):
    _module, kept, _welcome, runs = sound_and_sleep
    kept.press("Not now")
    assert kept.tests[0].told("close") == [()]
    assert runs == []


def test_start_runs_the_chosen_parts_shows_each_step_then_closes_and_shows_the_results_by_part(sound_and_sleep):
    _module, kept, welcome, runs = sound_and_sleep
    dialog, = kept.tests
    switch(kept, "Camera", False)
    kept.press("Start the test")
    assert runs == [(3, ["radios", "sleep", "sound"], False)]
    assert welcome.test.status.told("set_label") == [("Starting the test.",),
                                                ("Sleep 1 of 3. The screen turns off for about 20 seconds.",)]
    assert dialog.told("set_can_close") == [(False,), (True,)]
    assert all(w.told("set_visible")[-1] == (False,) for w in (*welcome.test.steps, welcome.test.answer))
    assert welcome.test.header.told("set_show_end_title_buttons") == [(False,)]
    assert dialog.told("close") == [()]
    assert welcome.results == RESULTS + FOUND + TESTED
    assert [g.kwargs["title"] for g in welcome.sections] == ["Speakers and microphone", "Camera", "Wi-Fi", "Bluetooth",
                                                             "Sleep", "Disk and memory"]
    assert toasts(welcome) == ["Test finished. The results are below."]


def test_skipping_wifi_is_passed_to_the_test(sound_and_sleep):
    _module, kept, welcome, runs = sound_and_sleep
    welcome.test.wifi.skipped = True
    kept.press("Start the test")
    assert runs[0][2] is True


@pytest.mark.parametrize(("button", "rounds", "words", "minutes"), [
    ("Run the test", 3, "The screen turns off 3 times", 3),
    ("Run the long test (10 sleeps)", 10, "The screen turns off 10 times", 8)])
def test_the_buttons_at_the_top_open_the_dialog_again_for_their_test(sound_and_sleep, button, rounds, words, minutes):
    _module, kept, welcome, runs = sound_and_sleep
    kept.press(button)
    assert kept.switches[-1].kwargs["subtitle"].startswith(words)
    assert welcome.test.time.told("set_label")[-1] == (f"This takes about {minutes} min.",)
    kept.press("Start the test")
    assert runs[0][0] == rounds


def test_a_test_that_cannot_finish_shows_one_limited_line_with_the_reason(sound_and_sleep, monkeypatch):
    module, kept, welcome, _runs = sound_and_sleep

    def broken(*_args):
        raise OSError("pkexec is missing")
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", broken)
    kept.press("Start the test")
    (level, part, found, todo), = welcome.results[len(RESULTS + FOUND):]
    assert (level, part.english, found.english, todo) == ("limited", "Sound and sleep test",
                                                          "The test couldn't finish.", "pkexec is missing")


MIC = "Speak now. It records 5 seconds, plays them back once, then deletes them."


@pytest.mark.parametrize(("button", "worked", "messages"), [
    (("Play a test sound", "play_tone"), True, ["The tone played. Did you hear it from the speakers?"]),
    (("Play a test sound", "play_tone"), False, ["The tone couldn't play."]),
    (("Record and play back the microphone", "mic_echo"), True, [MIC, "Did you hear yourself?"]),
    (("Record and play back the microphone", "mic_echo"), False, [MIC, "The microphone couldn't record."])])
def test_play_a_sound_and_record_the_microphone_say_how_it_went(sound_and_sleep, monkeypatch, button, worked,
                                                                 messages):
    module, kept, welcome, _runs = sound_and_sleep
    monkeypatch.setattr(module.fitcheck_test, button[1], lambda: worked)
    kept.press(button[0])
    assert toasts(welcome) == messages


def test_while_the_test_runs_the_window_can_t_close_and_install_and_try_wait(sound_and_sleep, monkeypatch):
    module, kept, welcome, _runs = sound_and_sleep
    (_name, can_close, _args), = [h for h in welcome.handlers if h[0] == "close-request"]
    during = []

    def watched(*_args):
        during.append((can_close(welcome), [b.told("set_sensitive")[-1] for b in welcome.leave]))
        return TESTED
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", watched)
    assert can_close(welcome) is False
    kept.press("Start the test")
    assert during == [(True, [(False,), (False,)])]
    assert [b.kwargs["label"] for b in welcome.leave] == ["Try it first", "Install EvenKeelOS"]
    assert [b.told("set_sensitive")[-1] for b in welcome.leave] == [(True,), (True,)]
    assert can_close(welcome) is False


@pytest.fixture
def with_touchpad(live, monkeypatch):
    """Like sound_and_sleep, on a computer whose quick check found a touchpad; gives (module, kept, welcome, checks)."""
    module, kept, make = live
    kept.switches, checks = [], []
    module.Adw.SwitchRow = recording(module.Adw.SwitchRow, kept.switches)
    monkeypatch.setattr(module.fitcheck, "check", lambda: [*RESULTS, *FOUND, TOUCHPAD])
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", lambda *args: args[4].append(1) or TESTED)

    class FakeCheck:
        def __init__(self, box, after_sleep, done):
            self.box, self.after_sleep, self.done, self.skipped, self.not_working_count = box, after_sleep, done, 0, 0
            self.finished = False
            checks.append(self)

        def skip(self):
            self.skipped += 1

        def not_working(self):
            self.not_working_count += 1
    monkeypatch.setattr(module.test_dialog.touchpad_check, "TouchpadCheck", FakeCheck)
    return module, kept, make(), checks


def test_with_a_touchpad_there_is_a_switch_for_it_and_it_adds_a_minute(with_touchpad):
    _module, kept, welcome, _checks = with_touchpad
    assert [r.kwargs["title"] for r in kept.switches] == [*SWITCHES, "Touchpad"]
    assert kept.switches[-1].kwargs["subtitle"] == (
        "At the end, a moving picture shows how to left-click, right-click and scroll with the touchpad, one at a "
        "time. Each step ends when the touchpad senses it.")
    assert welcome.test.time.told("set_label")[-1] == ("This takes about 4 min.",)


def test_the_touchpad_steps_run_in_the_dialog_after_the_test_then_their_results_are_shown(with_touchpad):
    _module, kept, welcome, checks = with_touchpad
    dialog, = kept.tests
    kept.press("Start the test")
    check, = checks
    assert (check.box, check.after_sleep) == (welcome.test.touch_box, True)
    assert welcome.test.touch_box.told("set_visible") == [(True,)]
    assert welcome.test.status.told("set_visible")[-1] == (False,)
    assert welcome.told("maximize") == [()]
    assert dialog.told("close") == []           # the steps are asked for in the dialog
    found = [("good", "Left click", "Works after waking up.", "")]
    check.done(found)
    assert welcome.results == [*RESULTS, *FOUND, TOUCHPAD, *TESTED, *found]
    assert dialog.told("close") == [()]
    assert "Touchpad" in [g.kwargs["title"] for g in welcome.sections]


def test_esc_during_the_touchpad_steps_skips_them_and_does_nothing_otherwise(with_touchpad):
    _module, kept, _welcome, checks = with_touchpad
    dialog, = kept.tests
    (_name, attempt, _args), = [h for h in dialog.handlers if h[0] == "close-attempt"]
    attempt(dialog)                 # before the touchpad steps: nothing to skip
    kept.press("Start the test")
    attempt(dialog)
    assert checks[0].skipped == 1


def test_without_a_wake_up_the_touchpad_results_don_t_mention_waking_up(with_touchpad, monkeypatch):
    module, kept, _welcome, checks = with_touchpad
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep", lambda *_args: TESTED)    # no sleep woke
    kept.press("Start the test")
    assert checks[0].after_sleep is False


def test_with_the_touchpad_switched_off_its_steps_show_as_not_tested(with_touchpad):
    _module, kept, welcome, checks = with_touchpad
    switch(kept, "Touchpad", False)
    kept.press("Start the test")
    assert checks == []
    off = [(r[0], r[1].english, r[2].english) for r in welcome.results[-3:]]
    assert off == [("skipped", part, "Not tested: you switched it off.")
                   for part in ("Left click", "Right click", "Scrolling")]


def test_a_part_the_quick_check_didn_t_find_has_no_switch_and_isn_t_marked_switched_off(live, monkeypatch):
    module, kept, make = live
    kept.switches = []
    module.Adw.SwitchRow = recording(module.Adw.SwitchRow, kept.switches)
    monkeypatch.setattr(module.fitcheck, "check", lambda: [("limited", "Camera", "No camera found.", ""),
                                                           ("good", "Sound", "Sound found.", "")])
    runs = []
    monkeypatch.setattr(module.fitcheck_test, "sound_and_sleep",
                        lambda _r, _p, chosen, _s, _w: runs.append(sorted(chosen)) or [])
    make()
    assert [r.kwargs["title"] for r in kept.switches] == ["Speakers and microphone", "Wi-Fi and Bluetooth", "Sleep"]
    kept.press("Start the test")
    assert runs == [["camera", "radios", "sleep", "sound"]]       # not found: no "switched off" line for it


def test_with_wifi_switched_off_start_doesn_t_wait_for_the_wifi_step(sound_and_sleep):
    _module, kept, welcome, _runs = sound_and_sleep
    switch(kept, "Wi-Fi and Bluetooth", False)
    welcome.test.wifi.looking = True
    welcome.test.wifi.changed()
    assert kept.button("Start the test").told("set_sensitive")[-1] == (True,)
    welcome.test.wifi.joining = True
    welcome.test.wifi.changed()
    assert kept.button("Start the test").told("set_sensitive")[-1] == (False,)     # not while a join is running


def test_when_the_quick_check_couldn_t_finish_every_part_keeps_its_switch(live, monkeypatch):
    module, kept, make = live
    kept.switches = []
    module.Adw.SwitchRow = recording(module.Adw.SwitchRow, kept.switches)
    monkeypatch.setattr(module.fitcheck, "check", unreadable)
    make()
    assert [r.kwargs["title"] for r in kept.switches] == SWITCHES       # nothing is tested without its switch


def test_the_wifi_list_changing_after_start_doesn_t_bring_the_choices_back(sound_and_sleep):
    _module, kept, welcome, _runs = sound_and_sleep
    kept.press("Start the test")
    calls_before = len(welcome.test.time.told("set_visible"))
    welcome.test.wifi.changed()
    assert len(welcome.test.time.told("set_visible")) == calls_before


def test_the_space_bar_during_the_touchpad_steps_says_a_step_isnt_working(with_touchpad):
    module, kept, welcome, checks = with_touchpad
    dialog, = kept.tests
    keys, = [c for (c,) in dialog.told("add_controller")]
    (_name, pressed, _args), = keys.handlers
    assert pressed(keys, module.test_dialog.Gdk.KEY_space, 0, 0) is False      # nothing to say before the steps
    kept.press("Start the test")
    assert pressed(keys, module.test_dialog.Gdk.KEY_space, 0, 0) is True
    assert pressed(keys, module.test_dialog.Gdk.KEY_a, 0, 0) is False
    assert checks[0].not_working_count == 1


def test_touchpad_steps_that_end_at_once_leave_nothing_for_the_keys(with_touchpad, monkeypatch):
    module, kept, welcome, _checks = with_touchpad

    class Ended:
        finished = True

        def __init__(self, _box, _after_sleep, done):
            done([("skipped", "Left click", "Not tested: the touchpad is switched off in Settings.", "")])
    monkeypatch.setattr(module.test_dialog.touchpad_check, "TouchpadCheck", Ended)
    kept.press("Start the test")
    assert welcome.test.touch is None
    assert kept.tests[0].told("close") == [()]
