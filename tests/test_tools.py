import sys
import time
import types

import evenkeel_os_jobs
import evenkeel_os_ui
import pytest
from tool_fakes import everywhere, module_of, setup_tool, tools

USAGE_SHOWN = 2
VPN_EXIT = 3


@pytest.fixture
def commands_line(monkeypatch):
    """The jobs the command line can start, replaced by notes of how they were called; no window."""
    called = []
    everywhere(monkeypatch, "GUI", False)
    monkeypatch.setattr(evenkeel_os_ui, "TITLE", "Wheelhouse")
    for name in ("setup_checklist_at_first_login", "guide_at_login", "rolled_back_note", "settings_note", "unlock_note",
                 "restart_question", "sleep_window"):
        monkeypatch.setattr(module_of(name), name, lambda *args, job=name, **kw: called.append((job, args, kw)) or job)
    monkeypatch.setattr(tools, "TOOLS", [("alpha", "Alpha tool", "Does alpha", lambda: "alpha ran"),
                                         ("beta", "Beta tool", "Does beta", lambda: "beta ran")])
    return called


def test_run_command_starts_the_setup_checklist_at_first_login(commands_line):
    assert tools.run_command(["setup", "--first-login"]) == "setup_checklist_at_first_login"
    assert commands_line == [("setup_checklist_at_first_login", (), {})]


def test_run_command_installs_brave_for_webcam_control_though_it_is_not_in_the_tool_list(commands_line, monkeypatch):
    monkeypatch.setattr(tools, "UNLISTED_TOOLS", [("install-brave", "Webcam Control", "", lambda: "brave")])
    assert tools.run_command(["install-brave"]) == "brave"
    assert evenkeel_os_ui.TITLE == "Webcam Control"
    assert "install-brave" not in [key for key, *_rest in tools.TOOLS]


def test_run_command_starts_the_guide_at_login(commands_line):
    assert tools.run_command(["guide", "--first-login"]) == "guide_at_login"


LARGER_NOTE = 2


@pytest.mark.parametrize("larger", ["rolled_back_note", "settings_note", "unlock_note"])
def test_run_command_gives_the_largest_of_the_notes(commands_line, monkeypatch, larger):
    for name in ("rolled_back_note", "settings_note", "unlock_note"):
        monkeypatch.setattr(module_of(name), name, lambda name=name: LARGER_NOTE if name == larger else 0)
    assert tools.run_command(["rolled-back", "--at-login"]) == LARGER_NOTE


def test_run_command_asks_the_restart_question(commands_line):
    assert tools.run_command(["restart-question", "update", "last"]) == "restart_question"
    assert commands_line == [("restart_question", ("update", "last"), {})]


def test_run_command_offers_the_sleep_test(commands_line):
    assert tools.run_command(["sleep-offer", "update"]) == "sleep_window"
    assert commands_line == [("sleep_window", ("sleep-offer", ["update"]), {})]


def test_run_command_runs_a_tool_by_name_under_its_own_title(commands_line):
    assert tools.run_command(["alpha"]) == "alpha ran"
    assert evenkeel_os_ui.TITLE == "Alpha tool"
    assert tools.run_command(["beta"]) == "beta ran"
    assert evenkeel_os_ui.TITLE == "Beta tool"


@pytest.mark.parametrize("args", [[], ["nope"], ["restart-question", "update", "middle"], ["alpha", "beta"],
                                  ["setup"]])
def test_run_command_shows_the_usage_text_for_anything_else(commands_line, capsys, args):
    assert tools.run_command(args) == USAGE_SHOWN
    assert capsys.readouterr().out == tools.__doc__ + "\n"


def test_main_with_arguments_runs_the_command(commands_line):
    assert tools.main(["evenkeel-os-tools", "alpha"]) == "alpha ran"
    assert tools.main(["evenkeel-os-tools", "nope", "more"]) == USAGE_SHOWN


def test_main_without_arguments_picks_a_tool(commands_line, screen):
    screen.picks = [1, None]
    assert tools.main(["evenkeel-os-tools"]) == "beta ran"
    assert screen.picked[0][2] == [["Alpha tool", "Does alpha"], ["Beta tool", "Does beta"]]
    assert tools.main(["evenkeel-os-tools"]) == 1


@pytest.mark.parametrize("which", ["brave", "chrome"])
def test_the_command_line_installs_each_browser_though_neither_is_in_the_tool_list(monkeypatch, which):
    monkeypatch.setattr(setup_tool, "install_browser", lambda picked: f"installed {picked}")
    assert tools.run_command([f"install-{which}"]) == f"installed {which}"
    assert evenkeel_os_ui.TITLE == "Webcam Control"


def test_the_tools_list_takes_each_jobs_name_and_line_from_evenkeel_os_jobs():
    assert [(key, name, about) for key, name, about, _fn in tools.TOOLS] == [
        (key, *evenkeel_os_jobs.JOBS[key]) for key, *_rest in tools.TOOLS]
    assert {key for key, *_rest in tools.TOOLS} == set(evenkeel_os_jobs.JOBS)


def test_the_guide_at_login_opens_wheelhouse_on_the_welcome_page(monkeypatch):
    opened = []
    everywhere(monkeypatch, "GUI", True)
    monkeypatch.setattr(evenkeel_os_jobs, "GUIDE_HIDDEN", types.SimpleNamespace(exists=lambda: False))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    monkeypatch.setattr(tools, "checklist_open", lambda: False)
    monkeypatch.setitem(sys.modules, "evenkeel_os_panel", types.SimpleNamespace(
        LOGIN_WELCOME="welcome page", open_window=lambda page: opened.append(page) or 0))
    assert tools.guide_at_login() == 0
    assert opened == ["welcome page"]


def test_main_with_a_page_or_nothing_opens_wheelhouse_on_that_page_or_home(monkeypatch):
    opened = []
    everywhere(monkeypatch, "GUI", True)
    monkeypatch.setitem(sys.modules, "evenkeel_os_panel", types.SimpleNamespace(
        open_window=lambda page: opened.append(page) or 0))
    assert tools.main(["evenkeel-os-tools"]) == 0
    assert tools.main(["evenkeel-os-tools", "--page=look"]) == 0
    assert opened == ["home", "look"]


def test_get_a_vpn_runs_install_package_file_and_passes_on_its_exit_code(commands):
    commands.answer(tools.PACKAGES_PROGRAM, "vpn", returncode=VPN_EXIT)
    assert tools.get_vpn() == VPN_EXIT


def test_the_checklist_opens_install_package_file_then_asks_again(screen, commands):
    commands.answer(tools.PACKAGES_PROGRAM, "install")
    screen.answers = ["extra", "cancel"]
    setup_tool.apps_step("w")
    assert commands.ran == [[tools.PACKAGES_PROGRAM, "install"]]
    assert screen.asked[1][0].startswith("Install Package File is open. Cancel it when you're done looking.")


@pytest.mark.parametrize(("cmdline", "is_open"), [(f"{tools.TOOLS_PROGRAM}\0setup\0--first-login\0", True),
                                                   (f"{tools.TOOLS_PROGRAM}\0setup\0", False)])
def test_the_checklist_from_login_is_open_while_a_program_of_this_user_runs_it(monkeypatch, tmp_path, cmdline,
                                                                               is_open):
    (tmp_path / "self").mkdir()
    (tmp_path / "42").mkdir()
    (tmp_path / "42" / "cmdline").write_bytes(cmdline.encode())
    monkeypatch.setattr(tools, "Path", lambda path: tmp_path if path == "/proc" else pytest.fail(path))
    assert tools.checklist_open() is is_open
