import sys
import types

import coverage
import pytest

import evenkeel_os_ui

SCRIPT = "build_files/check-example.py"
PYPROJECT = '[tool.house-rules]\nno-tests = []\n'
DIFF = f"+++ b/{SCRIPT}\n@@ -1,0 +2,2 @@\n+tested = 1\n+untested = 2\n"
UNTESTED_LINE = 3


def run_check(monkeypatch, commands, tmp_path, not_run, path=SCRIPT):
    """Runs check-tests.py on a pull request that adds two lines to path, of which the lines not_run have no test."""
    (tmp_path / "build_files").mkdir()
    (tmp_path / path).write_text("import os\ntested = 1\nuntested = 2\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["check-tests.py", "origin/main"])
    monkeypatch.setattr(coverage, "Coverage", lambda: types.SimpleNamespace(
        load=lambda: None, analysis2=lambda _path: ("", [], [], not_run, "")))
    commands.answer("git", "show", stdout=PYPROJECT)
    commands.answer("git", "diff", stdout=DIFF.replace(SCRIPT, path))
    commands.answer(sys.executable, stdout=path)
    with pytest.raises(SystemExit) as stopped:
        evenkeel_os_ui.load_program("build_files/check-tests.py", "check_tests")
    return stopped.value.code


def test_a_changed_line_in_a_check_script_that_no_test_runs_is_reported(monkeypatch, commands, tmp_path, capsys):
    assert run_check(monkeypatch, commands, tmp_path, [UNTESTED_LINE]) == 1
    assert capsys.readouterr().out == f"{SCRIPT}:{UNTESTED_LINE}: changed line that no test runs\n1 problems\n"


def test_changed_lines_in_a_check_script_that_a_test_runs_are_not_reported(monkeypatch, commands, tmp_path, capsys):
    assert run_check(monkeypatch, commands, tmp_path, []) == 0
    assert capsys.readouterr().out == "Every changed line is run by a test.\n"


def test_a_changed_line_in_a_check_script_with_an_underscore_name_is_reported_too(
        monkeypatch, commands, tmp_path, capsys):
    path = "build_files/check_example.py"
    assert run_check(monkeypatch, commands, tmp_path, [UNTESTED_LINE], path) == 1
    assert capsys.readouterr().out.startswith(f"{path}:{UNTESTED_LINE}: ")
