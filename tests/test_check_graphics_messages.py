"""The build check for the graphics drivers' failure messages, on made-up driver files."""
import lzma
import runpy
import sys

import evenkeel_os_ui
import pytest
from shell_stand_ins import BUILD_FILES

PROGRAM = BUILD_FILES / "check-graphics-messages.py"
check = evenkeel_os_ui.load_program("build_files/check-graphics-messages.py", "check_graphics_messages")


@pytest.fixture
def modules(tmp_path):
    for driver, messages in check.MESSAGES.items():
        (tmp_path / f"{driver}.ko.xz").write_bytes(lzma.compress("\0".join(messages).encode()))
    (tmp_path / "libmutter-51.so.0").write_text("\0".join(check.MUTTER))
    return tmp_path


def test_drivers_with_every_message_pass(modules, capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["check-graphics-messages.py", str(modules), str(BUILD_FILES), str(modules)])
    runpy.run_path(str(PROGRAM), run_name="__main__")
    assert "still log every message" in capsys.readouterr().out


def test_a_missing_driver_and_a_changed_message_are_named(modules):
    (modules / "xe.ko.xz").unlink()
    (modules / "libmutter-51.so.0").unlink()
    (modules / "i915.ko.xz").write_bytes(lzma.compress(b"Failed to initialize GPU, declaring it wedged!"))
    with pytest.raises(SystemExit) as stop:
        check.main([str(modules), str(BUILD_FILES), str(modules)])
    assert "libmutter isn't in" in str(stop.value)
    assert "the xe driver isn't in" in str(stop.value) and "i915 doesn't say 'Failed to re-init" in str(stop.value)


def test_a_message_the_trial_check_misses_is_named(modules, monkeypatch):
    monkeypatch.setattr(check, "PATTERNS", [])
    assert any("doesn't notice" in problem for problem in check.problems(modules, modules))
