"""Automatic updates stay quiet: a note only after failures on 3 days, once retries had their chance, once a day."""
import os
import runpy
import time

import evenkeel_os_health as health
import evenkeel_os_ui as ui
import pytest
from shell_stand_ins import BUILD_FILES
from tool_fakes import notes_tool

DAY = 86400
TWICE = 2
USAGE_ERROR = 2
NOW = int(time.mktime((2026, 12, 9, 12, 0, 0, 0, 0, -1)))      # noon, so hours either side stay on the same day
NOTED = [NOW - 3 * DAY - 60, NOW - 2 * DAY, NOW - DAY, NOW - 1200]
stuck = ui.load_program("/usr/libexec/evenkeel-os-updates-stuck", "stuck")


class Computer:
    """The log, services and note windows as the program sees them; notes what it started."""

    def __init__(self, root):
        self.failed, self.told = (root / p.lstrip("/") for p in (stuck.FAILED, stuck.TOLD))
        self.failed.parent.mkdir(parents=True, exist_ok=True)
        self.log_answers = True
        self.worked_at, self.states, self.note_rc = 0, "inactive\ninactive\n", 0
        self.timer, self.notes = [], []

    def __call__(self, cmd):
        if cmd[0] == "journalctl" and not self.log_answers:
            return stuck.NO_ANSWER, ""
        if cmd[0] == "journalctl":
            since = next(int(a.split("@")[1]) for a in cmd if a.startswith("--since="))
            return (0, stuck.WORKED) if self.worked_at >= since else (1, "")
        if cmd[:2] == ["systemctl", "show"]:
            return 0, self.states
        if cmd[0] == "systemctl":
            assert cmd[2:] == ["--no-block", stuck.TIMER]
            self.timer.append(cmd[1])
            return 0, ""
        self.notes.append(cmd)
        return self.note_rc, ""

    def set_tries(self, tries):
        self.failed.write_text("".join(f"{t}\n" for t in tries))

    def tries(self):
        return [int(w) for w in self.failed.read_text().split()]


@pytest.fixture
def pc(computer, monkeypatch):
    """Failures on 4 days, the last 20 minutes ago; matt on the screen."""
    fake = Computer(computer)
    monkeypatch.setenv("SERVICE_RESULT", "exit-code")
    monkeypatch.setattr(stuck.trial, "desktop_user", lambda: ("matt", "1000", "wayland-0"))
    monkeypatch.setattr(health, "command_output", fake)
    monkeypatch.setattr(time, "time", lambda: NOW + 0.5)
    fake.set_tries(NOTED)
    return fake


def test_the_first_failure_of_a_day_is_noted_and_the_timer_starts(pc):
    pc.set_tries(NOTED[:3])
    assert stuck.main(["count"]) == 0
    assert stuck.main(["count"]) == 0
    assert pc.tries() == [*NOTED[:3], NOW]
    assert pc.timer == ["start", "start"]
    assert pc.notes == []


def test_the_first_failure_ever_starts_the_count(pc):
    pc.failed.unlink()
    stuck.count()
    assert pc.tries() == [NOW]
    stuck.tell()
    assert pc.notes == []


def test_an_update_that_worked_before_this_failure_starts_the_count_again(pc):
    pc.told.write_text("")
    pc.worked_at = NOW - DAY + 60
    stuck.count()
    assert pc.tries() == [NOW]
    assert not pc.told.exists()


def test_the_pause_after_an_undo_starts_the_count_again(pc, monkeypatch):
    pc.told.write_text("")
    monkeypatch.setenv("SERVICE_RESULT", "exec-condition")
    stuck.count()
    assert not pc.failed.exists()
    assert not pc.told.exists()
    assert pc.timer == []


@pytest.mark.parametrize("result", ["success", "", "start-limit-hit"])
def test_nothing_is_noted_unless_the_run_failed(pc, monkeypatch, result):
    pc.set_tries(NOTED[:3])
    monkeypatch.setenv("SERVICE_RESULT", result)
    stuck.count()
    assert pc.tries() == NOTED[:3]
    assert pc.timer == []


@pytest.mark.parametrize("result", ["oom-kill", "watchdog", "resources", "protocol"])
def test_other_failures_are_noted(pc, monkeypatch, result):
    pc.set_tries([])
    monkeypatch.setenv("SERVICE_RESULT", result)
    stuck.count()
    assert pc.tries() == [NOW]


def test_the_person_on_screen_is_told_once_a_day(pc, monkeypatch):
    assert stuck.main(["tell"]) == 0
    cmd = pc.notes[0]
    assert cmd[:3] == ["systemd-run", "--machine=matt@.host", "--user"]
    assert cmd[-2:] == ["/usr/bin/evenkeel-os-tools", "updates-stuck"]
    assert "--setenv=WAYLAND_DISPLAY=wayland-0" in cmd
    os.utime(pc.told, (NOW, NOW))
    stuck.tell()
    assert len(pc.notes) == 1
    pc.set_tries([*NOTED, NOW + DAY - 1200])
    monkeypatch.setattr(time, "time", lambda: NOW + DAY + 60)
    stuck.tell()
    assert len(pc.notes) == TWICE


def test_an_update_that_worked_ends_the_count_and_the_timer(pc):
    pc.worked_at = NOW - 60
    stuck.tell()
    assert pc.notes == []
    assert not pc.failed.exists()
    assert pc.timer == ["stop"]


def test_a_log_that_cant_be_read_tells_nothing_and_forgets_nothing(pc):
    pc.log_answers = False
    stuck.tell()
    assert pc.notes == []
    assert pc.tries() == NOTED


@pytest.mark.parametrize("tries", [
    [NOW - 5 * DAY, NOW - 1200],                                   # only 2 days
    [NOW - 2 * DAY, NOW - DAY, NOW - 1200],                        # under 3 days
    [NOW - 5 * DAY, NOW - 4 * DAY, NOW - 3 * DAY, NOW - DAY],      # none today: skipped, or turned off
    [*NOTED[:3], NOW - 600],                                       # a retry may still work
    [*NOTED[:3], NOW + 5 * DAY],                                   # noted while the clock was wrong
])
def test_quiet(pc, tries):
    pc.set_tries(tries)
    stuck.tell()
    assert pc.notes == []
    assert pc.failed.exists()


def test_an_update_still_running_gets_longer(pc):
    pc.states = "activating\ninactive\n"
    stuck.tell()
    assert pc.notes == []
    pc.set_tries([*NOTED[:3], NOW - 2 * 3600])
    stuck.tell()
    assert len(pc.notes) == 1


def test_nobody_on_screen_or_a_window_that_cant_open_is_tried_again(pc, monkeypatch):
    monkeypatch.setattr(stuck.trial, "desktop_user", lambda: None)
    stuck.tell()
    assert pc.notes == []
    monkeypatch.setattr(stuck.trial, "desktop_user", lambda: ("matt", "1000", "wayland-0"))
    pc.note_rc = 1
    stuck.tell()
    stuck.tell()
    assert len(pc.notes) == TWICE
    assert not pc.told.exists()


def test_a_told_time_later_than_now_doesnt_silence_it(pc):
    pc.told.write_text("")
    os.utime(pc.told, (NOW + 30 * DAY, NOW + 30 * DAY))
    stuck.tell()
    assert len(pc.notes) == 1


@pytest.mark.parametrize("args", [[], ["everything"], ["count", "tell"]])
def test_anything_else_gives_the_usage(args, capsys):
    assert stuck.main(args) == USAGE_ERROR
    assert capsys.readouterr().out.startswith("Usage:")


def test_the_note_opens_updates_only_when_asked(monkeypatch):
    opened = []
    monkeypatch.setattr(notes_tool.ui, "launch", opened.append)
    monkeypatch.setattr(notes_tool.ui, "ask", lambda *a, **k: "ok")
    assert notes_tool.updates_stuck() == 0
    assert opened == [["/usr/bin/evenkeel-os-tools", "--page=updates"]]
    monkeypatch.setattr(notes_tool.ui, "ask", lambda *a, **k: None)
    notes_tool.updates_stuck()
    assert len(opened) == 1


def test_it_runs_as_a_program(monkeypatch):
    monkeypatch.setattr("sys.argv", ["evenkeel-os-updates-stuck"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(BUILD_FILES / "evenkeel-os-updates-stuck"), run_name="__main__")
    assert stopped.value.code == USAGE_ERROR
