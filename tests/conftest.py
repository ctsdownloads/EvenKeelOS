"""Tests load the repository's own files: programs the code expects in /usr come from build_files instead."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import shell_stand_ins
from shell_stand_ins import BUILD_FILES

pytest_plugins = ["installer_fakes", "tool_fakes"]     # the installer tests' fixtures; the Wheelhouse jobs' screen

ISO_SRC = BUILD_FILES.parent / "iso" / "src"
KEPT_MODULES = {"evenkeel_os_health", "evenkeel_os_ui"}     # imported below; ui carries the swap to repo programs
OWN_MODULES = ["panel", *(p.stem for p in BUILD_FILES.glob("evenkeel_os_*.py") if p.stem not in KEPT_MODULES),
               *(f"evenkeel_os_packages.{p.stem}" for p in BUILD_FILES.glob("evenkeel_os_packages/*.py")),
               "evenkeel_os_packages"]     # loaded afresh for each Wheelhouse test, so none keeps an old toolkit
sys.path.insert(0, str(BUILD_FILES))
os.environ["LC_ALL"] = "C.UTF-8"        # dates and numbers come out the same whatever this computer's language

import evenkeel_os_health  # noqa: E402  # after the path above
import evenkeel_os_ui  # noqa: E402
import panel_fakes  # noqa: E402

installed_program = evenkeel_os_ui.load_program


def repo_program(path, name):
    found = [p for root in (BUILD_FILES, ISO_SRC) for p in root.rglob(Path(path).name)
             if not {"windows-data", "__pycache__"} & set(p.parts)]
    if len(found) != 1:
        raise FileNotFoundError(f"{path}: {len(found)} copies in build_files and iso/src, not one")
    return installed_program(found[0], name)


evenkeel_os_ui.load_program = repo_program


class FakeCommands:
    """Stands in for subprocess.run: answers each command from the answers given, and keeps what was asked."""

    def __init__(self):
        self.ran = []
        self.answers = []

    def answer(self, *words, returncode=0, stdout="", stderr="", error=None):
        """Answer a command that starts with these words; with error, raise it instead of answering."""
        self.answers.append((list(words), error or subprocess.CompletedProcess(words, returncode, stdout, stderr)))

    def __call__(self, cmd, *_args, **_kwargs):
        cmd = [str(word) for word in cmd]
        self.ran.append(cmd)
        for words, result in reversed(self.answers):
            if cmd[:len(words)] == words:
                if isinstance(result, Exception):
                    raise result
                return result
        raise AssertionError(f"a real command would have run: {cmd}")


@pytest.fixture(autouse=True)
def commands(monkeypatch):
    """No test runs a real command: each one that is run has to be given an answer first."""
    fake = FakeCommands()
    fake.answer("gsettings", "get", *evenkeel_os_ui.TEXT_SIZE, stdout="1.0\n")     # text at its normal size
    monkeypatch.setattr(subprocess, "run", fake)
    monkeypatch.setattr(subprocess, "Popen", fake)
    return fake


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A shell Sandbox in the test's own folder; its programs need the real subprocess functions back."""
    monkeypatch.setattr(subprocess, "run", shell_stand_ins.REAL)
    monkeypatch.setattr(subprocess, "Popen", shell_stand_ins.REAL_POPEN)
    return shell_stand_ins.Sandbox(tmp_path)


@pytest.fixture
def open_folder():
    """A folder everyone can look into, like /etc (pytest's own are private to the user running the tests)."""
    with tempfile.TemporaryDirectory(dir="/tmp") as made:
        os.chmod(made, 0o755)
        yield Path(made)


@pytest.fixture
def refused(capsys):
    """Calls something that must stop the helper with exit code 1; gives what it said."""
    def call(function, *args):
        with pytest.raises(SystemExit) as stopped:
            function(*args)
        assert stopped.value.code == 1
        return capsys.readouterr().out.strip()
    return call


@pytest.fixture
def computer(monkeypatch, tmp_path):
    """A made-up computer: the health code looks for its files under tmp_path."""
    monkeypatch.setattr(evenkeel_os_health, "ROOT", tmp_path)
    return tmp_path


@pytest.fixture
def panel(monkeypatch):
    """The Wheelhouse window's module on a toolkit that notes every call, with EvenKeelOS's own modules afresh."""
    panel_fakes.install_toolkit(monkeypatch)
    with panel_fakes.fresh_modules(OWN_MODULES):
        yield evenkeel_os_ui.load_program("build_files/evenkeel_os_panel.py", "panel")
