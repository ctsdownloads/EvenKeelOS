"""What the tests of Wheelhouse's jobs share: the job files, the program that starts them, and the made-up screen."""
import evenkeel_os_tool_common as common_tool
import evenkeel_os_tool_disk as disk_tool
import evenkeel_os_tool_firmware as firmware_tool
import evenkeel_os_tool_notes as notes_tool
import evenkeel_os_tool_problems as problems_tool
import evenkeel_os_tool_setup as setup_tool
import evenkeel_os_tool_tests as tests_tool
import evenkeel_os_tool_updates as updates_tool
import evenkeel_os_ui
import pytest
from fake_screen import Screen

tools = evenkeel_os_ui.load_program("/usr/bin/evenkeel-os-tools", "tools")
JOB_FILES = (tools, common_tool, disk_tool, firmware_tool, notes_tool, problems_tool, setup_tool, tests_tool,
             updates_tool)
ROOM = (150 * firmware_tool.BYTES_PER_MB, 268 * firmware_tool.BYTES_PER_MB, 1000 * firmware_tool.BYTES_PER_MB)
SCREEN_PARTS = ("say", "ask", "ask_default_no", "notify", "offer_restart", "run_with_progress", "password",
                "pick_from_list")


def everywhere(monkeypatch, name, value):
    """Give this name its value in every job file that has it, as each takes its own copy of say, GUI and the like."""
    for module in JOB_FILES:
        if hasattr(module, name):
            monkeypatch.setattr(module, name, value)


# Each function by the job file it's written in, taken before any test replaces one.
WRITTEN_IN = {name: m for m in JOB_FILES for name, value in vars(m).items()
              if callable(value) and getattr(value, "__module__", None) == m.__name__}


def module_of(name):
    """The job file a function is written in."""
    return WRITTEN_IN[name]


@pytest.fixture
def screen(monkeypatch):
    """A made-up screen in place of every window the jobs open."""
    shown = Screen()
    for name in SCREEN_PARTS:
        everywhere(monkeypatch, name, getattr(shown, name))
    return shown


def version(name, **fields):
    """A system version as rpm-ostree lists it."""
    return {"checksum": name, "serial": 0, "timestamp": 100, "name": name, **fields}


def day(deployment, other=None):
    return f"[{deployment['name']}]"


def dated_by_name(monkeypatch):
    """Updates are on, no pause, and every date shows as the name of the version it belongs to."""
    monkeypatch.setattr(updates_tool, "updates_on", lambda: True)
    monkeypatch.setattr(updates_tool, "paused_until", lambda: None)
    monkeypatch.setattr(updates_tool, "when", day)
