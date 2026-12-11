import json
import subprocess
import sys
import time
import types

import pytest

import evenkeel_os_health as health
import evenkeel_os_jobs
import evenkeel_os_ui
from evenkeel_os_packages import flathub
from fake_screen import Screen

tools = evenkeel_os_ui.load_program("/usr/bin/evenkeel-os-tools", "tools")
TITLE = "Window title"
USAGE_SHOWN = 2
REOPENED_WINDOWS = 4
ASKED_AGAIN_WINDOWS = 3
VPN_EXIT = 3


@pytest.fixture
def screen(monkeypatch):
    shown = Screen()
    for name in ("say", "ask", "ask_default_no", "notify", "offer_restart", "run_with_progress", "password",
                 "pick_from_list"):
        monkeypatch.setattr(tools, name, getattr(shown, name))
    return shown


def version(name, **fields):
    """A system version as rpm-ostree lists it."""
    return {"checksum": name, "serial": 0, "timestamp": 100, "name": name, **fields}


def day(deployment, other=None):
    return f"[{deployment['name']}]"


def dated_by_name(monkeypatch):
    """Updates are on, no pause, and every date shows as the name of the version it belongs to."""
    monkeypatch.setattr(tools, "updates_on", lambda: True)
    monkeypatch.setattr(tools, "paused_until", lambda: None)
    monkeypatch.setattr(tools, "when", day)


# firmware

REFRESH = ["fwupdmgr", "refresh", "--force", "--no-remote-check", "--no-metadata-check", "--no-unreported-check"]
UPDATES = ["fwupdmgr", "get-updates", "--json", "--no-unreported-check", "--no-metadata-check"]
DEVICES = ["fwupdmgr", "get-devices", "--json"]
DOCK = {"Devices": [{"Name": "Dock", "Version": "1.0", "Releases": [{"Version": "2.0"}]}, {}]}


def test_firmware_stops_when_the_update_list_cannot_be_refreshed(screen):
    screen.codes = [1]
    assert tools.firmware() == 1
    assert screen.jobs[0][1] == REFRESH
    assert screen.said == [("warning", "Couldn't check for firmware updates. Check your internet connection and "
                            "try again.", "Update firmware")]


def test_firmware_lines_name_each_device_and_its_versions(commands, screen):
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    assert tools.firmware_update_lines("w") == ["  - Dock: 1.0 to 2.0", "  - A device: ? to ?"]


@pytest.mark.parametrize("answer", [
    {"stdout": "[]"}, {"stdout": "{not json"}, {"returncode": 1, "stdout": "{}"}, {"returncode": 9, "stdout": "{}"},
    {"error": OSError("no fwupdmgr")},
])
def test_firmware_lines_say_when_the_list_cannot_be_read(commands, screen, answer):
    commands.answer(*UPDATES, **answer)
    assert tools.firmware_update_lines("w") is None
    assert screen.said == [("warning", "Couldn't check for firmware updates. Try again later.", "w")]


def test_firmware_lines_are_empty_when_nothing_is_to_do(commands, screen):
    commands.answer(*UPDATES, returncode=tools.FWUPD_NOTHING_TO_DO)
    assert tools.firmware_update_lines("w") == []
    assert screen.said == []


def test_firmware_says_it_is_up_to_date(commands, screen):
    screen.codes = [0]
    commands.answer(*DEVICES, stdout="{}")
    commands.answer(*UPDATES, stdout="{}")
    assert tools.firmware() == 0
    assert screen.said == [("info", "Your computer's firmware is up to date.", "Update firmware")]


def test_firmware_stops_when_the_list_cannot_be_read(commands, screen):
    commands.answer(*UPDATES, returncode=1)
    assert tools.firmware() == 1
    assert screen.said[0][1] == "Couldn't check for firmware updates. Try again later."


def test_firmware_asks_with_the_devices_and_a_note_about_disk_unlock(screen, monkeypatch, tmp_path):
    screen.answers = ["ok", "ok", None]
    assert tools.firmware_update_accepted(["  - Dock: 1.0 to 2.0"], "w")
    assert screen.asked[0][0].startswith("Firmware updates are available for:\n  - Dock: 1.0 to 2.0\n\n")
    assert "Unlock disk automatically is on" not in screen.asked[0][0]
    unlock_on = tmp_path / "disk-unlock-on"
    unlock_on.write_text("")
    monkeypatch.setattr(tools, "DISK_UNLOCK_ON", unlock_on)
    assert tools.firmware_update_accepted([], "w")
    assert screen.asked[1][0].endswith("Wheelhouse then offers to set up automatic unlock again.")
    assert not tools.firmware_update_accepted([], "w")
    assert screen.asked[2][1:] == ("Update", None, None, "w")


def test_firmware_stops_when_the_update_is_not_wanted(commands, screen):
    screen.codes = [0]
    screen.answers = [None]
    commands.answer(*DEVICES, stdout="{}")
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    assert tools.firmware() == 1
    assert [job[0] for job in screen.jobs] == ["Checking for firmware updates."]


def test_firmware_updates_and_offers_a_restart(commands, screen):
    screen.codes = [0, 0]
    screen.answers = ["ok"]
    commands.answer(*DEVICES, stdout="{}")
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    assert tools.firmware() == 0
    assert screen.jobs[1][1][:3] == ["fwupdmgr", "update", "--assume-yes"]
    assert screen.notified == ["Firmware updated."]
    assert screen.restarts == [("Firmware updated. Some updates finish while the computer restarts.", "")]


def test_install_firmware_with_nothing_to_do_says_it_is_up_to_date(screen):
    screen.codes = [tools.FWUPD_NOTHING_TO_DO]
    assert tools.install_firmware("Up to date text", "w") == 0
    assert screen.said == [("info", "Up to date text", "w")]


def test_install_firmware_that_fails_says_so(screen):
    screen.codes = [1]
    assert tools.install_firmware("Up to date text", "w") == 1
    assert screen.said == [("warning", "The firmware update didn't finish. Try again later.", "w")]
    assert screen.restarts == []


# disk unlock

@pytest.fixture
def disk(monkeypatch, screen, tmp_path):
    """An encrypted disk with a TPM and Secure Boot on; unlock is off until the file is written."""
    unlock_on = tmp_path / "disk-unlock-on"
    monkeypatch.setattr(tools, "DISK_UNLOCK_ON", unlock_on)
    monkeypatch.setattr(health, "luks_uuids", lambda: ["uuid"])
    monkeypatch.setattr(health, "has_tpm", lambda: True)
    monkeypatch.setattr(health, "secure_boot_on", lambda: True)
    screen.passwords = ["secret"]
    return unlock_on


def test_disk_unlock_has_nothing_to_do_without_an_encrypted_disk(disk, screen, monkeypatch):
    monkeypatch.setattr(health, "luks_uuids", list)
    assert tools.disk_unlock() == 0
    assert screen.texts() == ["Your disk isn't encrypted, so there's no disk password to skip. Nothing to do."]


def test_disk_unlock_has_nothing_to_do_without_a_tpm(disk, screen, monkeypatch):
    monkeypatch.setattr(health, "has_tpm", lambda: False)
    assert tools.disk_unlock() == 0
    assert screen.texts() == ["This computer has no security chip (TPM) that can do this, so the disk password "
                              "stays."]


def test_disk_unlock_that_is_on_goes_to_turning_it_off(disk, screen, monkeypatch):
    disk.write_text("")
    monkeypatch.setattr(tools, "turn_off_disk_unlock", lambda w: ("off", w))
    monkeypatch.setattr(tools, "turn_on_disk_unlock", lambda in_checklist, w: ("on", in_checklist, w))
    assert tools.disk_unlock() == ("off", "Unlock disk automatically")
    disk.unlink()
    assert tools.disk_unlock(in_checklist=True) == ("on", True, "Unlock disk automatically")


def test_turning_off_disk_unlock_needs_the_answer_and_the_password(disk, screen):
    screen.answers = [None, "ok", "ok"]
    screen.passwords = [None, "secret"]
    assert tools.turn_off_disk_unlock("w") == 1
    assert tools.turn_off_disk_unlock("w") == 1
    assert screen.jobs == []
    assert tools.turn_off_disk_unlock("w") == 0
    assert screen.jobs == [("Turning off automatic disk unlock.", ["pkexec", tools.SAFE, "disk-unlock", "off"],
                            "secret", "w")]
    assert screen.said == [("info", "Unlock disk automatically is off. From your next start, the computer asks for "
                            "the disk password again.", "w")]


def test_turning_off_disk_unlock_that_fails_says_why(disk, screen):
    screen.answers = ["ok"]
    screen.codes = [health.WRONG_DISK_PASSWORD]
    assert tools.turn_off_disk_unlock("w") == 1
    assert screen.said == [("warning", "That isn't the disk password, so nothing was changed. Try again.", "w")]


def test_the_question_for_turning_on_depends_on_secure_boot(disk, screen, monkeypatch):
    screen.answers = ["ok", "ok", "ok"]
    assert tools.ask_to_turn_on_disk_unlock("w") == "ok"
    assert screen.asked[0][1] == "Turn on"
    assert "Recommended: Turn on." in screen.asked[0][0]
    monkeypatch.setattr(health, "secure_boot_on", lambda: False)
    assert tools.ask_to_turn_on_disk_unlock("w") == "ok"
    assert screen.asked[1][1] == "Turn on anyway"
    assert "Secure Boot is off on this computer" in screen.asked[1][0]
    monkeypatch.setattr(health, "secure_boot_on", lambda: None)
    tools.ask_to_turn_on_disk_unlock("w")
    assert screen.asked[2][1] == "Turn on"


def test_turning_on_disk_unlock_needs_the_answer_and_the_password(disk, screen):
    screen.answers = [None, "ok"]
    screen.passwords = [None]
    assert tools.turn_on_disk_unlock(False, "w") == 1
    assert tools.turn_on_disk_unlock(False, "w") == 1
    assert screen.jobs == []


def test_turning_on_disk_unlock_offers_a_restart(disk, screen):
    screen.answers = ["ok"]
    assert tools.turn_on_disk_unlock(False, "w") == 0
    assert screen.jobs == [("Turning on automatic disk unlock.", ["pkexec", tools.SAFE, "disk-unlock", "on"],
                            "secret", "w")]
    assert screen.restarts == [("It's on. From your next restart, the disk unlocks by itself.", "")]
    assert screen.said == []


def test_turning_on_disk_unlock_from_the_checklist_only_says_so(disk, screen):
    screen.answers = ["ok"]
    assert tools.turn_on_disk_unlock(True, "w") == 0
    assert screen.said == [("info", "It's on. From your next restart, the disk unlocks by itself.", "w")]
    assert screen.restarts == []


def test_turning_on_disk_unlock_that_fails_says_why(disk, screen):
    screen.answers = ["ok"]
    screen.codes = [health.DISK_PASSWORD_LOCKED]
    assert tools.turn_on_disk_unlock(False, "w") == 1
    assert screen.said[0][1].startswith("That was the wrong disk password too many times")


# undo the last update

BOOTED = version("booted", booted=True, timestamp=200)
OLDER = version("older", timestamp=100)
NEWER = version("newer", timestamp=300)


@pytest.fixture
def undo(monkeypatch, screen):
    """Undo with the system's versions given by monkeypatching health.deployments."""
    dated_by_name(monkeypatch)
    def serve(listed):
        monkeypatch.setattr(health, "deployments", lambda *flags, **_kw: listed)

    monkeypatch.setattr(tools, "pause_updates", lambda w: "Paused note.")
    return serve


def test_undo_stops_when_the_versions_cannot_be_read(undo, screen):
    undo(None)
    assert tools.undo_update() == 1
    assert screen.said == [("warning", "Couldn't read which system versions are on this computer. Try again later.",
                            "Undo the last update")]


def test_undo_hands_a_waiting_boot_options_change_to_dropping_it(undo, monkeypatch):
    waiting = version("booted", serial=1, staged=True)
    undo([waiting, BOOTED])
    monkeypatch.setattr(tools, "drop_waiting_boot_options", lambda found, w: ("options", found["staged"], w))
    assert tools.undo_update() == ("options", True, "Undo the last update")


def test_undo_hands_a_waiting_update_to_dropping_it(undo, monkeypatch):
    undo([version("staged", staged=True), BOOTED])
    monkeypatch.setattr(tools, "drop_waiting_update", lambda staged, booted, later, w: (staged["name"], later[:2]))
    assert tools.undo_update() == ("staged", "\n\n")


def test_undo_without_updates_on_adds_no_pause_note(undo, monkeypatch):
    undo([version("staged", staged=True), BOOTED])
    monkeypatch.setattr(tools, "updates_on", lambda: False)
    monkeypatch.setattr(tools, "drop_waiting_update", lambda staged, booted, later, w: later)
    assert tools.undo_update() == ""


def test_undo_hands_everything_else_on(undo, monkeypatch):
    undo([BOOTED, OLDER])
    monkeypatch.setattr(tools, "undo_without_waiting", lambda ds, booted, later, w: (len(ds), booted["name"], w))
    assert tools.undo_update() == (2, "booted", "Undo the last update")


def test_a_waiting_boot_options_change_is_the_same_system_with_a_later_serial():
    booted = version("same", booted=True)
    waiting = version("same", serial=1)
    assert tools.waiting_boot_options([waiting, booted], booted) is waiting
    assert tools.waiting_boot_options([version("same", serial=0), booted], booted) is None
    assert tools.waiting_boot_options([version("other", serial=1), booted], booted) is None
    assert tools.waiting_boot_options([booted], booted) is None
    assert tools.waiting_boot_options([waiting], None) is None
    assert tools.waiting_boot_options([], booted) is None


@pytest.mark.parametrize(("staged", "command"), [(True, ["rpm-ostree", "cleanup", "-p"]),
                                                 (False, ["rpm-ostree", "rollback"])])
def test_dropping_a_waiting_boot_options_change(screen, staged, command):
    screen.answers = ["ok"]
    assert tools.drop_waiting_boot_options({"staged": staged}, "w") == 0
    assert screen.jobs == [("Removing the waiting change.", command, None, "w")]
    assert screen.said == [("info", "Done. The computer starts with the boot options it has now.", "w")]


def test_dropping_a_waiting_boot_options_change_can_be_declined_or_fail(screen):
    screen.answers = [None, "ok"]
    assert tools.drop_waiting_boot_options({}, "w") == 1
    screen.codes = [1]
    assert tools.drop_waiting_boot_options({}, "w") == 1
    assert screen.said == [("warning", "It didn't work, and nothing was changed.\n\nThe details are in " +
                            str(tools.LOG), "w")]


def test_dropping_a_waiting_update_says_which_versions(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    assert tools.drop_waiting_update(version("staged"), BOOTED, "\n\nLater.", "w") == 0
    asked = screen.asked[0]
    assert asked[0].startswith("An update from [staged] is waiting.")
    assert "The version you're using now is from [booted]." in asked[0]
    assert asked[0].endswith("\n\nLater.\n\nOr Keep it.")
    assert screen.jobs[0] == ("Removing the waiting update.", ["rpm-ostree", "cleanup", "-p"], None, "w")
    assert screen.jobs[1][0] == "Pausing automatic updates."


def test_dropping_a_waiting_update_without_a_known_version_says_before_it(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    tools.drop_waiting_update(version("staged"), None, "", "w")
    assert "The version you're using now is from before it." in screen.asked[0][0]


def test_dropping_a_waiting_update_adds_the_pause_note(monkeypatch, screen):
    dated_by_name(monkeypatch)
    monkeypatch.setattr(tools, "pause_updates", lambda w: "Paused note.")
    screen.answers = ["ok", "ok"]
    assert tools.drop_waiting_update(version("staged"), BOOTED, "", "w") == 0
    assert screen.said == [("info", "Done. Your computer keeps the version it has now.\n\nPaused note.", "w")]
    monkeypatch.setattr(tools, "pause_updates", lambda w: "")
    tools.drop_waiting_update(version("staged"), BOOTED, "", "w")
    assert screen.said[1][1] == "Done. Your computer keeps the version it has now."


def test_dropping_a_waiting_update_can_be_declined_or_fail(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None, "ok"]
    assert tools.drop_waiting_update(version("staged"), BOOTED, "", "w") == 1
    screen.codes = [1]
    assert tools.drop_waiting_update(version("staged"), BOOTED, "", "w") == 1
    assert screen.said[0][0] == "warning"


def test_an_earlier_undo_is_explained_as_already_set(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert tools.explain_start_on_other_version(BOOTED, OLDER, "w") == 0
    assert screen.restarts == [("It's already set: the version from [older] starts at your next restart.", "")]


def test_starting_from_the_boot_menu_on_an_older_version_is_explained(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert tools.explain_start_on_other_version(BOOTED, NEWER, "w") == 0
    assert screen.said[0][0] == "info"
    assert screen.said[0][1].startswith("You're using the version from [booted], picked when the computer started.")
    assert "the newer version, from [newer], starts again." in screen.said[0][1]


def test_undo_explains_a_start_from_the_boot_menu(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert tools.undo_without_waiting([OLDER, BOOTED], BOOTED, "", "w") == 0
    assert screen.restarts[0][0].startswith("It's already set")


def test_undo_with_no_earlier_version_says_so(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert tools.undo_without_waiting([BOOTED], BOOTED, "", "w") == 0
    assert screen.said == [("info", "There's no earlier version on this computer to go back to. Only the version "
                            "you're using now is kept.", "w")]


def test_undo_after_an_undo_offers_the_newer_version(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    assert tools.undo_without_waiting([BOOTED, NEWER], BOOTED, "", "w") == 0
    assert screen.asked[0][0].startswith("You're using an earlier version, from [booted], after an undo.")
    assert screen.jobs == [("Setting the newer version to start next time.", ["rpm-ostree", "rollback"], None, "w")]


def test_undo_of_boot_options_is_offered_when_only_those_differ(monkeypatch, screen):
    dated_by_name(monkeypatch)
    older = version("booted", timestamp=100)
    screen.answers = ["ok"]
    assert tools.undo_without_waiting([BOOTED, older], BOOTED, "", "w") == 0
    assert screen.asked[0][0].startswith("The version you're using now is the one before it with boot options")
    assert screen.restarts == [("Done. The earlier boot options start at your next restart.", "")]


def test_undo_goes_back_to_the_older_version(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    assert tools.undo_without_waiting([BOOTED, OLDER], BOOTED, "\n\nLater.", "w") == 0
    assert screen.asked[0][0].startswith("The version you're using now is from [booted]. The one from before it, "
                                         "from [older], is still on this computer.")
    assert screen.jobs[0] == ("Setting the earlier version to start next time.", ["rpm-ostree", "rollback"], None,
                              "w")
    assert screen.restarts[0][1].startswith("Automatic updates could not be paused")


def test_undo_without_a_booted_version_goes_back_to_the_older_one(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None]
    assert tools.undo_without_waiting([OLDER], None, "", "w") == 1
    assert screen.asked[0][0].startswith("The version you're using now is from the last update.")


def test_using_the_newer_version_resumes_automatic_updates(monkeypatch, screen):
    dated_by_name(monkeypatch)
    paused = iter([True, False])
    monkeypatch.setattr(tools, "paused_until", lambda: next(paused))
    screen.answers = ["ok"]
    assert tools.use_newer_version(BOOTED, NEWER, "w") == 0
    assert screen.jobs[1] == ("Turning automatic updates back on.", ["pkexec", tools.SAFE, "updates", "resume"],
                              None, "w")
    assert screen.restarts == [("Done. The version from [newer] starts at your next restart.",
                                "Automatic updates are back on.")]


def test_using_the_newer_version_says_when_the_pause_is_still_on(monkeypatch, screen):
    dated_by_name(monkeypatch)
    monkeypatch.setattr(tools, "paused_until", lambda: 1)
    screen.answers = ["ok"]
    tools.use_newer_version(BOOTED, NEWER, "w")
    assert screen.restarts[0][1] == ("Automatic updates are still paused after the undo. Resume them in "
                                     "Automatic updates.")


def test_using_the_newer_version_without_a_pause_adds_no_note(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    tools.use_newer_version(BOOTED, NEWER, "w")
    assert screen.restarts[0][1] == ""
    assert len(screen.jobs) == 1


def test_using_the_newer_version_can_be_declined_or_fail(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None, "ok"]
    assert tools.use_newer_version(BOOTED, NEWER, "w") == 1
    screen.codes = [126]
    assert tools.use_newer_version(BOOTED, NEWER, "w") == 1
    assert screen.said == [("warning", "The administrator password wasn't given, so nothing was changed.", "w")]


def test_undoing_boot_options_can_be_declined_or_fail(screen):
    screen.answers = [None, "ok"]
    assert tools.undo_boot_options_change("w") == 1
    screen.codes = [1]
    assert tools.undo_boot_options_change("w") == 1
    assert screen.jobs == [("Setting the earlier boot options to start next time.", ["rpm-ostree", "rollback"],
                            None, "w")]


def test_undoing_to_the_older_version_adds_the_pause_note(monkeypatch, screen):
    dated_by_name(monkeypatch)
    monkeypatch.setattr(tools, "pause_updates", lambda w: "Paused note.")
    screen.answers = ["ok"]
    assert tools.undo_to_older_version(BOOTED, OLDER, "", "w") == 0
    assert screen.restarts == [("Done. The version from [older] starts at your next restart.", "Paused note.")]


def test_undoing_to_the_older_version_can_be_declined_or_fail(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None, "ok"]
    assert tools.undo_to_older_version(BOOTED, OLDER, "", "w") == 1
    screen.codes = [1]
    assert tools.undo_to_older_version(BOOTED, OLDER, "", "w") == 1
    assert screen.restarts == []


# starting a rollback test from the list

def test_rollback_test_removes_the_marker_of_a_running_test_copy(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: "freeze")
    screen.answers = ["ok"]
    assert tools.test_rollback() == 0
    assert "running a test copy (Freeze) as its normal version" in screen.asked[0][0]
    assert screen.jobs == [("Removing the test marker.", ["pkexec", tools.ADMIN_PROGRAM, "test-rollback", "clear"],
                            None, "Test automatic rollback")]
    assert screen.restarts == [("The test marker is removed. The version without it starts at your next restart.",
                                "")]


def test_removing_a_test_marker_names_a_test_it_does_not_know_as_it_is(screen):
    screen.answers = [None]
    assert tools.remove_test_marker("mystery", "w") == 1
    assert "running a test copy (mystery)" in screen.asked[0][0]


def test_removing_a_test_marker_that_fails_says_why(screen):
    screen.answers = ["ok"]
    screen.codes = [126]
    assert tools.remove_test_marker("freeze", "w") == 1
    assert screen.said == [("warning", "The administrator password wasn't given, so nothing was changed.", "w")]


def test_picking_no_test_stops(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: None)
    screen.picks = [None]
    assert tools.test_rollback() == 1
    text, columns, rows, size = screen.picked[0]
    assert (text, columns, size) == ("Pick a problem to test. Your computer should fix it by itself.",
                                     ["Problem", "What happens"], tools.TEST_LIST_SIZE)
    assert rows[0] == ("Quick test", "A start-up check fails")
    assert rows[-1] == ("Important settings deleted", "Settings are really deleted")
    assert len(rows) == len(tools.ROLLBACK_TESTS) + 1


def test_the_last_choice_is_the_settings_test(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(tools, "test_settings", lambda w: ("settings", w))
    screen.picks = [len(tools.ROLLBACK_TESTS)]
    assert tools.test_rollback() == ("settings", "Test automatic rollback")


def test_any_other_choice_starts_that_test(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(tools, "start_rollback_test", lambda kind, name, see, w: (kind, name, w))
    screen.picks = [1]
    assert tools.test_rollback() == ("no-login-screen", "No login screen", "Test automatic rollback")


def test_a_test_before_login_warns_that_it_restarts_without_asking(screen):
    screen.answers = ["ok"]
    assert tools.start_rollback_test("quick", "Quick test", "A start-up check fails on purpose.", "w") == 0
    asked = screen.asked[0][0]
    assert asked.startswith("Quick test: A start-up check fails on purpose.\n\nWhen it comes back")
    assert "it restarts without asking and ends by itself." in asked
    assert screen.jobs == [("Making the test copy.", ["pkexec", tools.ADMIN_PROGRAM, "test-rollback", "quick"], None,
                            "w")]
    assert screen.restarts == [("The test copy (Quick test) is ready. It starts at your next restart.",
                                "A start-up check fails on purpose.")]


def test_a_test_after_login_explains_the_login_window(screen):
    screen.answers = ["ok"]
    assert tools.start_rollback_test("sound", "Sound driver blocked", "No sound.", "w") == 0
    assert "unless the steps say to. Save your work first.\n\nThe test copy takes" in screen.asked[0][0]
    assert screen.restarts[0][1].startswith("No sound. Log in when the login screen shows.")


def test_a_test_that_is_declined_runs_nothing(screen):
    screen.answers = [None]
    assert tools.start_rollback_test("quick", "Quick test", "See.", "w") == 1
    assert screen.jobs == []


@pytest.mark.parametrize(("code", "text"), [
    (5, "An update is waiting for a restart. Restart first, then run the test."),
    (health.NO_SAVED_LIST, "Your computer saves its list of what works 4 minutes after a good start"),
    (health.NOTHING_TO_BREAK, "Wi-Fi driver blocked can't run here: this computer doesn't have it"),
    (health.BUILT_IN_DRIVERS, "Wi-Fi driver blocked can't run here: the driver is built into the system"),
])
def test_a_test_that_cannot_start_says_why(screen, code, text):
    screen.answers = ["ok"]
    screen.codes = [code]
    assert tools.start_rollback_test("wifi", "Wi-Fi driver blocked", "No Wi-Fi.", "w") == 1
    assert screen.said[0][0] == "warning"
    assert screen.said[0][1].startswith(text)
    assert screen.restarts == []


def test_a_test_that_fails_for_another_reason_says_nothing_changed(screen):
    screen.answers = ["ok"]
    screen.codes = [1]
    assert tools.start_rollback_test("wifi", "Wi-Fi driver blocked", "No Wi-Fi.", "w") == 1
    assert screen.said[0][1].startswith("It didn't work, and nothing was changed.")


def test_the_problems_name_the_test_and_include_the_refusals():
    problems = tools.rollback_test_problems("The test")
    assert set(problems) == {4, 5, 6, health.NO_SAVED_LIST, health.NOTHING_TO_BREAK, health.BUILT_IN_DRIVERS}
    assert problems[health.NOTHING_TO_BREAK].startswith("The test can't run here")
    assert problems[6].startswith("This computer is running a test copy.")


# the question before an automatic restart

class Clock:
    """The monotonic clock, moved by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def window(monkeypatch, screen):
    """The question's window: each call to it answers with the next exit code and moves the clock by the next step."""
    clock = Clock()
    shown = types.SimpleNamespace(codes=[], steps=[], calls=[], clock=clock)

    def zenity(*args, title=None):
        shown.calls.append((args, title))
        clock.now += shown.steps.pop(0) if shown.steps else 0
        return subprocess.CompletedProcess(args, shown.codes.pop(0), "", "")

    monkeypatch.setattr(tools.time, "monotonic", clock)
    monkeypatch.setattr(tools.ui, "zenity", zenity)
    monkeypatch.setattr(tools.os, "environ", {})
    return shown


def asked_text(shown, call=0):
    return next(arg for arg in shown.calls[call][0] if arg.startswith("--text="))[len("--text="):]


def test_the_window_that_restarts_now_ends_the_question(window, screen):
    window.codes = [0]
    assert tools.ask_before_restart("Text", "Restart now", "Not yet", True, False) == 0
    assert window.calls[0][0] == ("--question", "--no-markup", "--text=Text", "--ok-label=Restart now",
                                  "--cancel-label=Not yet", "--timeout=120")
    assert window.calls[0][1] == "Automatic rollback"
    assert screen.notified == ["Your computer needs an answer before it restarts."]
    assert (tools.os.environ["ZENITY_CANCEL"], tools.os.environ["ZENITY_ESC"]) == ("4", "9")


def test_a_window_without_a_countdown_has_no_timeout(window):
    window.codes = [tools.ZENITY_TIMEOUT_CODE]
    assert tools.ask_before_restart("Text", "A", "B", False, False) == 0
    assert not any(arg.startswith("--timeout") for arg in window.calls[0][0])


def test_the_countdown_running_out_restarts(window, commands):
    window.codes = [tools.ZENITY_CANCEL_CODE]
    window.steps = [200]
    commands.answer("pkexec", returncode=1)
    assert tools.ask_before_restart("Text", "A", "B", True, False) == 0
    assert len(window.calls) == 1


def test_a_window_that_closes_at_once_three_times_cannot_show(window):
    window.codes = [tools.ZENITY_ESC_CODE] * tools.QUICK_CLOSE_LIMIT
    assert tools.ask_before_restart("Text", "A", "B", False, False) == 1
    assert len(window.calls) == tools.QUICK_CLOSE_LIMIT


def test_a_window_closed_slowly_is_opened_again(window):
    window.codes = [tools.ZENITY_ESC_CODE, tools.ZENITY_ESC_CODE, tools.ZENITY_ESC_CODE, 0]
    window.steps = [2, 0, 0, 0]
    assert tools.ask_before_restart("Text", "A", "B", False, False) == 0
    assert len(window.calls) == REOPENED_WINDOWS


def test_a_window_that_fails_in_another_way_cannot_show(window):
    window.codes = [1]
    assert tools.ask_before_restart("Text", "A", "B", False, False) == 1


def test_not_yet_waits_for_restart_now_without_a_countdown(window):
    window.codes = [tools.ZENITY_CANCEL_CODE, tools.ZENITY_CANCEL_CODE, 0]
    assert tools.ask_before_restart("Text", "A", "B", True, True) == 0
    waiting = "Restart now is waiting: click it once your work is saved.\n\nText"
    assert [asked_text(window, i) for i in range(3)] == ["Text", waiting, waiting]
    assert [any(arg.startswith("--timeout") for arg in call[0]) for call in window.calls] == [True, False, False]


def test_keeping_the_update_with_the_password_answers_keep(window, commands):
    window.codes = [tools.ZENITY_CANCEL_CODE]
    commands.answer("pkexec", tools.ADMIN_PROGRAM, "keep-update")
    assert tools.ask_before_restart("Text", "A", "B", True, False) == health.KEEP_ANSWER


def test_keeping_the_update_without_the_password_asks_again(window, commands):
    window.codes = [tools.ZENITY_CANCEL_CODE, tools.ZENITY_CANCEL_CODE, 0]
    commands.answer("pkexec", returncode=126)
    assert tools.ask_before_restart("Text", "A", "B", True, False) == 0
    assert len(window.calls) == ASKED_AGAIN_WINDOWS
    assert [call[:2] for call in commands.ran] == [["pkexec", tools.ADMIN_PROGRAM]] * 2


def test_the_password_window_ending_the_countdown_restarts(commands, monkeypatch):
    monkeypatch.setattr(tools.time, "monotonic", Clock())
    commands.answer("pkexec", error=subprocess.TimeoutExpired("pkexec", 60))
    assert tools.ask_administrator_to_keep(1100.0) == 0


def test_the_password_given_means_keep_and_not_given_means_ask_again(commands, monkeypatch):
    monkeypatch.setattr(tools.time, "monotonic", Clock())
    commands.answer("pkexec", tools.ADMIN_PROGRAM, "keep-update")
    assert tools.ask_administrator_to_keep(1100.0) == health.KEEP_ANSWER
    commands.answer("pkexec", tools.ADMIN_PROGRAM, "keep-update", returncode=126)
    assert tools.ask_administrator_to_keep(1100.0) is None


@pytest.fixture
def question(monkeypatch, tmp_path, screen):
    """restart_question with its list of what broke in tmp_path; the window itself is only noted."""
    saved = tmp_path / "restart-question"
    saved.write_text("boot-id\nSound\nWi-Fi\n\n")
    monkeypatch.setattr(tools, "RESTART_QUESTION", saved)
    monkeypatch.setattr(tools, "GUI", True)
    shown = []
    monkeypatch.setattr(tools, "ask_before_restart", lambda *args: shown.append(args) or "answered")
    return types.SimpleNamespace(saved=saved, shown=shown)


def test_restart_question_cannot_be_asked_without_the_saved_list(question, monkeypatch, tmp_path):
    monkeypatch.setattr(tools, "RESTART_QUESTION", tmp_path / "missing")
    assert tools.restart_question("update", "first") == 1
    assert question.shown == []


def test_restart_question_for_a_test_copy_after_login(question):
    assert tools.restart_question("graphics", "first") == "answered"
    text, ok, other, timed, waits = question.shown[0]
    assert text.startswith("Graphics driver blocked: the test is working.\n\nThis start found these broken, as the "
                           "test expects:\n  • Sound\n  • Wi-Fi\n\nRestart now: the computer restarts and tries")
    assert (ok, other, timed, waits) == ("Restart now", "Not yet", True, True)


def test_restart_question_for_a_test_that_does_not_black_the_screen(question):
    tools.restart_question("sound", "last")
    text, ok, other, timed, waits = question.shown[0]
    assert "still broken, as the test expects" in text
    assert (timed, waits) == (False, True)


@pytest.mark.parametrize(("kind", "start", "buttons", "head"), [
    ("update", "first", ("Restart now", "Keep this update"), "Something stopped working after the update."),
    ("update", "last", ("Go back now", "Keep this update"), "Still not working after a restart."),
    ("boot-options", "first", ("Restart now", "Keep these options"),
     "Something stopped working after the Boot options change."),
    ("boot-options", "last", ("Go back now", "Keep these options"), "Still not working after a restart."),
])
def test_restart_question_for_an_update_or_boot_options(question, kind, start, buttons, head):
    tools.restart_question(kind, start)
    text, *shown_buttons, timed, waits = question.shown[0]
    assert text.startswith(head)
    assert (tuple(shown_buttons), timed, waits) == (buttons, True, False)


def test_restart_question_for_another_kind_is_not_asked(question):
    assert tools.restart_question("freeze", "first") == 1
    assert tools.restart_question("mystery", "last") == 1
    assert question.shown == []


def test_restart_question_without_a_screen_is_not_asked(question, monkeypatch):
    monkeypatch.setattr(tools, "GUI", False)
    assert tools.restart_question("update", "first") == 1
    assert question.shown == []


def test_the_test_wording_depends_on_the_start_and_the_test():
    first = tools.restart_test_wording("The test", "sound", False, "LIST")
    assert first[0] == ("The test: the test is working.\n\nThis start found these broken, as the test expects:\nLIST"
                        "\n\nRestart now: the computer restarts and tries the test copy once more. About 3 minutes "
                        "after you log in, this window shows once more, and the start after that is back on this "
                        "version, with the test copy removed.\n\nNot yet: nothing restarts until you click Restart "
                        "now, so you can save your work first.")
    assert first[1:] == ("Restart now", "Not yet")
    last = tools.restart_test_wording("The test", "graphics", True, "LIST")
    assert "found these still broken" in last[0]
    assert "At login, a note says the test worked." in last[0]
    assert last[0].endswith("No answer in 2 minutes: it restarts by itself, because this test can leave the "
                            "screen black.")


def test_the_update_wording_before_the_first_restart():
    text, ok, other = tools.restart_update_wording("update", False, "LIST")
    assert text == ("Something stopped working after the update.\n\nThese worked before the update and don't "
                    "now:\nLIST\n\nRecommended: Restart now. The computer restarts and tries once more. If it's "
                    "still broken, this window asks once more about 3 minutes after you log in, and then it can go "
                    "back.\n\nKeep this update: no more automatic restarts, and what broke stays broken. Needs an "
                    "administrator to approve it. Undo the last update in Wheelhouse can still take you back "
                    "later.\n\nNo answer in 2 minutes: it restarts by itself.")
    assert (ok, other) == ("Restart now", "Keep this update")


def test_the_update_wording_after_a_restart():
    text, ok, other = tools.restart_update_wording("update", True, "LIST")
    assert "These still don't work since the update:\nLIST" in text
    assert "Recommended: Go back now. The computer restarts on the version that worked before." in text
    assert text.endswith("No answer in 2 minutes: it goes back by itself.")
    assert (ok, other) == ("Go back now", "Keep this update")


def test_the_boot_options_wording():
    first = tools.restart_update_wording("boot-options", False, "LIST")
    assert "These worked before the Boot options change and don't now:\nLIST" in first[0]
    assert "Boot options in Wheelhouse can change them back later." in first[0]
    last = tools.restart_update_wording("boot-options", True, "LIST")
    assert "These still don't work since the Boot options change:\nLIST" in last[0]
    assert "Recommended: Go back now. The computer restarts with the boot options you had before." in last[0]


# the command line

@pytest.fixture
def commands_line(monkeypatch):
    """The jobs the command line can start, replaced by notes of how they were called; no window."""
    called = []
    monkeypatch.setattr(tools, "GUI", False)
    monkeypatch.setattr(tools.ui, "TITLE", "Wheelhouse")
    for name in ("setup_checklist_at_first_login", "guide_at_login", "rolled_back_note", "settings_note", "unlock_note",
                 "restart_question"):
        monkeypatch.setattr(tools, name, lambda *args, job=name, **kw: called.append((job, args, kw)) or job)
    monkeypatch.setattr(tools, "TOOLS", [("alpha", "Alpha tool", "Does alpha", lambda: "alpha ran"),
                                         ("beta", "Beta tool", "Does beta", lambda: "beta ran")])
    return called


def test_run_command_starts_the_setup_checklist_at_first_login(commands_line):
    assert tools.run_command(["setup", "--first-login"]) == "setup_checklist_at_first_login"
    assert commands_line == [("setup_checklist_at_first_login", (), {})]


def test_run_command_installs_brave_for_webcam_control_though_it_is_not_in_the_tool_list(commands_line, monkeypatch):
    monkeypatch.setattr(tools, "UNLISTED_TOOLS", [("install-brave", "Webcam Control", "", lambda: "brave")])
    assert tools.run_command(["install-brave"]) == "brave"
    assert tools.ui.TITLE == "Webcam Control"
    assert "install-brave" not in [key for key, *_rest in tools.TOOLS]


def test_run_command_starts_the_guide_at_login(commands_line):
    assert tools.run_command(["guide", "--first-login"]) == "guide_at_login"


LARGER_NOTE = 2


@pytest.mark.parametrize("larger", ["rolled_back_note", "settings_note", "unlock_note"])
def test_run_command_gives_the_largest_of_the_notes(commands_line, monkeypatch, larger):
    for name in ("rolled_back_note", "settings_note", "unlock_note"):
        monkeypatch.setattr(tools, name, lambda name=name: LARGER_NOTE if name == larger else 0)
    assert tools.run_command(["rolled-back", "--at-login"]) == LARGER_NOTE


def test_run_command_asks_the_restart_question(commands_line):
    assert tools.run_command(["restart-question", "update", "last"]) == "restart_question"
    assert commands_line == [("restart_question", ("update", "last"), {})]


def test_run_command_runs_a_tool_by_name_under_its_own_title(commands_line):
    assert tools.run_command(["alpha"]) == "alpha ran"
    assert tools.ui.TITLE == "Alpha tool"
    assert tools.run_command(["beta"]) == "beta ran"
    assert tools.ui.TITLE == "Beta tool"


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


# Webcam Control in the setup checklist

ADD_WEBCAM = ["pkexec", tools.ADMIN_PROGRAM, "webcam-control", "on"]
NOT_ALLOWED = 126      # pkexec: the password window was closed


@pytest.fixture
def webcam(monkeypatch):
    """Webcam Control off, Brave installed, and every Webcam Control step noted."""
    state = types.SimpleNamespace(on=False, browsers=["com.brave.Browser"], installs=[])
    monkeypatch.setattr(tools.webcam, "is_on", lambda: state.on)
    monkeypatch.setattr(tools.webcam, "browsers_installed", lambda: state.browsers)
    monkeypatch.setattr(tools, "install_browser", lambda which: state.installs.append(which) or 0)
    return state


def test_the_webcam_step_asks_nothing_when_it_is_already_on(webcam, screen):
    webcam.on = True
    tools.webcam_step("w")
    assert (screen.asked, screen.jobs) == ([], [])


def test_the_webcam_step_asks_with_no_as_the_default_and_no_changes_nothing(webcam, screen):
    screen.answers = [None]
    tools.webcam_step("w")
    assert screen.asked[0][0].startswith("Add Webcam Control to Brave and Chrome?")
    assert screen.asked[0][1:] == ("Yes, add it", "No", None, "w")
    assert screen.no_first == [True]
    assert screen.jobs == []


def test_yes_adds_it_with_the_password_and_says_where_to_find_it(webcam, screen):
    screen.answers = ["ok"]
    tools.webcam_step("w")
    assert screen.jobs == [("Adding Webcam Control to Brave and Chrome.", ADD_WEBCAM, None, "w")]
    assert screen.texts()[0].startswith("Webcam Control is added. If Brave or Chrome is open")
    assert webcam.installs == []


def test_adding_it_that_fails_says_nothing_changed(webcam, screen):
    screen.codes = [NOT_ALLOWED]
    assert tools.webcam_on("w") == NOT_ALLOWED
    assert screen.said == [("warning", "Webcam Control wasn't added. Nothing changed.", "w")]
    assert screen.asked == []


@pytest.mark.parametrize(("answer", "installs"), [("ok", ["brave"]), ("extra", ["chrome"]), (None, [])])
def test_with_neither_browser_it_offers_brave_or_chrome_and_installs_only_the_one_picked(webcam, screen, answer,
                                                                                         installs):
    webcam.browsers = []
    screen.answers = [answer]
    assert tools.webcam_on("w") == 0
    assert screen.asked[0][1:4] == ("Install Brave", "Not now", "Install Chrome")
    assert "aren't installed" in screen.asked[0][0]
    assert "not by Google" in screen.asked[0][0]
    assert webcam.installs == installs
    assert screen.said == []


@pytest.mark.parametrize(("which", "installed"), [("brave", ("com.brave.Browser", "Brave")),
                                                  ("chrome", ("com.google.Chrome", "Google Chrome"))])
def test_each_browser_installs_through_the_flathub_install_every_app_uses(monkeypatch, which, installed):
    monkeypatch.setattr(flathub, "install", lambda app, name: (app, name))
    assert tools.install_browser(which) == installed


@pytest.mark.parametrize("which", ["brave", "chrome"])
def test_the_command_line_installs_each_browser_though_neither_is_in_the_tool_list(monkeypatch, which):
    monkeypatch.setattr(tools, "install_browser", lambda picked: f"installed {picked}")
    assert tools.run_command([f"install-{which}"]) == f"installed {which}"
    assert tools.ui.TITLE == "Webcam Control"


def test_the_checklist_lists_webcam_control_and_runs_it_last(monkeypatch, screen, tmp_path):
    ran = []
    for name in ("codecs_step", "disk_step", "apps_step", "webcam_step"):
        monkeypatch.setattr(tools, name, lambda w, step=name: ran.append((step, w)))
    monkeypatch.setattr(tools.health, "deployments", list)
    monkeypatch.setattr(tools, "DISK_UNLOCK_ON", tmp_path / "unlock-on")
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(tools.jobs, "SETUP_DONE", tmp_path / "state" / "setup-done")
    screen.answers = ["ok"]
    assert tools.setup_checklist() == 0
    assert (tmp_path / "state" / "setup-done").exists()       # Home stops offering Finish setting up
    assert "3. How to get apps\n4. Webcam Control, for meetings in the browser\n\n" in screen.asked[0][0]
    assert ran == [(step, "Setup checklist") for step in ("codecs_step", "disk_step", "apps_step", "webcam_step")]
    assert screen.said == [("info", "Setup is done. It's in Wheelhouse if you want it again.", "Setup checklist")]


def test_later_leaves_setup_to_finish(monkeypatch, screen, tmp_path):
    monkeypatch.setattr(tools.jobs, "SETUP_DONE", tmp_path / "setup-done")
    screen.answers = ["cancel"]
    assert tools.setup_checklist() == 1
    assert not (tmp_path / "setup-done").exists()


# full firmware storage, the startup partition and disk unlock after a Secure Boot change

FULL = ('{"Devices": [{"Name": "UEFI dbx", '
        '"UpdateError": "Not enough efivarfs space, requested 30.7 kB and got 8.6 kB"}]}')
REPORT = "dump-type0-1-1-1700000000-C-cfc8fc79-be2e-4ddc-97f0-9f98bfe298a0"
DELETE = ["pkexec", tools.ADMIN_PROGRAM, "crash-reports", "delete"]


@pytest.mark.parametrize(("answer", "blocked"), [
    ({"stdout": FULL}, ("30.7 kB", "8.6 kB")), ({"stdout": "{}"}, None), ({"returncode": 1, "stdout": FULL}, None),
    ({"error": OSError("no fwupdmgr")}, None)])
def test_firmware_storage_is_blocked_only_when_fwupd_says_so(commands, answer, blocked):
    commands.answer(*DEVICES, **answer)
    assert tools.firmware_storage_blocked() == blocked


def test_the_full_firmware_storage_steps_name_fwupds_numbers_and_the_factory_keys():
    text = tools.firmware_full_text("30.7 kB", "8.6 kB", False)
    assert text.startswith("Your computer's firmware storage is too full for a Secure Boot security update: it "
                           "has 8.6 kB free, and the update needs 30.7 kB.")
    assert "Restore Factory Keys" in text and "Allow Microsoft 3rd Party UEFI CA" in text
    assert "disk password" not in text
    assert tools.firmware_full_text("1 kB", "0 bytes", True).endswith(
        "Wheelhouse then offers to set up automatic unlock again.")


@pytest.fixture
def full_storage(monkeypatch, tmp_path):
    """Firmware storage with 8 KB free and disk unlock off; crash reports are added by the test."""
    reports = []
    monkeypatch.setattr(tools.bootspace, "crash_reports", lambda: reports)
    monkeypatch.setattr(tools, "DISK_UNLOCK_ON", tmp_path / "disk-unlock-on")
    return reports


def test_full_firmware_storage_without_crash_reports_gives_the_steps(full_storage, screen):
    tools.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert screen.asked == []
    assert screen.said == [("warning", tools.firmware_full_text("30.7 kB", "8.6 kB", False), "w")]


def test_full_firmware_storage_offers_to_delete_crash_reports_first(full_storage, screen):
    full_storage += [REPORT, REPORT]
    screen.answers = ["ok"]
    tools.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert screen.asked[0][0].startswith("Your computer's firmware storage holds crash reports left by a Linux")
    assert screen.jobs == [("Deleting old crash reports.", DELETE, None, "w")]
    assert screen.said == [("info", "Deleted. Restart the computer, then run Update firmware again: the firmware "
                                    "frees the room while it starts.", "w")]


def test_crash_reports_that_are_kept_or_not_deleted_leave_the_steps(full_storage, screen):
    full_storage.append(REPORT)
    screen.answers = [None, "ok"]
    tools.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert screen.asked[0][1] == "Delete"
    assert screen.jobs == []
    screen.codes = [126]
    tools.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert [kind for kind, _text, _title in screen.said] == ["warning", "warning", "warning"]
    assert screen.said[1][1] == "The administrator password wasn't given, so nothing was changed."


def test_firmware_says_how_to_make_room_instead_of_up_to_date(commands, screen, monkeypatch):
    screen.codes = [0]
    commands.answer(*UPDATES, returncode=tools.FWUPD_NOTHING_TO_DO)
    monkeypatch.setattr(tools, "firmware_storage_blocked", lambda: ("30.7 kB", "8.6 kB"))
    shown = []
    monkeypatch.setattr(tools, "firmware_storage_full", lambda *args: shown.append(args))
    assert tools.firmware() == 0
    assert shown == [("30.7 kB", "8.6 kB", "Update firmware")]
    assert screen.said == []


def test_firmware_still_offers_the_other_updates_when_storage_is_full(commands, screen, monkeypatch):
    screen.codes = [0]
    screen.answers = [None]
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    monkeypatch.setattr(tools, "firmware_storage_blocked", lambda: ("30.7 kB", "8.6 kB"))
    shown = []
    monkeypatch.setattr(tools, "firmware_storage_full", lambda *args: shown.append(args))
    assert tools.firmware() == 1
    assert shown == [("30.7 kB", "8.6 kB", "Update firmware")]
    assert screen.asked[0][0].startswith("Firmware updates are available for:")


@pytest.fixture
def unlock_failed(disk, monkeypatch, tmp_path):
    disk.write_text("")
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: True)
    monkeypatch.setattr(health, "UNLOCK_SET_UP_NOW", str(tmp_path / "set-up-now"))
    return disk


def test_no_unlock_question_once_it_was_set_up_again_since_this_start(unlock_failed, screen):
    (unlock_failed.parent / "set-up-now").write_text("")
    assert tools.unlock_note() == 0
    assert screen.asked == []


def test_no_unlock_question_when_unlock_is_off_or_worked(disk, screen, monkeypatch):
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: True)
    assert tools.unlock_note() == 0
    disk.write_text("")
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: False)
    assert tools.unlock_note() == 0
    assert screen.asked == []


def test_unlock_question_sets_it_up_again_with_the_disk_password(unlock_failed, screen):
    assert unlock_failed.exists()
    screen.answers = ["ok"]
    assert tools.unlock_note() == 0
    assert screen.asked[0] == (tools._(tools.UNLOCK_FAILED), "Set it up again", "Not now", None,
                               "Unlock disk automatically")
    assert screen.jobs == [("Setting up automatic disk unlock again.", ["pkexec", tools.SAFE, "disk-unlock", "on"],
                            "secret", "Unlock disk automatically")]
    assert screen.said == [("info", "It's set up again. From your next restart, the disk unlocks by itself.",
                            "Unlock disk automatically")]


def test_unlock_question_needs_the_answer_and_the_password(unlock_failed, screen):
    assert unlock_failed.exists()
    screen.answers = [None, "ok"]
    screen.passwords = [""]
    assert tools.unlock_note() == 1
    assert tools.unlock_note() == 1
    assert screen.jobs == []


def test_boot_space_says_when_there_is_room(screen, monkeypatch):
    monkeypatch.setattr(tools.bootspace, "boot_low", lambda: None)
    assert tools.boot_space() == 0
    assert screen.said == [("info", "The startup partition has room for the next update.", "Startup partition")]


ROOM = (150 * tools.BYTES_PER_MB, 268 * tools.BYTES_PER_MB, 1000 * tools.BYTES_PER_MB)


def test_boot_space_warns_with_the_sizes(screen, monkeypatch):
    monkeypatch.setattr(tools.bootspace, "boot_low", lambda: ROOM)
    assert tools.boot_space() == 0
    ((kind, text, title),) = screen.said
    assert (kind, title) == ("warning", "Startup partition")
    assert "It has 150.0 MB free, less than one new version needs (268.0 MB)" in text
    assert "It's 1000.0 MB on this computer." in text


@pytest.mark.parametrize(("pick", "test"), [(0, "firmware_test"), (1, "boot_test"), (2, "unlock_test")])
def test_each_test_message_shows_the_real_readings_and_changes_nothing(screen, monkeypatch, pick, test):
    monkeypatch.setattr(tools, test, lambda *_w: "readings")
    screen.picks = [pick]
    assert tools.test_messages() == 0
    assert screen.said == [("warning", "Test: real readings from this computer. Nothing was changed.\n\nreadings",
                            "Test warning messages")]
    assert screen.jobs == []
    assert len(screen.picked[0][2]) == len(tools.TEST_MESSAGES)


def firmware_now(monkeypatch, tmp_path, blocked=None):
    """12,345 bytes free in the firmware storage, disk unlock off, and what fwupd holds back."""
    monkeypatch.setattr(tools, "DISK_UNLOCK_ON", tmp_path / "disk-unlock-on")
    monkeypatch.setattr(tools.bootspace, "firmware_free", lambda: 12_345)
    monkeypatch.setattr(tools, "firmware_storage_blocked", lambda: blocked)


def test_the_firmware_test_checks_for_updates_then_says_nothing_is_held_back(monkeypatch, tmp_path, screen):
    firmware_now(monkeypatch, tmp_path)
    assert tools.firmware_test("w") == ("Measured now: 12.3 kB free in the firmware storage.\n\nThe firmware updater "
                                        "isn't holding back any update for room, so Update firmware doesn't show its "
                                        "warning. The fit check on the USB stick warns below 32.8 kB.")
    assert screen.jobs == [("Checking for firmware updates.", tools.FWUPD_REFRESH, None, "w")]


def test_the_firmware_test_shows_the_warning_with_fwupds_numbers(monkeypatch, tmp_path, screen):
    firmware_now(monkeypatch, tmp_path, ("30.7 kB", "8.6 kB"))
    found, said, warning = tools.firmware_test("w").split("\n\n", 2)
    assert said == ("The firmware updater says a Secure Boot update doesn't fit: it needs 30.7 kB and has 8.6 kB. So "
                    "Update firmware shows this warning:")
    assert warning == tools.firmware_full_text("30.7 kB", "8.6 kB", False)


def test_the_firmware_test_stops_when_updates_cannot_be_checked(monkeypatch, tmp_path, screen):
    firmware_now(monkeypatch, tmp_path)
    screen.codes = [1]
    assert tools.firmware_test("w") == ("Couldn't check for firmware updates. Check your internet connection and try "
                                        "again.")


def test_the_firmware_test_says_when_the_firmware_gives_no_number(monkeypatch):
    monkeypatch.setattr(tools.bootspace, "firmware_free", lambda: None)
    assert tools.firmware_test("w").startswith("This computer's firmware doesn't say how much room")


def test_the_boot_test_shows_the_measured_partition_and_the_warning_when_it_shows(monkeypatch):
    monkeypatch.setattr(tools.bootspace, "boot_room", lambda: (267_300_000, 267_800_000, ROOM[2]))
    found, said, warning = tools.boot_test().split("\n\n", 2)
    assert found == ("Measured now: the startup partition is 1000.0 MB, with 267.3 MB free. One new version (this "
                     "kernel and its startup files) takes 267.8 MB.")
    assert said == "That's less, so Home shows this warning:"
    assert warning.startswith("The startup partition holds the system's kernels. It has 267.3 MB free")


def test_the_boot_test_with_enough_room_shows_no_warning(monkeypatch):
    monkeypatch.setattr(tools.bootspace, "boot_room", lambda: (900 * tools.BYTES_PER_MB, *ROOM[1:]))
    assert tools.boot_test().endswith("\n\nThat's enough, so Home doesn't show its warning.")


def test_the_boot_test_says_when_it_cannot_measure(monkeypatch):
    monkeypatch.setattr(tools.bootspace, "boot_room", lambda: None)
    assert tools.boot_test() == "The startup partition isn't mounted here, so it can't be measured."


@pytest.mark.parametrize(("case", "shows"), [
    ((True, True, False), True), ((True, True, True), False), ((True, False, False), False),
    ((False, True, False), False)])
def test_the_unlock_test_reads_the_switch_and_this_starts_log(monkeypatch, tmp_path, case, shows):
    on, failed, set_up = case
    unlock_on, set_up_now = tmp_path / "disk-unlock-on", tmp_path / "set-up-now"
    if on:
        unlock_on.write_text("")
    if set_up:
        set_up_now.write_text("")
    monkeypatch.setattr(tools, "DISK_UNLOCK_ON", unlock_on)
    monkeypatch.setattr(health, "UNLOCK_SET_UP_NOW", str(set_up_now))
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: failed)
    found, verdict, *question = tools.unlock_test().split("\n\n", 2)
    assert found.startswith("Measured now: automatic disk unlock is " + ("on." if on else "off."))
    assert ("needed." if failed else "(or it can't be read).") in found
    assert verdict == ("So this question shows at your next login:" if shows else
                       "So the question doesn't show at login.")
    assert [q.startswith("Automatic disk unlock didn't work at this start") for q in question] == [True] * shows


def test_test_messages_can_be_closed(screen):
    screen.picks = [None]
    assert tools.test_messages() == 1
    assert screen.said == []


def test_the_startup_partition_command_is_known(monkeypatch):
    monkeypatch.setattr(tools, "boot_space", lambda: "boot space ran")
    monkeypatch.setattr(tools, "UNLISTED_TOOLS", [("boot-space", "Startup partition", "", tools.boot_space)])
    assert tools.run_command(["boot-space"]) == "boot space ran"


def test_the_tools_list_takes_each_jobs_name_and_line_from_evenkeel_os_jobs():
    assert [(key, name, about) for key, name, about, _fn in tools.TOOLS] == [
        (key, *evenkeel_os_jobs.JOBS[key]) for key, *_rest in tools.TOOLS]
    assert {key for key, *_rest in tools.TOOLS} == set(evenkeel_os_jobs.JOBS)


@pytest.mark.parametrize(("rc", "typed", "got"), [(0, "secret\n", "secret"), (0, "\n", None), (1, "", None)])
def test_the_password_box_has_the_usual_width_and_gives_what_was_typed(monkeypatch, commands, rc, typed, got):
    monkeypatch.setattr(tools, "GUI", True)
    commands.answer(tools.ui.DIALOGS, returncode=rc, stdout=typed)
    assert tools.password("Your disk password:") == got
    assert commands.ran[-1] == [tools.ui.DIALOGS, f"--title={tools.ui.TITLE}", f"--width={tools.ui.DIALOG_WIDTH}",
                                "--password", "--text=Your disk password:"]


def test_a_rollback_after_a_boot_options_change_says_where_to_see_them(monkeypatch, tmp_path, screen):
    monkeypatch.setattr(tools, "greenboot_state", lambda: "active")
    monkeypatch.setattr(tools, "ROLLED_BACK", tmp_path / "rolled-back")
    monkeypatch.setattr(tools, "ROLLED_BACK_SHOWN", tmp_path / "state" / "rolled-back-shown")
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(tools.health, "deployments", list)
    monkeypatch.setattr(tools, "what_broke", lambda _stamp: "")
    (tmp_path / "rolled-back").write_text("boot-options 1765000000\n")
    assert tools.rolled_back_note() == 0
    (kind, text, title), = screen.said
    assert (kind, title) == ("warning", "Automatic rollback")
    assert text.endswith("The setting that caused it isn't in use. Updates and disk, Boot options in Wheelhouse "
                         "shows what's in use now.")
    assert screen.notified == ["Your computer went back to the previous version."]
    assert (tmp_path / "state" / "rolled-back-shown").read_text() == "1765000000"


def test_the_guide_at_login_opens_wheelhouse_on_the_welcome_page(monkeypatch):
    opened = []
    monkeypatch.setattr(tools, "GUI", True)
    monkeypatch.setattr(tools.jobs, "GUIDE_HIDDEN", types.SimpleNamespace(exists=lambda: False))
    monkeypatch.setattr(tools.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(tools, "checklist_open", lambda: False)
    monkeypatch.setitem(sys.modules, "tools", tools)
    monkeypatch.setitem(sys.modules, "evenkeel_os_panel", types.SimpleNamespace(
        LOGIN_WELCOME="welcome page", open_window=lambda module, page: opened.append((module, page)) or 0))
    assert tools.guide_at_login() == 0
    assert opened == [(tools, "welcome page")]


def test_main_with_a_page_or_nothing_opens_wheelhouse_on_that_page_or_home(monkeypatch):
    opened = []
    monkeypatch.setattr(tools, "GUI", True)
    monkeypatch.setitem(sys.modules, "tools", tools)          # how it finds itself, as when it runs as a program
    monkeypatch.setitem(sys.modules, "evenkeel_os_panel", types.SimpleNamespace(
        open_window=lambda module, page: opened.append((module, page)) or 0))
    assert tools.main(["evenkeel-os-tools"]) == 0
    assert tools.main(["evenkeel-os-tools", "--page=look"]) == 0
    assert opened == [(tools, "home"), (tools, "look")]


def test_next_on_the_codecs_step_notes_it_was_answered_and_opens_the_codecs_window(monkeypatch, screen, commands,
                                                                                     tmp_path):
    monkeypatch.setattr(tools, "codecs_added", lambda: False)
    commands.answer("/usr/bin/evenkeel-os-codecs")
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(tools, "CODECS_ASKED", tmp_path / "state" / "codecs-asked")
    screen.answers = ["ok"]
    tools.codecs_step("Setup checklist")
    assert (tmp_path / "state" / "codecs-asked").exists()
    assert commands.ran[-1] == ["/usr/bin/evenkeel-os-codecs", "gui", "--no-restart"]


def test_dont_show_again_at_first_login_notes_it_and_stops(monkeypatch, screen, tmp_path):
    monkeypatch.setattr(tools, "GUI", True)
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    for name in ("SETUP_SHOWN", "CODECS_ASKED"):
        monkeypatch.setattr(tools, name, tmp_path / "state" / name.lower())
    screen.answers = ["extra"]
    assert tools.setup_checklist_at_first_login() == 1
    assert (tmp_path / "state" / "setup_shown").exists()


def test_the_checklist_at_first_login_is_not_asked_again_once_shown_or_when_there_is_no_screen(monkeypatch, screen,
                                                                                               tmp_path):
    monkeypatch.setattr(tools, "GUI", True)
    shown = tmp_path / "setup_shown"
    monkeypatch.setattr(tools, "SETUP_SHOWN", shown)
    monkeypatch.setattr(tools, "CODECS_ASKED", tmp_path / "codecs_asked")
    shown.touch()
    assert tools.setup_checklist_at_first_login() == 0
    shown.unlink()
    monkeypatch.setattr(tools, "GUI", False)
    assert tools.setup_checklist_at_first_login() == 0
    assert screen.asked == []


def test_start_at_first_login_notes_it_and_runs_the_steps(monkeypatch, screen, tmp_path):
    ran = []
    monkeypatch.setattr(tools, "GUI", True)
    monkeypatch.setattr(tools, "setup_steps", lambda answer: ran.append(answer) or 0)
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    for name in ("SETUP_SHOWN", "CODECS_ASKED"):
        monkeypatch.setattr(tools, name, tmp_path / "state" / name.lower())
    screen.answers = ["ok"]
    assert tools.setup_checklist_at_first_login() == 0
    assert (tmp_path / "state" / "setup_shown").exists()
    assert ran == ["ok"]
    assert screen.asked[0][3] == "Don't show again"


def test_later_at_first_login_asks_again_next_time(monkeypatch, screen, tmp_path):
    monkeypatch.setattr(tools, "GUI", True)
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    for name in ("SETUP_SHOWN", "CODECS_ASKED"):
        monkeypatch.setattr(tools, name, tmp_path / "state" / name.lower())
    screen.answers = ["cancel"]
    assert tools.setup_checklist_at_first_login() == 1
    assert not (tmp_path / "state" / "setup_shown").exists()


def test_the_checklist_from_wheelhouse_has_no_dont_show_again_button(monkeypatch, screen):
    screen.answers = ["cancel"]
    tools.setup_checklist()
    assert screen.asked[0][3] is None


def test_the_settings_note_is_said_once_for_each_repair(monkeypatch, screen, commands, tmp_path):
    commands.answer("gsettings", stdout="'24h'\n")
    now = int(time.time())
    repaired = tmp_path / "repaired"
    repaired.write_text(f"repair {now} {now}\n/etc/fstab\n")
    monkeypatch.setattr(tools, "greenboot_state", lambda: "active")
    monkeypatch.setattr(tools, "SETTINGS_REPAIRED", repaired)
    monkeypatch.setattr(tools.jobs, "STATE", tmp_path / "state")
    monkeypatch.setattr(tools, "SETTINGS_SHOWN", tmp_path / "state" / "settings-shown")
    assert tools.settings_note() == 0
    assert (tmp_path / "state" / "settings-shown").read_text() == str(now)
    assert screen.notified == ["Your computer put back missing system settings."]
    assert tools.settings_note() == 0
    assert len(screen.said) == 1


def test_a_versions_date_gets_its_time_only_when_the_other_one_is_from_the_same_day(monkeypatch):
    monkeypatch.setattr(tools.ui, "date_text", lambda t: "date")
    monkeypatch.setattr(tools.ui, "date_time_text", lambda t: "date and time")
    first, same_day, other_day = ({"timestamp": stamp} for stamp in (1_700_000_000, 1_700_000_600, 1_700_200_000))
    assert tools.when(first) == "date"
    assert tools.when(first, same_day) == "date and time"
    assert tools.when(first, other_day) == "date"


# the programs the tools start, from evenkeel_os_paths

def test_turning_automatic_updates_off_runs_the_admin_helper(screen, monkeypatch):
    monkeypatch.setattr(tools, "updates_on", lambda: True)
    monkeypatch.setattr(tools, "paused_until", lambda: None)
    screen.answers = ["ok"]
    assert tools.updates() == 0
    assert screen.jobs == [("Turning off automatic updates.", ["pkexec", tools.ADMIN_PROGRAM, "updates", "off"], None,
                            "Automatic updates")]


def test_switching_the_layout_asks_the_layout_program_then_runs_it(screen, commands):
    commands.answer(tools.LAYOUT_PROGRAM, stdout="current\n")
    screen.answers = ["ok"]
    assert tools.layout() == 0
    assert screen.jobs == [("Switching the desktop layout.", [tools.LAYOUT_PROGRAM, "windows"], None, "Desktop layout")]


def test_get_a_vpn_runs_install_package_file_and_passes_on_its_exit_code(commands):
    commands.answer(tools.PACKAGES_PROGRAM, "vpn", returncode=VPN_EXIT)
    assert tools.get_vpn() == VPN_EXIT


def test_the_checklist_opens_install_package_file_then_asks_again(screen, commands):
    commands.answer(tools.PACKAGES_PROGRAM, "install")
    screen.answers = ["extra", "cancel"]
    tools.apps_step("w")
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
