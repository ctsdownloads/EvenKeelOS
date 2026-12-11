import runpy
import sys
import tempfile

import evenkeel_os_ui
from shell_stand_ins import BUILD_FILES

CHECK = str(BUILD_FILES / "check-restart-question.py")


def test_the_restart_question_build_check_passes_on_this_repository(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(evenkeel_os_ui, "GUI", True)      # its own made-up zenity answers every window
    for name in ("zenity", "TITLE", "ICON"):        # the check and the tools script it loads change these: put back
        monkeypatch.setattr(evenkeel_os_ui, name, getattr(evenkeel_os_ui, name))
    monkeypatch.setattr(tempfile, "mkdtemp", lambda: str(tmp_path))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", [CHECK, str(BUILD_FILES / "evenkeel-os-tools"), str(BUILD_FILES)])
    runpy.run_path(CHECK, run_name="__main__")
    assert capsys.readouterr().out.startswith("Restart question: every after-login test and real problem")

