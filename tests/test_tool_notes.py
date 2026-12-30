import os
import subprocess
import time
import types

import evenkeel_os_health as health
import evenkeel_os_jobs
import evenkeel_os_trial as trial
import evenkeel_os_ui
import pytest
from evenkeel_os_paths import ADMIN_PROGRAM
from tool_fakes import everywhere, notes_tool, updates_tool

REOPENED_WINDOWS = 4
ASKED_AGAIN_WINDOWS = 3


class Clock:
    """The monotonic clock, moved by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def window(monkeypatch, screen):
    """The question's window: each call to it answers with the next exit code and moves the clock by the next step."""
    clock = Clock()
    shown = types.SimpleNamespace(codes=[], steps=[], calls=[], clock=clock)

    def zenity(*args, title=None):
        shown.calls.append((args, title))
        clock.now += shown.steps.pop(0) if shown.steps else 0
        return subprocess.CompletedProcess(args, shown.codes.pop(0), "", "")

    monkeypatch.setattr(time, "monotonic", clock)
    monkeypatch.setattr(evenkeel_os_ui, "zenity", zenity)
    monkeypatch.setattr(os, "environ", {})
    return shown


def asked_text(shown, call=0):
    return next(arg for arg in shown.calls[call][0] if arg.startswith("--text="))[len("--text="):]


def test_the_window_that_restarts_now_ends_the_question(window, screen):
    window.codes = [0]
    assert notes_tool.ask_before_restart("Text", "Restart now", "Not yet", True, False) == 0
    assert window.calls[0][0] == ("--question", "--no-markup", "--text=Text", "--ok-label=Restart now",
                                  "--cancel-label=Not yet", "--timeout=120")
    assert window.calls[0][1] == "Automatic rollback"
    assert screen.notified == ["Your computer needs an answer before it restarts."]
    assert (os.environ["ZENITY_CANCEL"], os.environ["ZENITY_ESC"]) == ("4", "9")


def test_a_window_without_a_countdown_has_no_timeout(window):
    window.codes = [notes_tool.ZENITY_TIMEOUT_CODE]
    assert notes_tool.ask_before_restart("Text", "A", "B", False, False) == 0
    assert not any(arg.startswith("--timeout") for arg in window.calls[0][0])


def test_the_countdown_running_out_restarts(window, commands):
    window.codes = [notes_tool.ZENITY_CANCEL_CODE]
    window.steps = [200]
    commands.answer("pkexec", returncode=1)
    assert notes_tool.ask_before_restart("Text", "A", "B", True, False) == 0
    assert len(window.calls) == 1


def test_a_window_that_closes_at_once_three_times_cannot_show(window):
    window.codes = [notes_tool.ZENITY_ESC_CODE] * notes_tool.QUICK_CLOSE_LIMIT
    assert notes_tool.ask_before_restart("Text", "A", "B", False, False) == 1
    assert len(window.calls) == notes_tool.QUICK_CLOSE_LIMIT


def test_a_window_closed_slowly_is_opened_again(window):
    window.codes = [notes_tool.ZENITY_ESC_CODE, notes_tool.ZENITY_ESC_CODE, notes_tool.ZENITY_ESC_CODE, 0]
    window.steps = [2, 0, 0, 0]
    assert notes_tool.ask_before_restart("Text", "A", "B", False, False) == 0
    assert len(window.calls) == REOPENED_WINDOWS


def test_a_window_that_fails_in_another_way_cannot_show(window):
    window.codes = [1]
    assert notes_tool.ask_before_restart("Text", "A", "B", False, False) == 1


def test_not_yet_waits_for_restart_now_without_a_countdown(window):
    window.codes = [notes_tool.ZENITY_CANCEL_CODE, notes_tool.ZENITY_CANCEL_CODE, 0]
    assert notes_tool.ask_before_restart("Text", "A", "B", True, True) == 0
    waiting = "Restart now is waiting: click it once your work is saved.\n\nText"
    assert [asked_text(window, i) for i in range(3)] == ["Text", waiting, waiting]
    assert [any(arg.startswith("--timeout") for arg in call[0]) for call in window.calls] == [True, False, False]


def test_keeping_the_update_with_the_password_answers_keep(window, commands):
    window.codes = [notes_tool.ZENITY_CANCEL_CODE]
    commands.answer("pkexec", ADMIN_PROGRAM, "keep-update")
    assert notes_tool.ask_before_restart("Text", "A", "B", True, False) == trial.KEEP_ANSWER


def test_keeping_the_update_without_the_password_asks_again(window, commands):
    window.codes = [notes_tool.ZENITY_CANCEL_CODE, notes_tool.ZENITY_CANCEL_CODE, 0]
    commands.answer("pkexec", returncode=126)
    assert notes_tool.ask_before_restart("Text", "A", "B", True, False) == 0
    assert len(window.calls) == ASKED_AGAIN_WINDOWS
    assert [call[:2] for call in commands.ran] == [["pkexec", ADMIN_PROGRAM]] * 2


def test_the_password_window_ending_the_countdown_restarts(commands, monkeypatch):
    monkeypatch.setattr(time, "monotonic", Clock())
    commands.answer("pkexec", error=subprocess.TimeoutExpired("pkexec", 60))
    assert notes_tool.ask_administrator_to_keep(1100.0) == 0


def test_the_password_given_means_keep_and_not_given_means_ask_again(commands, monkeypatch):
    monkeypatch.setattr(time, "monotonic", Clock())
    commands.answer("pkexec", ADMIN_PROGRAM, "keep-update")
    assert notes_tool.ask_administrator_to_keep(1100.0) == trial.KEEP_ANSWER
    commands.answer("pkexec", ADMIN_PROGRAM, "keep-update", returncode=126)
    assert notes_tool.ask_administrator_to_keep(1100.0) is None


@pytest.fixture
def question(monkeypatch, tmp_path, screen):
    """restart_question with its list of what broke in tmp_path; the window itself is only noted."""
    saved = tmp_path / "restart-question"
    saved.write_text("boot-id\nSound\nWi-Fi\n\n")
    monkeypatch.setattr(notes_tool, "RESTART_QUESTION", saved)
    everywhere(monkeypatch, "GUI", True)
    shown = []
    monkeypatch.setattr(notes_tool, "ask_before_restart", lambda *args: shown.append(args) or "answered")
    return types.SimpleNamespace(saved=saved, shown=shown)


def test_restart_question_cannot_be_asked_without_the_saved_list(question, monkeypatch, tmp_path):
    monkeypatch.setattr(notes_tool, "RESTART_QUESTION", tmp_path / "missing")
    assert notes_tool.restart_question("update", "first") == 1
    assert question.shown == []


def test_restart_question_for_a_test_copy_after_login(question):
    assert notes_tool.restart_question("graphics", "first") == "answered"
    text, ok, other, timed, waits = question.shown[0]
    assert text.startswith("Graphics driver blocked: the test is working.\n\nThis start found these broken, as the "
                           "test expects:\n  • Sound\n  • Wi-Fi\n\nRestart now: the computer restarts and tries")
    assert (ok, other, timed, waits) == ("Restart now", "Not yet", True, True)


def test_restart_question_for_a_test_that_does_not_black_the_screen(question):
    notes_tool.restart_question("sound", "last")
    text, ok, other, timed, waits = question.shown[0]
    assert "still broken, as the test expects" in text
    assert (timed, waits) == (False, True)


@pytest.mark.parametrize(("kind", "start", "buttons", "head"), [
    ("update", "first", ("Restart now", "Keep this update"), "Something stopped working after the update."),
    ("update", "last", ("Go back now", "Keep this update"), "Still not working after a restart."),
    ("boot-options", "first", ("Restart now", "Keep these options"),
     "Something stopped working after the Boot options change."),
    ("boot-options", "last", ("Go back now", "Keep these options"), "Still not working after a restart."),
])
def test_restart_question_for_an_update_or_boot_options(question, kind, start, buttons, head):
    notes_tool.restart_question(kind, start)
    text, *shown_buttons, timed, waits = question.shown[0]
    assert text.startswith(head)
    assert (tuple(shown_buttons), timed, waits) == (buttons, True, False)


def test_restart_question_for_another_kind_is_not_asked(question):
    assert notes_tool.restart_question("freeze", "first") == 1
    assert notes_tool.restart_question("mystery", "last") == 1
    assert question.shown == []


def test_restart_question_without_a_screen_is_not_asked(question, monkeypatch):
    everywhere(monkeypatch, "GUI", False)
    assert notes_tool.restart_question("update", "first") == 1
    assert question.shown == []


def test_the_test_wording_depends_on_the_start_and_the_test():
    first = notes_tool.restart_test_wording("The test", "sound", False, "LIST")
    assert first[0] == ("The test: the test is working.\n\nThis start found these broken, as the test expects:\nLIST"
                        "\n\nRestart now: the computer restarts and tries the test copy once more. About 3 minutes "
                        "after you log in, this window shows once more, and the start after that is back on this "
                        "version, with the test copy removed.\n\nNot yet: nothing restarts until you click Restart "
                        "now, so you can save your work first.")
    assert first[1:] == ("Restart now", "Not yet")
    last = notes_tool.restart_test_wording("The test", "graphics", True, "LIST")
    assert "found these still broken" in last[0]
    assert "At login, a note says the test worked." in last[0]
    assert last[0].endswith("No answer in 2 minutes: it restarts by itself, because this test can leave the "
                            "screen black.")


def test_the_update_wording_before_the_first_restart():
    text, ok, other = notes_tool.restart_update_wording("update", False, "LIST")
    assert text == ("Something stopped working after the update.\n\nThese worked before the update and don't "
                    "now:\nLIST\n\nRecommended: Restart now. The computer restarts and tries once more. If it's "
                    "still broken, this window asks once more about 3 minutes after you log in, and then it can go "
                    "back.\n\nKeep this update: no more automatic restarts, and what broke stays broken. Needs an "
                    "administrator to approve it. Undo the last update in Wheelhouse can still take you back "
                    "later.\n\nNo answer in 2 minutes: it restarts by itself.")
    assert (ok, other) == ("Restart now", "Keep this update")


def test_the_update_wording_after_a_restart():
    text, ok, other = notes_tool.restart_update_wording("update", True, "LIST")
    assert "These still don't work since the update:\nLIST" in text
    assert "Recommended: Go back now. The computer restarts on the version that worked before." in text
    assert text.endswith("No answer in 2 minutes: it goes back by itself.")
    assert (ok, other) == ("Go back now", "Keep this update")


def test_the_boot_options_wording():
    first = notes_tool.restart_update_wording("boot-options", False, "LIST")
    assert "These worked before the Boot options change and don't now:\nLIST" in first[0]
    assert "Boot options in Wheelhouse can change them back later." in first[0]
    last = notes_tool.restart_update_wording("boot-options", True, "LIST")
    assert "These still don't work since the Boot options change:\nLIST" in last[0]
    assert "Recommended: Go back now. The computer restarts with the boot options you had before." in last[0]


def test_a_rollback_after_a_boot_options_change_says_where_to_see_them(monkeypatch, tmp_path, screen):
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: "active")
    monkeypatch.setattr(notes_tool, "ROLLED_BACK", tmp_path / "rolled-back")
    monkeypatch.setattr(notes_tool, "ROLLED_BACK_SHOWN", tmp_path / "state" / "rolled-back-shown")
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(health, "deployments", list)
    monkeypatch.setattr(notes_tool, "what_broke", lambda _stamp: "")
    (tmp_path / "rolled-back").write_text("boot-options 1765000000\n")
    assert notes_tool.rolled_back_note() == 0
    (kind, text, title), = screen.said
    assert (kind, title) == ("warning", "Automatic rollback")
    assert text.endswith("The setting that caused it isn't in use. Updates and disk, Boot options in Wheelhouse "
                         "shows what's in use now.")
    assert screen.notified == ["Your computer went back to the previous version."]
    assert (tmp_path / "state" / "rolled-back-shown").read_text() == "1765000000"


@pytest.fixture
def screen_errors(monkeypatch, tmp_path, screen):
    """A login after an update that stayed with a screen error, its Documents folder and the windows opened."""
    home = types.SimpleNamespace(documents=tmp_path / "Documents", launched=[],
                                 found=(str(int(time.time())), ["Link: x"]))
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: "active")
    monkeypatch.setattr(notes_tool.screen, "read_note", lambda: home.found)
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(notes_tool, "SCREEN_SHOWN", tmp_path / "state" / "screen-shown")
    monkeypatch.setattr(notes_tool.problems, "documents", lambda: home.documents)
    monkeypatch.setattr(evenkeel_os_ui, "ask", screen.ask)
    monkeypatch.setattr(evenkeel_os_ui, "launch", home.launched.append)
    return home


def test_screen_errors_are_shown_once_and_saved_with_the_way_back(screen_errors, screen):
    screen.answers = ["ok"]
    assert notes_tool.screen_note() == notes_tool.screen_note() == 0
    (asked, *_buttons), = screen.asked
    (saved,) = screen_errors.documents.iterdir()
    assert "Link: x" in asked and "Undo the last update" in asked and saved.name in asked
    assert saved.read_text().strip() == asked.rsplit("\n\n", 1)[0]
    assert screen_errors.launched == [[notes_tool.TOOLS_PROGRAM, "--page=updates"]]


def test_screen_errors_are_shown_even_when_the_file_cant_be_saved(screen_errors, screen):
    screen_errors.documents.write_text("a file is in the way")
    screen.answers = [None]
    assert notes_tool.screen_note() == 0
    assert "Documents" not in screen.asked[0][0] and screen_errors.launched == []


@pytest.mark.parametrize(("found", "state"), [
    (None, "active"), (("1765000000", ["old"]), "active"), ((str(int(time.time())), ["x"]), "activating")])
def test_old_or_unfinished_screen_errors_say_nothing(screen_errors, screen, monkeypatch, found, state):
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: state)
    screen_errors.found = found
    assert notes_tool.screen_note() == 0
    assert screen.asked == []


def test_the_settings_note_is_said_once_for_each_repair(monkeypatch, screen, commands, tmp_path):
    commands.answer("gsettings", stdout="'24h'\n")
    now = int(time.time())
    repaired = tmp_path / "repaired"
    repaired.write_text(f"repair {now} {now}\n/etc/fstab\n")
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: "active")
    monkeypatch.setattr(notes_tool, "SETTINGS_REPAIRED", repaired)
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(notes_tool, "SETTINGS_SHOWN", tmp_path / "state" / "settings-shown")
    assert notes_tool.settings_note() == 0
    assert (tmp_path / "state" / "settings-shown").read_text() == str(now)
    assert screen.notified == ["Your computer put back missing system settings."]
    assert notes_tool.settings_note() == 0
    assert len(screen.said) == 1


@pytest.mark.parametrize(("answer", "state"), [({"stdout": "active\n"}, "active"),
                                               ({"error": FileNotFoundError()}, "")])
def test_greenboots_state_is_what_systemd_says(commands, answer, state):
    commands.answer("systemctl", "is-active", "greenboot-healthcheck.service", **answer)
    assert notes_tool.greenboot_state() == state


@pytest.fixture
def repaired(monkeypatch, tmp_path, commands):
    """This start passed its checks; the settings repair's file and the note's state are here."""
    commands.answer("gsettings", stdout="'24h'\n")
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: "active")
    monkeypatch.setattr(notes_tool, "SETTINGS_REPAIRED", tmp_path / "repaired")
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(notes_tool, "SETTINGS_SHOWN", tmp_path / "state" / "settings-shown")
    return tmp_path / "repaired"


def test_no_settings_note_until_this_start_passed_its_checks(monkeypatch, screen, repaired):
    now = int(time.time())
    repaired.write_text(f"repair {now} {now}\n/etc/fstab\n")
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: "activating")
    assert notes_tool.settings_note() == 0
    assert screen.said == []


@pytest.mark.parametrize("saved", [None, "", "repair soon\n", "repair 1 2\n/etc/fstab\n"])
def test_no_settings_note_without_a_readable_repair_from_the_last_3_days(screen, repaired, saved):
    if saved is not None:
        repaired.write_text(saved)
    assert notes_tool.settings_note() == 0
    assert screen.said == []


def test_the_settings_test_note_names_what_was_put_back_and_counts_the_rest(screen, repaired):
    now = int(time.time())
    others = [f"/etc/other{n}" for n in range(12)]
    repaired.write_text("\n".join([f"test {now} {now}", "/etc/passwd", *others]) + "\n")
    assert notes_tool.settings_note() == 0
    assert screen.notified == ["The settings repair test worked."]
    [(kind, text, title)] = screen.said
    assert (kind, title) == ("info", "Settings put back")
    assert text.startswith("The test worked. At the next start your computer found important settings missing, put "
                           "back 13 settings from the copy it saved ")
    assert text.endswith("Put back: user accounts, " + ", ".join(others[:10]) + " and 2 more.")


@pytest.fixture
def why(monkeypatch, tmp_path):
    monkeypatch.setattr(notes_tool, "ROLLED_BACK_WHY", tmp_path / "why")
    return tmp_path / "why"


@pytest.mark.parametrize("saved", [None, "soon\nsound\n", "99000\n", "1\nsound\n", "200000\nsound\n"])
def test_nothing_is_named_broken_without_a_list_written_shortly_before_the_rollback(why, saved):
    if saved is not None:
        why.write_text(saved)
    assert notes_tool.what_broke("100000") == ""


def test_what_broke_names_each_thing_once(why, monkeypatch):
    monkeypatch.setattr(health, "display", str.upper)
    why.write_text("99000\nsound\n\nwifi\nsound\n")
    assert notes_tool.what_broke("100000") == "  \u2022 SOUND\n  \u2022 WIFI"


@pytest.fixture
def rollback(monkeypatch, tmp_path, screen):
    """greenboot is done; the rollback's note is here, the version in use is from October 14, nothing paused."""
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: "active")
    monkeypatch.setattr(notes_tool, "ROLLED_BACK", tmp_path / "rolled-back")
    monkeypatch.setattr(notes_tool, "ROLLED_BACK_SHOWN", tmp_path / "state" / "rolled-back-shown")
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(health, "deployments", lambda: [{"name": "now", "booted": True}])
    monkeypatch.setattr(updates_tool, "when", lambda d: "October 14")
    monkeypatch.setattr(updates_tool, "paused_until", lambda: None)
    monkeypatch.setattr(notes_tool, "what_broke", lambda stamp: "")
    return tmp_path / "rolled-back"


def test_the_rollback_note_waits_for_greenboot_and_needs_its_file(monkeypatch, rollback, screen):
    states = iter(["activating", "activating", "active"])
    monkeypatch.setattr(notes_tool, "greenboot_state", lambda: next(states))
    slept = []
    monkeypatch.setattr(notes_tool.time, "sleep", slept.append)
    assert notes_tool.rolled_back_note() == 0
    assert slept == [5, 5]
    assert screen.said == []


def test_a_rollback_note_is_said_once(rollback, screen, tmp_path):
    rollback.write_text("update 77\n")
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "rolled-back-shown").write_text("77")
    assert notes_tool.rolled_back_note() == 0
    assert screen.said == []


@pytest.mark.parametrize(("kind", "notified", "start"), [
    ("settings-test", "The settings repair test didn't work.", "The settings repair test didn't work: your computer "
     "couldn't put the deleted settings back, so it went back to the version from October 14,"),
    ("settings-failed", "Your computer went back to the previous version.", "Some important system settings were "
     "broken, and putting them back didn't fix the start, so your computer went back to the version from October "
     "14,")])
def test_a_settings_rollback_says_the_settings_couldnt_be_fixed(rollback, screen, kind, notified, start):
    rollback.write_text(f"{kind} 77\n")
    assert notes_tool.rolled_back_note() == 0
    assert screen.notified == [notified]
    [(level, text, title)] = screen.said
    assert (level, title) == ("warning", "Automatic rollback")
    assert text.startswith(start)


def test_a_rollback_test_says_it_worked_and_what_the_test_copy_found(rollback, screen, monkeypatch):
    monkeypatch.setattr(notes_tool, "what_broke", lambda stamp: "  \u2022 Sound")
    rollback.write_text("test 77\n")
    assert notes_tool.rolled_back_note() == 0
    assert screen.notified == ["The automatic rollback test worked."]
    assert screen.said == [("info", "The test worked. Your computer went back by itself to the version from October "
                            "14, and the test copy is removed.\n\nWhat the test copy found broken:\n  \u2022 Sound",
                            "Automatic rollback")]


def test_an_update_rollback_names_what_broke_and_the_pause(rollback, screen, monkeypatch):
    monkeypatch.setattr(notes_tool, "what_broke", lambda stamp: "  \u2022 Sound")
    monkeypatch.setattr(updates_tool, "paused_until", lambda: 5000)
    monkeypatch.setattr(evenkeel_os_ui, "day_text", lambda seconds: "Friday")
    rollback.write_text("update 77\n")
    assert notes_tool.rolled_back_note() == 0
    assert screen.said == [("warning", "Your computer went back to the version from October 14, because these "
                            "stopped working on the newer version:\n  \u2022 Sound\n\nYour files and your apps aren't "
                            "touched.\n\nAutomatic updates are paused until Friday, so the same update doesn't come "
                            "straight back. They turn back on by themselves.\n\nIf it happens again, tell your helper. "
                            "Save problem details in Wheelhouse makes a file to send them.", "Automatic rollback")]


def test_an_update_rollback_without_details_or_a_known_version_says_it_didnt_start(rollback, screen, monkeypatch):
    monkeypatch.setattr(health, "deployments", lambda: None)
    rollback.write_text("update 77\n")
    assert notes_tool.rolled_back_note() == 0
    [(_level, text, _title)] = screen.said
    assert text.startswith("Your computer went back to the version from before the update, because the newer "
                           "version didn't start properly.")
