"""The trial start's parts no other test reaches: test refusals, the boot counter, the question window, the program."""
import runpy
import sys

import evenkeel_os_health as health
import evenkeel_os_trial as trial
import pytest
from shell_stand_ins import BUILD_FILES

NOT_TURNED_ON, A_TEST_COPY, WAITING, UNREADABLE, USAGE_EXIT = 4, 6, 5, 1, 2
CLOSED, KEPT = 1, 3
SESSION = "Name=matt\nUser=1000\nType=wayland\nClass=user\nState=active\n"


@pytest.fixture
def ready(computer, monkeypatch):
    """A computer where a rollback test can start: rollback on, a counter in the menu, no test, no update waiting."""
    (computer / trial.GREENBOOT_ON.lstrip("/")).parent.mkdir(parents=True)
    (computer / trial.GREENBOOT_ON.lstrip("/")).write_text("")
    (computer / "boot/grub2").mkdir(parents=True)
    (computer / "boot/grub2/grub.cfg").write_text("set boot_counter=3\n")
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "enabled\n"))
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(health, "deployments", lambda: [{"booted": True}])
    return computer


def test_a_test_can_start_and_gets_the_system_versions(ready):
    assert trial.test_refusal() == (0, "", [{"booted": True}])


def test_rollback_switched_off_or_masked_refuses_a_test(ready, monkeypatch):
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "masked\n"))
    assert trial.test_refusal()[0] == NOT_TURNED_ON
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "enabled\n"))
    (ready / trial.GREENBOOT_ON.lstrip("/")).unlink()
    assert trial.test_refusal() == (NOT_TURNED_ON, "Automatic rollback is not turned on in this version, or it was "
                                                   "switched off (masked).", [])


def test_a_menu_without_the_rollback_counter_refuses_a_test(ready):
    (ready / "boot/grub2/grub.cfg").write_text("menuentry x\n")
    assert trial.test_refusal() == (NOT_TURNED_ON, "The boot menu has no rollback counter: this computer was "
                                                   "installed before automatic rollback.", [])


@pytest.mark.parametrize(("change", "want"), [
    (("running_test", lambda: "sound"), (A_TEST_COPY, "This start is a test copy; take its test marker off first.")),
    (("deployments", lambda: None), (UNREADABLE, "The system versions couldn't be read.")),
    (("deployments", lambda: [{"booted": True}, {"staged": True}]), (WAITING, "An update is waiting for a restart."))])
def test_a_test_copy_unreadable_versions_or_a_waiting_update_refuse_a_test(ready, monkeypatch, change, want):
    monkeypatch.setattr(health, *change)
    assert trial.test_refusal() == (*want, [])


@pytest.mark.parametrize(("settings", "last"), [
    ("boot_counter=0\n", True), ("boot_counter=2\n", False), ("boot_counter=x\n", False), ("other=1\n", False)])
def test_the_last_start_is_the_one_whose_retries_are_used_up(monkeypatch, settings, last):
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, settings))
    assert trial.last_start() is last


@pytest.mark.parametrize("session", [SESSION.replace("Name=matt", "Name="), SESSION.replace("User=1000", "User=x")])
def test_a_session_with_no_name_or_user_number_is_nobody_on_the_screen(computer, monkeypatch, session):
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "3\n") if "show-seat" in cmd else (0, session))
    assert trial.desktop_user() is None


class Window:
    """A stand-in question window that stays open for `open_polls` checks, then ends with `code`."""

    def __init__(self, open_polls, code=KEPT):
        self.open_polls, self.code, self.killed = open_polls, code, False
        self.returncode = None

    def poll(self):
        if self.killed or self.open_polls == 0:
            self.returncode = self.returncode if self.killed else self.code
            return self.returncode
        self.open_polls -= 1
        return None

    def kill(self):
        self.killed, self.returncode = True, -9

    def wait(self):
        return self.returncode


@pytest.fixture
def window(monkeypatch):
    """The question's window and the clock are stand-ins; the stop commands sent are noted."""
    stopped, clock = [], [0.0]
    monkeypatch.setattr(trial.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(trial.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(health, "command_output", lambda cmd: stopped.append(cmd) or (0, ""))
    monkeypatch.setattr(trial, "desktop_user", lambda: ("matt", "1000", "wayland-0"))
    return stopped


def test_a_window_that_cannot_start_counts_as_no_answer(window, monkeypatch):
    def cannot_start(*_args, **_kwargs):
        raise OSError("no such program")
    monkeypatch.setattr(trial.subprocess, "Popen", cannot_start)
    assert trial.question(["show"], "matt", None) == CLOSED


def test_a_window_answered_in_time_gives_its_answer(window, monkeypatch):
    monkeypatch.setattr(trial.subprocess, "Popen", lambda *_a, **_k: Window(open_polls=2))
    assert trial.question(["show"], "matt", 60) == KEPT
    assert window == []


def test_a_window_past_its_time_limit_is_closed_and_counts_as_no_answer(window, monkeypatch):
    monkeypatch.setattr(trial.subprocess, "Popen", lambda *_a, **_k: Window(open_polls=100))
    assert trial.question(["show"], "matt", 12) == CLOSED
    assert window == [["systemctl", "--machine=matt@.host", "--user", "stop", "evenkeel-os-restart-question.service"]]


def test_a_window_still_open_when_the_person_logs_out_is_closed(window, monkeypatch):
    monkeypatch.setattr(trial.subprocess, "Popen", lambda *_a, **_k: Window(open_polls=100))
    monkeypatch.setattr(trial, "desktop_user", lambda: None)
    assert trial.question(["show"], "matt", None) == CLOSED


@pytest.mark.parametrize(("words", "settle"), [(["record"], 240), (["record", "--now"], 0)])
def test_record_saves_what_works_now_or_after_the_wait(monkeypatch, capsys, words, settle):
    monkeypatch.setattr(health, "record", lambda wait: 31 if wait == settle else 0)
    assert trial.main(["evenkeel-os-health", *words]) == 0
    assert capsys.readouterr().out == "Saved 31 things that work.\n"


def test_it_runs_as_a_program(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evenkeel-os-health"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(BUILD_FILES / "evenkeel_os_trial.py"), run_name="__main__")
    assert stopped.value.code == USAGE_EXIT
    assert capsys.readouterr().out == trial.USAGE + "\n"
