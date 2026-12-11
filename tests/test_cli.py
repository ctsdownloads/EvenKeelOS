import fcntl
import shutil
import types

import evenkeel_os_ui as ui
import pytest
from evenkeel_os_packages import (
    after_restart,
    artcraft,
    boxes,
    cli,
    common,
    install_file,
    launchers,
    login_apps,
    remove_apps,
    vpn,
    windows,
    windows_file,
    zoom,
)
from package_fakes import move_files, stub
from panel_fakes import recorder

USAGE_SHOWN = 2
LOCK_BUSY = 1
CODES = {"check": 11, "check-windows": 12, "update": 13, "repair": 14, "install": 15, "login": 16, "windows": 17,
         "vpn pick": 18, "vpn install": 19, "remove": 20, "zoom": 21, "zoom without offer": 22, "repair broken": 23}


class Calls:
    """The commands the entry point can run: each is noted with what it was given, and answers its own number."""

    def __init__(self):
        self.seen = []


def flock_without_waiting(lock, how):
    """flock for the locked commands: a lock another run holds is refused at once, and waiting for it fails."""
    if not how & fcntl.LOCK_NB:
        raise AssertionError("waited for another run to let go of the lock")
    fcntl.flock(lock, how)


@pytest.fixture
def calls(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    monkeypatch.setattr(cli, "GUI", False)
    monkeypatch.setattr(cli, "fcntl", types.SimpleNamespace(
        LOCK_EX=fcntl.LOCK_EX, LOCK_NB=fcntl.LOCK_NB, flock=flock_without_waiting))
    monkeypatch.setattr(ui, "TITLE", "unchanged")
    noted = Calls()
    stub(monkeypatch, cli, check=recorder(noted.seen, "check", CODES))
    stub(monkeypatch, windows_file, check=recorder(noted.seen, "check-windows", CODES),
         open_file=recorder(noted.seen, "windows", CODES))
    stub(monkeypatch, after_restart, pending=[], boxes_missing_helpers=[],
         after_restart=lambda: noted.seen.append(("after_restart", (), {})))
    stub(monkeypatch, launchers, launchers_to_fix=[])
    stub(monkeypatch, login_apps, app_login_files_to_fix=[], login=recorder(noted.seen, "login", CODES))
    stub(monkeypatch, artcraft, update_due=False, update=recorder(noted.seen, "update", CODES))
    stub(monkeypatch, zoom, open_link=recorder(noted.seen, "zoom", CODES),
         open_link_without_offer=recorder(noted.seen, "zoom without offer", CODES))
    stub(monkeypatch, boxes, repair_command=recorder(noted.seen, "repair", CODES),
         repair_broken_command=recorder(noted.seen, "repair broken", CODES))
    stub(monkeypatch, install_file, install=recorder(noted.seen, "install", CODES))
    stub(monkeypatch, remove_apps, remove=recorder(noted.seen, "remove", CODES))
    stub(monkeypatch, vpn, pick=recorder(noted.seen, "vpn pick", CODES),
         install=recorder(noted.seen, "vpn install", CODES), load={"mullvad": {}})
    return noted


def invoke(*words):
    return cli.main(["evenkeel-os-packages", *words])


def busy():
    return windows.BUSY.read_text() if windows.BUSY.exists() else None


@pytest.mark.parametrize("words", [(), ("bogus",), ("check",), ("zoom",), ("windows",), ("check-windows",)])
def test_a_missing_or_unknown_command_shows_the_usage(calls, capsys, words):
    assert invoke(*words) == USAGE_SHOWN
    assert capsys.readouterr().out.startswith("  evenkeel-os-packages install [FILE]")
    assert not calls.seen
    assert busy() is None


def test_check_reports_without_taking_the_lock(calls):
    assert invoke("check", "a.rpm") == CODES["check"]
    assert calls.seen == [("check", ("a.rpm",), {})]
    assert not (common.CACHE / ".lock").exists()
    assert busy() is None


def test_check_windows_reports_without_taking_the_lock(calls):
    assert invoke("check-windows", "a.exe") == CODES["check-windows"]
    assert calls.seen == [("check-windows", ("a.exe",), {})]
    assert not (common.CACHE / ".lock").exists()


def test_after_restart_with_nothing_to_do_stops_before_the_lock(calls):
    assert invoke("after-restart") == 0
    assert not calls.seen
    assert not (common.CACHE / ".lock").exists()


@pytest.mark.parametrize(("module", "name", "value"), [
    (after_restart, "pending", [{"package": "foo"}]),
    (after_restart, "boxes_missing_helpers", ["rpm"]),
    (launchers, "launchers_to_fix", [("f", "box")]),
    (login_apps, "app_login_files_to_fix", ["f"]),
    (artcraft, "update_due", True),
])
def test_after_restart_runs_when_any_one_thing_is_waiting(calls, monkeypatch, module, name, value):
    stub(monkeypatch, module, **{name: value})
    assert invoke("after-restart") == CODES["update"]
    assert [call[0] for call in calls.seen] == ["after_restart", "update"]
    assert calls.seen[1][1] == (name == "update_due",)
    assert busy() == "Starting"
    assert ui.TITLE == "unchanged"


def test_after_restart_gives_the_update_answer_for_its_exit_code(calls, monkeypatch):
    stub(monkeypatch, artcraft, update_due="due", update=lambda due: due)
    stub(monkeypatch, after_restart, pending=[1])
    assert invoke("after-restart") == "due"


def test_after_restart_leaves_it_for_the_next_login_while_another_install_runs(calls, monkeypatch):
    stub(monkeypatch, after_restart, pending=[1])
    common.CACHE.mkdir(parents=True, exist_ok=True)
    with open(common.CACHE / ".lock", "w") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        assert invoke("after-restart") == LOCK_BUSY
    assert not calls.seen
    assert busy() is None


@pytest.mark.parametrize(("words", "code", "title", "text"), [
    (("install",), "install", "unchanged", "Install Package File is open"),
    (("remove",), "remove", "Remove Apps", "Remove Apps is open"),
    (("repair",), "repair", "Repair App Boxes", "Repair App Boxes is open"),
    (("login",), "login", "Start Apps at Login", "Start Apps at Login is open"),
    (("windows", "a.exe"), "windows", "Windows Program", "Windows Program is open"),
])
def test_each_window_command_runs_under_its_own_title_and_says_what_is_open(calls, words, code, title, text):
    assert invoke(*words) == CODES[code]
    assert (ui.TITLE, busy()) == (title, text)


def test_install_without_a_file_lets_the_person_pick_one(calls):
    invoke("install")
    assert calls.seen == [("install", (None,), {})]


def test_install_with_a_file_gives_it_over(calls):
    invoke("install", "x.rpm", "ignored.rpm")
    assert calls.seen == [("install", ("x.rpm",), {})]


def test_repair_repairs_any_box_and_with_if_broken_only_one_that_doesnt_work(calls):
    assert invoke("repair") == CODES["repair"]
    assert invoke("repair", "--if-broken") == CODES["repair broken"]
    assert [call[0] for call in calls.seen] == ["repair", "repair broken"]


def test_windows_opens_the_file_it_was_given(calls):
    invoke("windows", "setup.exe")
    assert calls.seen == [("windows", ("setup.exe",), {})]


def test_a_vpn_with_no_name_is_picked(calls):
    assert invoke("vpn") == CODES["vpn pick"]
    assert ui.TITLE == "Get a VPN"
    assert busy() == "Get a VPN is open"
    assert calls.seen == [("vpn pick", (), {})]


def test_a_vpn_with_a_known_name_is_installed(calls):
    assert invoke("vpn", "mullvad", "extra") == CODES["vpn install"]
    assert calls.seen == [("vpn install", ("mullvad",), {})]


def test_a_vpn_with_an_unknown_name_shows_the_usage(calls, capsys):
    assert invoke("vpn", "nonesuch") == USAGE_SHOWN
    assert capsys.readouterr().out.startswith("  evenkeel-os-packages install [FILE]")
    assert not calls.seen
    assert busy() == "Get a VPN is open"


def test_a_zoom_link_opens_at_once_and_may_offer_chrome_when_nothing_else_runs(calls):
    assert invoke("zoom", "zoommtg://x") == CODES["zoom"]
    assert ui.TITLE == "Zoom"
    assert calls.seen == [("zoom", ("zoommtg://x",), {})]
    assert busy() is None


def test_a_zoom_link_does_not_offer_chrome_while_another_install_runs(calls):
    common.CACHE.mkdir(parents=True, exist_ok=True)
    with open(common.CACHE / ".lock", "w") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        assert invoke("zoom", "zoommtg://x") == CODES["zoom without offer"]
    assert calls.seen == [("zoom without offer", ("zoommtg://x",), {})]


def test_the_cache_folder_and_lock_file_are_made_for_the_locked_commands(calls):
    shutil.rmtree(common.CACHE)
    invoke("remove")
    assert (common.CACHE / ".lock").exists()


class ClosedWindow:
    """A progress window the person closed with Cancel at once."""

    def __init__(self, command, **_):
        self.command = command
        self.stdin = None

    def poll(self):
        return 1

    def wait(self):
        return 1


def test_waiting_for_another_install_shows_a_pulsing_window_with_a_cancel_button_that_gives_up(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    monkeypatch.setattr(cli, "GUI", True)
    windows_shown = []
    monkeypatch.setattr(ui.subprocess, "Popen", lambda command, **kwargs: (
        windows_shown.append(command), ClosedWindow(command))[1])
    with open(tmp_path / "lock", "w") as other, open(tmp_path / "lock", "w") as lock:
        fcntl.flock(other, fcntl.LOCK_EX)
        assert cli.take_lock(lock) is False
    [command] = windows_shown
    assert "--pulsate" in command
    assert "--no-cancel" not in command
    assert any(word.startswith("--text=Another install or removal is running") for word in command)
