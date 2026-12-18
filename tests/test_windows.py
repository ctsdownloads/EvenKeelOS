import inspect
import re
import signal
import subprocess

import evenkeel_os_ui as ui
import pytest
from evenkeel_os_packages import common, windows
from package_fakes import move_files

PID = 4242
MINUTE_STEP = 70
SECOND_STEP = 1
FLOOD_THRESHOLD_BYTES = 40
KEPT_BYTES = 10


class Process:
    """A started command: still running for a number of checks, then done with its exit code."""

    def __init__(self, checks=0, code=0):
        self.pid, self.checks, self.code, self.returncode = PID, checks, code, None

    def poll(self):
        if self.checks > 0:
            self.checks -= 1
            return None
        self.returncode = self.code
        return self.code

    def wait(self):
        self.returncode = self.code
        return self.code


class Window:
    """The progress window: lines fed to it are kept, and it can be closed by the person."""

    def __init__(self, closed_after=None):
        self.fed, self.finished, self.checks, self.closed_after = [], False, 0, closed_after

    def poll(self):
        self.checks += 1
        return 0 if self.closed_after is not None and self.checks > self.closed_after else None


class Machine:
    """Everything a run of steps touches outside itself: processes, the clock, the window and the kill."""

    def __init__(self):
        self.started, self.processes, self.killed, self.windows_made = [], {}, [], []
        self.now, self.tick, self.window = 1000.0, MINUTE_STEP, None
        self.start_error = None

    def popen(self, cmd, **options):
        self.started.append(cmd)
        if self.start_error:
            raise self.start_error
        return self.processes.get(cmd[-1], Process())

    def sleep(self, seconds):
        self.now += self.tick

    def progress(self, text, options=(ui.PULSATE, ui.NO_CANCEL), title=None):
        self.windows_made.append((text, ui.PULSATE in options, ui.NO_CANCEL not in options))
        return self.window

    def feed(self, bar, *lines):
        bar.fed.extend(lines)

    def finish(self, bar):
        bar.finished = True


@pytest.fixture
def machine(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    state = Machine()
    monkeypatch.setattr(subprocess, "Popen", state.popen)
    monkeypatch.setattr(windows.time, "sleep", state.sleep)
    monkeypatch.setattr(windows.time, "time", lambda: state.now)
    monkeypatch.setattr(windows.os, "killpg", lambda pid, sig: state.killed.append((pid, sig)))
    monkeypatch.setattr(ui, "progress", state.progress)
    monkeypatch.setattr(ui, "feed", state.feed)
    monkeypatch.setattr(ui, "finish", state.finish)
    monkeypatch.setattr(windows, "GUI", False)
    return state


def steps(*words):
    return [(f"Step {word}", ["cmd", word]) for word in words]


def test_quiet_steps_run_one_after_another_without_any_window(commands):
    commands.answer("cmd", "a")
    commands.answer("cmd", "b")
    assert windows.run_steps_quietly("Text", steps("a", "b")) is True
    assert commands.ran == [["cmd", "a"], ["cmd", "b"]]
    assert not windows.BUSY.exists()


def test_quiet_steps_stop_at_the_first_one_that_fails(commands):
    commands.answer("cmd", "a", returncode=1)
    commands.answer("cmd", "b")
    assert windows.run_steps_quietly("Text", steps("a", "b")) is False
    assert commands.ran == [["cmd", "a"]]


def test_a_plain_command_takes_the_runs_text_as_its_label(machine, capsys):
    assert windows.run_steps("Doing it.", [["cmd", "a"]]) is True
    assert capsys.readouterr().out == "Doing it.\n  Doing it.\n"
    assert machine.started == [["cmd", "a"]]


def test_without_a_screen_the_text_and_each_step_are_printed(machine, capsys):
    assert windows.run_steps("Doing it.", steps("a", "b")) is True
    assert capsys.readouterr().out == "Doing it.\n  Step a\n  Step b\n"
    assert machine.started == [["cmd", "a"], ["cmd", "b"]]


def test_the_log_gets_a_heading_and_every_command(machine):
    windows.run_steps("Doing it.", steps("a", "b"))
    lines = common.LOG.read_text().splitlines()
    assert lines[0] == ""
    assert lines[1].startswith("=== ")
    assert lines[1].endswith(" Doing it.")
    assert lines[2:] == ["$ cmd a", "$ cmd b"]
    assert windows.BUSY.read_text() == "Doing it."


def test_the_log_is_added_to_not_replaced(machine):
    common.LOG.write_text("earlier\n")
    windows.run_steps("Doing it.", steps("a"))
    assert common.LOG.read_text().startswith("earlier\n\n=== ")


def test_a_log_that_has_grown_too_big_keeps_only_its_end(machine, monkeypatch):
    monkeypatch.setattr(windows, "LOG_LIMIT", FLOOD_THRESHOLD_BYTES)
    monkeypatch.setattr(windows, "LOG_KEPT", KEPT_BYTES)
    common.LOG.write_text("old " * FLOOD_THRESHOLD_BYTES + "0123456789")
    windows.run_steps("Doing it.", steps("a"))
    assert common.LOG.read_text().startswith("0123456789\n=== ")


def test_a_log_within_the_limit_is_left_whole(machine, monkeypatch):
    monkeypatch.setattr(windows, "LOG_LIMIT", FLOOD_THRESHOLD_BYTES)
    common.LOG.write_text("x" * FLOOD_THRESHOLD_BYTES)
    windows.run_steps("Doing it.", steps("a"))
    assert common.LOG.read_text().startswith("x" * FLOOD_THRESHOLD_BYTES + "\n=== ")


def test_a_failing_step_stops_the_run(machine):
    machine.processes["a"] = Process(code=3)
    assert windows.run_steps("Doing it.", steps("a", "b")) is False
    assert machine.started == [["cmd", "a"]]


def test_a_step_that_cannot_start_is_logged_and_stops_the_run(machine):
    machine.start_error = OSError("no such program")
    assert windows.run_steps("Doing it.", steps("a", "b")) is False
    assert machine.started == [["cmd", "a"]]
    assert common.LOG.read_text().endswith("$ cmd a\nno such program\n")


def test_a_run_with_no_steps_works(machine):
    assert windows.run_steps("Nothing.", []) is True
    assert not machine.started


def test_one_step_shows_a_pulsing_window_and_several_show_percentages(machine, monkeypatch):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window = Window()
    windows.run_steps("One <b>.", [("Only & step", ["cmd", "a"])])
    assert machine.windows_made == [("One <b>.", True, False)]
    assert machine.window.fed == ["# Only &amp; step"]
    machine.window, machine.windows_made = Window(), []
    assert windows.run_steps_or_stop("Two.", steps("a", "b")) == windows.DONE
    assert machine.windows_made == [("Two.", False, True)]
    assert machine.window.fed == ["0", "# Step a", "50", "# Step b"]
    assert machine.window.finished is True


def test_a_window_is_finished_even_after_a_failed_step(machine, monkeypatch):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window = Window()
    machine.processes["a"] = Process(code=1)
    assert windows.run_steps("Doing it.", steps("a", "b")) is False
    assert machine.window.finished is True
    assert machine.window.fed == ["0", "# Step a"]


def test_a_step_that_takes_minutes_says_how_long_it_has_taken(machine, monkeypatch):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window = Window()
    machine.processes["a"] = Process(checks=3)
    windows.run_steps("Doing it.", [("Slow <step>", ["cmd", "a"])])
    assert machine.window.fed == ["# Slow &lt;step&gt;", "# Slow &lt;step&gt;  (1 min so far)",
                                  "# Slow &lt;step&gt;  (2 min so far)", "# Slow &lt;step&gt;  (3 min so far)"]


def test_a_step_that_takes_seconds_says_nothing_about_minutes(machine, monkeypatch):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window, machine.tick = Window(), SECOND_STEP
    machine.processes["a"] = Process(checks=3)
    windows.run_steps("Doing it.", [("Quick", ["cmd", "a"])])
    assert machine.window.fed == ["# Quick"]


def test_a_minute_is_only_said_once(machine, monkeypatch):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window, machine.tick = Window(), MINUTE_STEP // 2
    machine.processes["a"] = Process(checks=3)
    windows.run_steps("Doing it.", [("Slow", ["cmd", "a"])])
    assert machine.window.fed == ["# Slow", "# Slow  (1 min so far)"]


def test_a_closed_window_that_cannot_cancel_lets_the_run_go_on_printing(machine, monkeypatch, capsys):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window = Window(closed_after=0)
    machine.processes["a"] = Process(checks=1)
    assert windows.run_steps("Doing it.", steps("a", "b")) is True
    assert machine.started == [["cmd", "a"], ["cmd", "b"]]
    assert capsys.readouterr().out == "  Step b\n"
    assert machine.window.finished is False


@pytest.mark.parametrize(("checks", "killed"), [(5, [(PID, signal.SIGTERM)]), (1, [])])
def test_a_closed_window_that_can_cancel_stops_the_step_and_the_run(machine, monkeypatch, checks, killed):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window = Window(closed_after=0)
    machine.processes["a"] = Process(checks=checks)
    assert windows.run_steps_or_stop("Doing it.", steps("a", "b")) == windows.STOPPED
    assert machine.started == [["cmd", "a"]]
    assert machine.killed == killed


def test_a_failed_step_in_a_run_with_cancel_ends_it_as_failed_not_stopped(machine, monkeypatch):
    monkeypatch.setattr(windows, "GUI", True)
    machine.window = Window()
    machine.processes["a"] = Process(code=1)
    assert windows.run_steps_or_stop("Doing it.", steps("a", "b")) == windows.FAILED
    assert machine.started == [["cmd", "a"]]


@pytest.fixture
def fedora(monkeypatch):
    monkeypatch.setattr(common, "fedora_version", lambda: "44")


@pytest.mark.parametrize(("log", "reason"), [
    ("Problem: nothing provides libfoo.so.1()(64bit) needed by foo",
     "It needs libfoo.so.1()(64bit), which Fedora 44 does not have. It may be made for a different Fedora version."),
    ("foo : Depends: libbar (>= 2) but it is not installable",
     "It needs libbar, which the Ubuntu box (Ubuntu 24.04) does not have. It may be made for a newer or older Ubuntu."),
    ("foo : Depends: libbaz but it is not going to be installed",
     "It needs libbaz, which the Ubuntu box (Ubuntu 24.04) does not have. It may be made for a newer or older Ubuntu."),
    ("foo : Depends: libq (>= 1) but 0.9 is to be installed",
     "It needs libq, which the Ubuntu box (Ubuntu 24.04) does not have. It may be made for a newer or older Ubuntu."),
    ("E: Unable to correct problems, you have held broken packages. unmet dependencies",
     "It needs parts that the Ubuntu box (Ubuntu 24.04) does not have. It may be made for a newer or older Ubuntu."),
    ("write error: No space left on device", "The disk is full. Free some space, then try again."),
    ("file /usr/bin/x from install of a conflicts with file from package b",
     "It would replace a file that belongs to the system, so it was not added."),
    ("file /x conflicts between attempted installs",
     "It would replace a file that belongs to the system, so it was not added."),
    ("package architecture: different architecture",
     "It is made for a different kind of processor than this computer has."),
    ("Wrong Architecture", "It is made for a different kind of processor than this computer has."),
    ("incompatible architecture", "It is made for a different kind of processor than this computer has."),
    ("Not authorized", "The administrator password was not given, so nothing was changed."),
    ("org.freedesktop.DBus.Error.AccessDenied", "The administrator password was not given, so nothing was changed."),
    ("Authentication failed", "The administrator password was not given, so nothing was changed."),
    ("authentication dismissed", "The administrator password was not given, so nothing was changed."),
    ("Request dismissed", "The administrator password was not given, so nothing was changed."),
    ("no such container: x", "The box is missing or broken."),
    ("Error: container evenkeel-fedora does not exist", "The box is missing or broken."),
    ("cannot find container", "The box is missing or broken."),
])
def test_the_usual_reasons_an_install_fails_are_explained(fedora, log, reason):
    assert windows.explain(log) == reason


@pytest.mark.parametrize("log", ["Could not resolve host: x", "Temporary failure resolving 'x'",
                                 "Name or service not known", "Network is unreachable", "Connection timed out",
                                 "curl error 6", "Failed to download metadata", "cannot download x", "TLS handshake"])
def test_a_network_failure_is_explained(fedora, log):
    assert windows.explain(log) == "It could not reach the internet. Check the connection, then try again."


@pytest.mark.parametrize("log", ["", "something odd happened", "a file conflicts"])
def test_an_unknown_reason_gives_nothing(fedora, log):
    assert windows.explain(log) == ""


@pytest.mark.parametrize(("log", "first"), [
    ("could not resolve\nnothing provides x", "It needs x, which Fedora 44"),
    ("no space left on device\nnothing provides x", "It needs x, which Fedora 44"),
    ("curl error\nNo space left on device", "The disk is full."),
    ("not authorized\ncould not resolve", "It could not reach the internet."),
    ("depends: y but it is not installable\nunmet dependencies\nnothing provides z", "It needs z, which Fedora 44"),
])
def test_the_first_reason_in_the_order_wins(fedora, log, first):
    assert windows.explain(log).startswith(first)


def test_the_stand_in_progress_window_takes_what_the_real_one_takes():
    stand_in = inspect.signature(Machine.progress).parameters.keys() - {"self"}
    assert stand_in == inspect.signature(ui.progress).parameters.keys()


def test_a_note_goes_into_the_log_with_its_date(machine):
    common.LOG.write_text("earlier\n")
    windows.log_note("a note")
    assert re.fullmatch(r"earlier\n\n=== \d{4}-\d\d-\d\d \d\d:\d\d:\d\d a note\n", common.LOG.read_text())


def test_a_note_the_log_cant_take_is_shown_in_the_terminal_instead(machine, monkeypatch, capsys):
    monkeypatch.setattr(common, "CACHE", common.LOG / "not-a-folder")
    common.LOG.write_text("")
    windows.log_note("a note")
    shown = capsys.readouterr().err
    assert re.match(r"=== \d{4}-\d\d-\d\d \d\d:\d\d:\d\d a note \(not saved to .*last\.log: ", shown)
