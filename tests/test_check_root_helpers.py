import inspect
import runpy
import signal
import subprocess

import pytest

CHECK = "build_files/check-root-helpers.py"


def run_check(monkeypatch, answer):
    """Run the build check with every helper replaced by answer(the codes the check expects): exit code, output."""
    def helper_exits(cmd, *_args, **_kwargs):
        expected = inspect.currentframe().f_back.f_locals.get("codes", (1,))     # (1,): root can't share folders
        return subprocess.CompletedProcess(cmd, answer(expected), "", "")
    monkeypatch.setattr(subprocess, "run", helper_exits)
    monkeypatch.setattr(signal, "signal", lambda *_args: None)
    monkeypatch.setattr(signal, "alarm", lambda _seconds: None)
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(CHECK, run_name="__main__")
        raise SystemExit(0)
    return stopped.value.code


def test_helpers_that_refuse_every_hostile_input_pass(monkeypatch, capsys):
    assert run_check(monkeypatch, lambda codes: codes[0]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "Root helpers: 19 hostile inputs refused by every helper, 23 bad hardware rules refused, 11 good ones kept")


def test_a_helper_that_accepts_hostile_input_fails_the_check(monkeypatch, capsys):
    assert run_check(monkeypatch, lambda _codes: 0) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "ERROR: root helper check failed:" in lines
    assert "  - evenkeel-os-tools-admin [''] exited 0, not (2,): it didn't refuse" in lines
