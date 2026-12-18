import ast
import runpy
import sys
import tempfile
from pathlib import Path

import evenkeel_os_tool_notes
import evenkeel_os_tool_tests
import evenkeel_os_trial
import evenkeel_os_ui
import pytest
from shell_stand_ins import BUILD_FILES

CHECK = str(BUILD_FILES / "check-restart-question.py")


@pytest.fixture
def check(monkeypatch, tmp_path):
    """The build check, run on this repository's files; what it changes is put back afterwards."""
    monkeypatch.setattr(evenkeel_os_ui, "GUI", True)      # its own made-up zenity answers every window
    monkeypatch.setattr(evenkeel_os_tool_notes, "GUI", True)     # also when another test loaded it without a desktop
    monkeypatch.setattr(evenkeel_os_ui, "zenity", evenkeel_os_ui.zenity)      # the check replaces it: put back
    monkeypatch.setattr(tempfile, "mkdtemp", lambda: str(tmp_path))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(sys, "path", list(sys.path))
    for name in ("notify", "RESTART_QUESTION"):     # the check replaces these: put back
        monkeypatch.setattr(evenkeel_os_tool_notes, name, getattr(evenkeel_os_tool_notes, name))
    monkeypatch.setattr(sys, "argv", [CHECK, str(BUILD_FILES)])
    return lambda: runpy.run_path(CHECK, run_name="__main__")


def test_the_restart_question_build_check_passes_on_this_repository(check, capsys):
    check()
    assert capsys.readouterr().out.startswith("Restart question: every after-login test and real problem")


def test_after_login_tests_that_arent_the_trials_stop_the_build(check, monkeypatch):
    monkeypatch.setattr(evenkeel_os_tool_tests, "AFTER_LOGIN_TESTS", ("sound",))
    with pytest.raises(SystemExit) as stopped:
        check()
    assert "Wheelhouse's after-login tests ('sound',) aren't the trial's" in str(stopped.value.code)


def test_every_name_the_check_reads_or_replaces_in_the_job_files_is_there():
    tree = ast.parse(Path(CHECK).read_text(encoding="utf-8"))
    modules = {"notes": evenkeel_os_tool_notes, "rollback_tests": evenkeel_os_tool_tests}
    used = {(n.value.id, n.attr) for n in ast.walk(tree)
            if isinstance(n, ast.Attribute) and getattr(n.value, "id", None) in modules}
    assert {("notes", "notify"), ("notes", "RESTART_QUESTION"), ("rollback_tests", "ROLLBACK_TESTS")} <= used
    assert {(module, name) for module, name in used if not hasattr(modules[module], name)} == set()


def test_a_countdown_that_isnt_two_minutes_stops_the_build(check, monkeypatch):
    monkeypatch.setattr(evenkeel_os_trial, "COUNTDOWN", 60)
    with pytest.raises(SystemExit) as stopped:
        check()
    assert stopped.value.code == "ERROR: restart question: the countdown is 60 seconds, not 120"
