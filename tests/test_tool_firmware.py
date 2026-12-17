import json

import evenkeel_os_bootspace
import pytest
from evenkeel_os_paths import ADMIN_PROGRAM
from tool_fakes import ROOM, common_tool, firmware_tool, tests_tool, tools

REFRESH = ["fwupdmgr", "refresh", "--force", "--no-remote-check", "--no-metadata-check", "--no-unreported-check"]
UPDATES = ["fwupdmgr", "get-updates", "--json", "--no-unreported-check", "--no-metadata-check"]
DEVICES = ["fwupdmgr", "get-devices", "--json"]
DOCK = {"Devices": [{"Name": "Dock", "Version": "1.0", "Releases": [{"Version": "2.0"}]}, {}]}


def test_firmware_stops_when_the_update_list_cannot_be_refreshed(screen):
    screen.codes = [1]
    assert firmware_tool.firmware() == 1
    assert screen.jobs[0][1] == REFRESH
    assert screen.said == [("warning", "Couldn't check for firmware updates. Check your internet connection and "
                            "try again.", "Update firmware")]


def test_firmware_lines_name_each_device_and_its_versions(commands, screen):
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    assert firmware_tool.firmware_update_lines("w") == ["  - Dock: 1.0 to 2.0", "  - A device: ? to ?"]


@pytest.mark.parametrize("answer", [
    {"stdout": "[]"}, {"stdout": "{not json"}, {"returncode": 1, "stdout": "{}"}, {"returncode": 9, "stdout": "{}"},
    {"error": OSError("no fwupdmgr")},
])
def test_firmware_lines_say_when_the_list_cannot_be_read(commands, screen, answer):
    commands.answer(*UPDATES, **answer)
    assert firmware_tool.firmware_update_lines("w") is None
    assert screen.said == [("warning", "Couldn't check for firmware updates. Try again later.", "w")]


def test_firmware_lines_are_empty_when_nothing_is_to_do(commands, screen):
    commands.answer(*UPDATES, returncode=firmware_tool.FWUPD_NOTHING_TO_DO)
    assert firmware_tool.firmware_update_lines("w") == []
    assert screen.said == []


def test_firmware_says_it_is_up_to_date(commands, screen):
    screen.codes = [0]
    commands.answer(*DEVICES, stdout="{}")
    commands.answer(*UPDATES, stdout="{}")
    assert firmware_tool.firmware() == 0
    assert screen.said == [("info", "Your computer's firmware is up to date.", "Update firmware")]


def test_firmware_stops_when_the_list_cannot_be_read(commands, screen):
    commands.answer(*UPDATES, returncode=1)
    assert firmware_tool.firmware() == 1
    assert screen.said[0][1] == "Couldn't check for firmware updates. Try again later."


def test_firmware_asks_with_the_devices_and_a_note_about_disk_unlock(screen, monkeypatch, tmp_path):
    screen.answers = ["ok", "ok", None]
    assert firmware_tool.firmware_update_accepted(["  - Dock: 1.0 to 2.0"], "w")
    assert screen.asked[0][0].startswith("Firmware updates are available for:\n  - Dock: 1.0 to 2.0\n\n")
    assert "Unlock disk automatically is on" not in screen.asked[0][0]
    unlock_on = tmp_path / "disk-unlock-on"
    unlock_on.write_text("")
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", unlock_on)
    assert firmware_tool.firmware_update_accepted([], "w")
    assert screen.asked[1][0].endswith("Wheelhouse then offers to set up automatic unlock again.")
    assert not firmware_tool.firmware_update_accepted([], "w")
    assert screen.asked[2][1:] == ("Update", None, None, "w")


def test_firmware_stops_when_the_update_is_not_wanted(commands, screen):
    screen.codes = [0]
    screen.answers = [None]
    commands.answer(*DEVICES, stdout="{}")
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    assert firmware_tool.firmware() == 1
    assert [job[0] for job in screen.jobs] == ["Checking for firmware updates."]


def test_firmware_updates_and_offers_a_restart(commands, screen):
    screen.codes = [0, 0]
    screen.answers = ["ok"]
    commands.answer(*DEVICES, stdout="{}")
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    assert firmware_tool.firmware() == 0
    assert screen.jobs[1][1][:3] == ["fwupdmgr", "update", "--assume-yes"]
    assert screen.notified == ["Firmware updated."]
    assert screen.restarts == [("Firmware updated. Some updates finish while the computer restarts.", "")]


def test_install_firmware_with_nothing_to_do_says_it_is_up_to_date(screen):
    screen.codes = [firmware_tool.FWUPD_NOTHING_TO_DO]
    assert firmware_tool.install_firmware("Up to date text", "w") == 0
    assert screen.said == [("info", "Up to date text", "w")]


def test_install_firmware_that_fails_says_so(screen):
    screen.codes = [1]
    assert firmware_tool.install_firmware("Up to date text", "w") == 1
    assert screen.said == [("warning", "The firmware update didn't finish. Try again later.", "w")]
    assert screen.restarts == []


FULL = ('{"Devices": [{"Name": "UEFI dbx", '
        '"UpdateError": "Not enough efivarfs space, requested 30.7 kB and got 8.6 kB"}]}')
REPORT = "dump-type0-1-1-1700000000-C-cfc8fc79-be2e-4ddc-97f0-9f98bfe298a0"
DELETE = ["pkexec", ADMIN_PROGRAM, "crash-reports", "delete"]


@pytest.mark.parametrize(("answer", "blocked"), [
    ({"stdout": FULL}, ("30.7 kB", "8.6 kB")), ({"stdout": "{}"}, None), ({"returncode": 1, "stdout": FULL}, None),
    ({"error": OSError("no fwupdmgr")}, None)])
def test_firmware_storage_is_blocked_only_when_fwupd_says_so(commands, answer, blocked):
    commands.answer(*DEVICES, **answer)
    assert firmware_tool.firmware_storage_blocked() == blocked


def test_the_full_firmware_storage_steps_name_fwupds_numbers_and_the_factory_keys():
    text = firmware_tool.firmware_full_text("30.7 kB", "8.6 kB", False)
    assert text.startswith("Your computer's firmware storage is too full for a Secure Boot security update: it "
                           "has 8.6 kB free, and the update needs 30.7 kB.")
    assert "Restore Factory Keys" in text and "Allow Microsoft 3rd Party UEFI CA" in text
    assert "disk password" not in text
    assert firmware_tool.firmware_full_text("1 kB", "0 bytes", True).endswith(
        "Wheelhouse then offers to set up automatic unlock again.")


@pytest.fixture
def full_storage(monkeypatch, tmp_path):
    """Firmware storage with 8 KB free and disk unlock off; crash reports are added by the test."""
    reports = []
    monkeypatch.setattr(evenkeel_os_bootspace, "crash_reports", lambda: reports)
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", tmp_path / "disk-unlock-on")
    return reports


def test_full_firmware_storage_without_crash_reports_gives_the_steps(full_storage, screen):
    firmware_tool.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert screen.asked == []
    assert screen.said == [("warning", firmware_tool.firmware_full_text("30.7 kB", "8.6 kB", False), "w")]


def test_full_firmware_storage_offers_to_delete_crash_reports_first(full_storage, screen):
    full_storage += [REPORT, REPORT]
    screen.answers = ["ok"]
    firmware_tool.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert screen.asked[0][0].startswith("Your computer's firmware storage holds crash reports left by a Linux")
    assert screen.jobs == [("Deleting old crash reports.", DELETE, None, "w")]
    assert screen.said == [("info", "Deleted. Restart the computer, then run Update firmware again: the firmware "
                                    "frees the room while it starts.", "w")]


def test_crash_reports_that_are_kept_or_not_deleted_leave_the_steps(full_storage, screen):
    full_storage.append(REPORT)
    screen.answers = [None, "ok"]
    firmware_tool.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert screen.asked[0][1] == "Delete"
    assert screen.jobs == []
    screen.codes = [126]
    firmware_tool.firmware_storage_full("30.7 kB", "8.6 kB", "w")
    assert [kind for kind, _text, _title in screen.said] == ["warning", "warning", "warning"]
    assert screen.said[1][1] == "The administrator password wasn't given, so nothing was changed."


def test_firmware_says_how_to_make_room_instead_of_up_to_date(commands, screen, monkeypatch):
    screen.codes = [0]
    commands.answer(*UPDATES, returncode=firmware_tool.FWUPD_NOTHING_TO_DO)
    monkeypatch.setattr(firmware_tool, "firmware_storage_blocked", lambda: ("30.7 kB", "8.6 kB"))
    shown = []
    monkeypatch.setattr(firmware_tool, "firmware_storage_full", lambda *args: shown.append(args))
    assert firmware_tool.firmware() == 0
    assert shown == [("30.7 kB", "8.6 kB", "Update firmware")]
    assert screen.said == []


def test_firmware_still_offers_the_other_updates_when_storage_is_full(commands, screen, monkeypatch):
    screen.codes = [0]
    screen.answers = [None]
    commands.answer(*UPDATES, stdout=json.dumps(DOCK))
    monkeypatch.setattr(firmware_tool, "firmware_storage_blocked", lambda: ("30.7 kB", "8.6 kB"))
    shown = []
    monkeypatch.setattr(firmware_tool, "firmware_storage_full", lambda *args: shown.append(args))
    assert firmware_tool.firmware() == 1
    assert shown == [("30.7 kB", "8.6 kB", "Update firmware")]
    assert screen.asked[0][0].startswith("Firmware updates are available for:")


def test_boot_space_says_when_there_is_room(screen, monkeypatch):
    monkeypatch.setattr(evenkeel_os_bootspace, "boot_low", lambda: None)
    assert firmware_tool.boot_space() == 0
    assert screen.said == [("info", "The startup partition has room for the next update.", "Startup partition")]


def test_boot_space_warns_with_the_sizes(screen, monkeypatch):
    monkeypatch.setattr(evenkeel_os_bootspace, "boot_low", lambda: ROOM)
    assert firmware_tool.boot_space() == 0
    ((kind, text, title),) = screen.said
    assert (kind, title) == ("warning", "Startup partition")
    assert "It has 150.0 MB free, less than one new version needs (268.0 MB)" in text
    assert "It's 1000.0 MB on this computer." in text


def test_the_boot_test_with_enough_room_shows_no_warning(monkeypatch):
    monkeypatch.setattr(evenkeel_os_bootspace, "boot_room", lambda: (900 * firmware_tool.BYTES_PER_MB, *ROOM[1:]))
    assert tests_tool.boot_test().endswith("\n\nThat's enough, so Home doesn't show its warning.")


def test_the_startup_partition_command_is_known(monkeypatch):
    monkeypatch.setattr(firmware_tool, "boot_space", lambda: "boot space ran")
    monkeypatch.setattr(tools, "UNLISTED_TOOLS", [("boot-space", "Startup partition", "", firmware_tool.boot_space)])
    assert tools.run_command(["boot-space"]) == "boot space ran"
