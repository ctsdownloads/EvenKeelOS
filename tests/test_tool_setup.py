import types

import evenkeel_os_health as health
import evenkeel_os_jobs
import evenkeel_os_ui
import evenkeel_os_webcam
import pytest
from evenkeel_os_packages import flathub
from evenkeel_os_paths import ADMIN_PROGRAM, LAYOUT_PROGRAM, PACKAGES_PROGRAM
from tool_fakes import common_tool, disk_tool, everywhere, setup_tool

ADD_WEBCAM = ["pkexec", ADMIN_PROGRAM, "webcam-control", "on"]
NOT_ALLOWED = 126      # pkexec: the password window was closed


@pytest.fixture
def webcam(monkeypatch):
    """Webcam Control off, Brave installed, and every Webcam Control step noted."""
    state = types.SimpleNamespace(on=False, browsers=["com.brave.Browser"], installs=[])
    monkeypatch.setattr(evenkeel_os_webcam, "is_on", lambda: state.on)
    monkeypatch.setattr(evenkeel_os_webcam, "browsers_installed", lambda: state.browsers)
    monkeypatch.setattr(setup_tool, "install_browser", lambda which: state.installs.append(which) or 0)
    return state


def test_the_webcam_step_asks_nothing_when_it_is_already_on(webcam, screen):
    webcam.on = True
    setup_tool.webcam_step("w")
    assert (screen.asked, screen.jobs) == ([], [])


def test_the_webcam_step_asks_with_no_as_the_default_and_no_changes_nothing(webcam, screen):
    screen.answers = [None]
    setup_tool.webcam_step("w")
    assert screen.asked[0][0].startswith("Add Webcam Control to Brave and Chrome?")
    assert screen.asked[0][1:] == ("Yes, add it", "No", None, "w")
    assert screen.no_first == [True]
    assert screen.jobs == []


def test_yes_adds_it_with_the_password_and_says_where_to_find_it(webcam, screen):
    screen.answers = ["ok"]
    setup_tool.webcam_step("w")
    assert screen.jobs == [("Adding Webcam Control to Brave and Chrome.", ADD_WEBCAM, None, "w")]
    assert screen.texts()[0].startswith("Webcam Control is added. If Brave or Chrome is open")
    assert webcam.installs == []


def test_adding_it_that_fails_says_nothing_changed(webcam, screen):
    screen.codes = [NOT_ALLOWED]
    assert setup_tool.webcam_on("w") == NOT_ALLOWED
    assert screen.said == [("warning", "Webcam Control wasn't added. Nothing changed.", "w")]
    assert screen.asked == []


@pytest.mark.parametrize(("answer", "installs"), [("ok", ["brave"]), ("extra", ["chrome"]), (None, [])])
def test_with_neither_browser_it_offers_brave_or_chrome_and_installs_only_the_one_picked(webcam, screen, answer,
                                                                                         installs):
    webcam.browsers = []
    screen.answers = [answer]
    assert setup_tool.webcam_on("w") == 0
    assert screen.asked[0][1:4] == ("Install Brave", "Not now", "Install Chrome")
    assert "aren't installed" in screen.asked[0][0]
    assert "not by Google" in screen.asked[0][0]
    assert webcam.installs == installs
    assert screen.said == []


@pytest.mark.parametrize(("which", "installed"), [("brave", ("com.brave.Browser", "Brave")),
                                                  ("chrome", ("com.google.Chrome", "Google Chrome"))])
def test_each_browser_installs_through_the_flathub_install_every_app_uses(monkeypatch, which, installed):
    monkeypatch.setattr(flathub, "install", lambda app, name: (app, name))
    assert setup_tool.install_browser(which) == installed


def test_the_checklist_lists_webcam_control_and_runs_it_last(monkeypatch, screen, tmp_path):
    ran = []
    for name in ("codecs_step", "disk_step", "apps_step", "webcam_step"):
        monkeypatch.setattr(setup_tool, name, lambda w, step=name: ran.append((step, w)))
    monkeypatch.setattr(health, "deployments", list)
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", tmp_path / "unlock-on")
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(evenkeel_os_jobs, "SETUP_DONE", tmp_path / "state" / "setup-done")
    screen.answers = ["ok"]
    assert setup_tool.setup_checklist() == 0
    assert (tmp_path / "state" / "setup-done").exists()       # Home stops offering Finish setting up
    assert "3. How to get apps\n4. Webcam Control, for meetings in the browser\n\n" in screen.asked[0][0]
    assert ran == [(step, "Setup checklist") for step in ("codecs_step", "disk_step", "apps_step", "webcam_step")]
    assert screen.said == [("info", "Setup is done. It's in Wheelhouse if you want it again.", "Setup checklist")]


def test_later_leaves_setup_to_finish(monkeypatch, screen, tmp_path):
    monkeypatch.setattr(evenkeel_os_jobs, "SETUP_DONE", tmp_path / "setup-done")
    screen.answers = ["cancel"]
    assert setup_tool.setup_checklist() == 1
    assert not (tmp_path / "setup-done").exists()


def test_next_on_the_codecs_step_notes_it_was_answered_and_opens_the_codecs_window(monkeypatch, screen, commands,
                                                                                     tmp_path):
    monkeypatch.setattr(setup_tool, "codecs_added", lambda: False)
    commands.answer("/usr/bin/evenkeel-os-codecs")
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(setup_tool, "CODECS_ASKED", tmp_path / "state" / "codecs-asked")
    screen.answers = ["ok"]
    setup_tool.codecs_step("Setup checklist")
    assert (tmp_path / "state" / "codecs-asked").exists()
    assert commands.ran[-1] == ["/usr/bin/evenkeel-os-codecs", "gui", "--no-restart"]


def test_dont_show_again_at_first_login_notes_it_and_stops(monkeypatch, screen, tmp_path):
    everywhere(monkeypatch, "GUI", True)
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    for name in ("SETUP_SHOWN", "CODECS_ASKED"):
        monkeypatch.setattr(setup_tool, name, tmp_path / "state" / name.lower())
    screen.answers = ["extra"]
    assert setup_tool.setup_checklist_at_first_login() == 1
    assert (tmp_path / "state" / "setup_shown").exists()


def test_the_checklist_at_first_login_is_not_asked_again_once_shown_or_when_there_is_no_screen(monkeypatch, screen,
                                                                                               tmp_path):
    everywhere(monkeypatch, "GUI", True)
    shown = tmp_path / "setup_shown"
    monkeypatch.setattr(setup_tool, "SETUP_SHOWN", shown)
    monkeypatch.setattr(setup_tool, "CODECS_ASKED", tmp_path / "codecs_asked")
    shown.touch()
    assert setup_tool.setup_checklist_at_first_login() == 0
    shown.unlink()
    everywhere(monkeypatch, "GUI", False)
    assert setup_tool.setup_checklist_at_first_login() == 0
    assert screen.asked == []


def test_start_at_first_login_notes_it_and_runs_the_steps(monkeypatch, screen, tmp_path):
    ran = []
    everywhere(monkeypatch, "GUI", True)
    monkeypatch.setattr(setup_tool, "setup_steps", lambda answer: ran.append(answer) or 0)
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    for name in ("SETUP_SHOWN", "CODECS_ASKED"):
        monkeypatch.setattr(setup_tool, name, tmp_path / "state" / name.lower())
    screen.answers = ["ok"]
    assert setup_tool.setup_checklist_at_first_login() == 0
    assert (tmp_path / "state" / "setup_shown").exists()
    assert ran == ["ok"]
    assert screen.asked[0][3] == "Don't show again"


def test_later_at_first_login_asks_again_next_time(monkeypatch, screen, tmp_path):
    everywhere(monkeypatch, "GUI", True)
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    for name in ("SETUP_SHOWN", "CODECS_ASKED"):
        monkeypatch.setattr(setup_tool, name, tmp_path / "state" / name.lower())
    screen.answers = ["cancel"]
    assert setup_tool.setup_checklist_at_first_login() == 1
    assert not (tmp_path / "state" / "setup_shown").exists()


def test_the_checklist_from_wheelhouse_has_no_dont_show_again_button(monkeypatch, screen):
    screen.answers = ["cancel"]
    setup_tool.setup_checklist()
    assert screen.asked[0][3] is None


def test_switching_the_layout_asks_the_layout_program_then_runs_it(screen, commands):
    commands.answer(LAYOUT_PROGRAM, stdout="current\n")
    screen.answers = ["ok"]
    assert setup_tool.layout() == 0
    assert screen.jobs == [("Switching the desktop layout.", [LAYOUT_PROGRAM, "windows"], None, "Desktop layout")]


@pytest.mark.parametrize(("installed", "added"), [(set(), False), ({"mozilla-openh264"}, True)])
def test_codecs_count_as_added_when_either_package_is_installed(monkeypatch, commands, installed, added):
    monkeypatch.setattr(setup_tool.shutil, "which", lambda name: "/usr/bin/rpm")
    for package in ("x264-libs", "mozilla-openh264"):
        commands.answer("rpm", "-q", "--quiet", package, returncode=0 if package in installed else 1)
    assert setup_tool.codecs_added() is added


def test_without_rpm_codecs_are_not_counted_as_added(monkeypatch):
    monkeypatch.setattr(setup_tool.shutil, "which", lambda name: None)
    assert setup_tool.codecs_added() is False


@pytest.mark.parametrize(("added", "answers"), [(True, []), (False, ["cancel"])])
def test_the_codecs_step_asks_nothing_once_they_are_added_and_can_be_skipped(monkeypatch, screen, added, answers):
    monkeypatch.setattr(setup_tool, "codecs_added", lambda: added)
    screen.answers = list(answers)
    setup_tool.codecs_step("Setup checklist")
    assert len(screen.asked) == len(answers) and screen.answers == []


@pytest.fixture
def lockable(monkeypatch, tmp_path):
    """An encrypted disk with a TPM; turning on unlock is noted instead of done."""
    monkeypatch.setattr(health, "luks_uuids", lambda: ["uuid"])
    monkeypatch.setattr(health, "has_tpm", lambda: True)
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", tmp_path / "unlock-on")
    turned_on = []

    def unlock(in_checklist):
        turned_on.append(("unlock", in_checklist))
    monkeypatch.setattr(disk_tool, "disk_unlock", unlock)
    return turned_on


@pytest.mark.parametrize(("answer", "turned_on"), [("ok", [("unlock", True)]), ("cancel", [])])
def test_the_disk_step_offers_unlock_and_sets_it_up_from_the_checklist(lockable, screen, answer, turned_on):
    screen.answers = [answer]
    setup_tool.disk_step("Setup checklist")
    assert screen.asked[0][1:3] == ("Set it up", "Skip")
    assert lockable == turned_on


@pytest.mark.parametrize("missing", ["luks_uuids", "has_tpm", "on already"])
def test_the_disk_step_asks_nothing_without_a_disk_password_a_chip_or_when_it_is_on(lockable, screen, monkeypatch,
                                                                                   tmp_path, missing):
    if missing == "on already":
        (tmp_path / "unlock-on").write_text("")
    else:
        monkeypatch.setattr(health, missing, lambda: [] if missing == "luks_uuids" else False)
    setup_tool.disk_step("Setup checklist")
    assert screen.asked == [] and lockable == []


def test_the_apps_step_opens_bazaar_and_says_it_is_open(monkeypatch, screen):
    launched = []
    monkeypatch.setattr(evenkeel_os_ui, "launch", launched.append)
    screen.answers = ["ok", "cancel"]
    setup_tool.apps_step("Setup checklist")
    assert launched == [["gtk-launch", "io.github.kolunmi.Bazaar"]]
    assert screen.asked[1][0].startswith("Bazaar is open. Close it when you're done looking.\n\nGetting apps:")


def test_in_wheelhouse_the_apps_step_waits_for_install_package_file_to_close(monkeypatch, screen, commands):
    monkeypatch.setattr(evenkeel_os_ui, "IN_PANEL", True)
    waited = []
    commands.answer(PACKAGES_PROGRAM, "install")
    monkeypatch.setattr(setup_tool.subprocess, "Popen",
                        lambda cmd, **_kw: types.SimpleNamespace(wait=lambda: waited.append(cmd)))
    screen.answers = ["extra", "cancel"]
    setup_tool.apps_step("Setup checklist")
    assert waited == [[PACKAGES_PROGRAM, "install"]]
    assert screen.asked[1][0].startswith("Getting apps:")


def checklist_with(monkeypatch, tmp_path, waiting_before, waiting_after, unlock_turned_on):
    """The checklist's steps replaced: they can leave an update waiting and turn on disk unlock."""
    lists = iter([[{"staged": waiting_before}], [{"staged": waiting_after}]])
    monkeypatch.setattr(health, "deployments", lambda: next(lists))
    unlock = tmp_path / "unlock-on"
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", unlock)
    for name in ("codecs_step", "disk_step", "apps_step", "webcam_step"):
        monkeypatch.setattr(setup_tool, name, lambda w, step=name: step == "disk_step" and unlock_turned_on and
                            unlock.write_text(""))
    monkeypatch.setattr(evenkeel_os_jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(evenkeel_os_jobs, "SETUP_DONE", tmp_path / "state" / "setup-done")


@pytest.mark.parametrize(("before_and_unlock", "middle"), [
    ((False, True), "The media codecs start working after a restart. From your next restart, the disk unlocks by "
                    "itself."),
    ((True, False), "A system update is also waiting for a restart.")])
def test_the_checklist_ends_with_one_restart_that_says_why(monkeypatch, screen, tmp_path, before_and_unlock, middle):
    before, unlock = before_and_unlock
    checklist_with(monkeypatch, tmp_path, before, True, unlock)
    assert setup_tool.setup_steps("ok") == 0
    assert screen.restarts == [(f"Setup is done. {middle}\n\nIt's in Wheelhouse if you want it again.", "")]
    assert screen.said == []


@pytest.mark.parametrize(("rc", "said"), [(1, "It didn't work, and nothing was changed."), (None, None)])
def test_switching_the_layout_can_be_kept_or_fail(screen, commands, rc, said):
    commands.answer(LAYOUT_PROGRAM, stdout="current\n")
    screen.answers = ["ok" if rc else "cancel"]
    screen.codes = [rc] if rc else []
    assert setup_tool.layout() == 1
    if said:
        assert screen.said[0][1].startswith(said)
    else:
        assert screen.jobs == []
