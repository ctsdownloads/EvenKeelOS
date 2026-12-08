import runpy
import subprocess
import sys

import pytest

REAL = subprocess.run, subprocess.Popen     # taken before the tests' stand-ins: this check runs the real program


def use_real_commands(monkeypatch):
    monkeypatch.setattr(subprocess, "run", REAL[0])
    monkeypatch.setattr(subprocess, "Popen", REAL[1])


def test_the_dialog_program_answers_like_zenity_and_no_tool_runs_zenity_directly(monkeypatch, capsys):
    use_real_commands(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["check-dialogs.py", "build_files", "build_files/evenkeel-os-dialog"])
    runpy.run_path("build_files/check-dialogs.py", run_name="__main__")
    assert capsys.readouterr().out.startswith("Tool windows show inside Wheelhouse:")


def test_a_tool_that_runs_zenity_directly_is_named(monkeypatch, capsys, tmp_path):
    use_real_commands(monkeypatch)
    folder = tmp_path / "build_files"
    (folder / "evenkeel_os_packages").mkdir(parents=True)
    for name in ("evenkeel_os_ui.py", "evenkeel-os-tools", "evenkeel-os-update", "evenkeel-os-dialog-lib.sh"):
        (folder / name).write_text("")
    (folder / "evenkeel-os-codecs").write_text('zenity --info --text="hi"\n')
    monkeypatch.setattr(sys, "argv", ["check-dialogs.py", str(folder), "build_files/evenkeel-os-dialog"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path("build_files/check-dialogs.py", run_name="__main__")
    assert stopped.value.code == 1
    assert "evenkeel-os-codecs:1 runs zenity directly" in capsys.readouterr().out
