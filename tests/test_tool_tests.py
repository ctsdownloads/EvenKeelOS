
import evenkeel_os_bootspace
import evenkeel_os_health as health
import pytest
from evenkeel_os_paths import ADMIN_PROGRAM
from tool_fakes import ROOM, common_tool, firmware_tool, tests_tool


def test_rollback_test_removes_the_marker_of_a_running_test_copy(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: "freeze")
    screen.answers = ["ok"]
    assert tests_tool.test_rollback() == 0
    assert "running a test copy (Freeze) as its normal version" in screen.asked[0][0]
    assert screen.jobs == [("Removing the test marker.", ["pkexec", ADMIN_PROGRAM, "test-rollback", "clear"],
                            None, "Test automatic rollback")]
    assert screen.restarts == [("The test marker is removed. The version without it starts at your next restart.",
                                "")]


def test_removing_a_test_marker_names_a_test_it_does_not_know_as_it_is(screen):
    screen.answers = [None]
    assert tests_tool.remove_test_marker("mystery", "w") == 1
    assert "running a test copy (mystery)" in screen.asked[0][0]


def test_removing_a_test_marker_that_fails_says_why(screen):
    screen.answers = ["ok"]
    screen.codes = [126]
    assert tests_tool.remove_test_marker("freeze", "w") == 1
    assert screen.said == [("warning", "The administrator password wasn't given, so nothing was changed.", "w")]


def test_picking_no_test_stops(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: None)
    screen.picks = [None]
    assert tests_tool.test_rollback() == 1
    text, columns, rows, size = screen.picked[0]
    assert (text, columns, size) == ("Pick a problem to test. Your computer should fix it by itself.",
                                     ["Problem", "What happens"], tests_tool.TEST_LIST_SIZE)
    assert rows[0] == ("Quick test", "A start-up check fails")
    assert rows[-1] == ("Important settings deleted", "Settings are really deleted")
    assert len(rows) == len(tests_tool.ROLLBACK_TESTS) + 1


def test_the_last_choice_is_the_settings_test(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(tests_tool, "test_settings", lambda w: ("settings", w))
    screen.picks = [len(tests_tool.ROLLBACK_TESTS)]
    assert tests_tool.test_rollback() == ("settings", "Test automatic rollback")


def test_any_other_choice_starts_that_test(screen, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(tests_tool, "start_rollback_test", lambda kind, name, see, w: (kind, name, w))
    screen.picks = [1]
    assert tests_tool.test_rollback() == ("no-login-screen", "No login screen", "Test automatic rollback")


def test_a_test_before_login_warns_that_it_restarts_without_asking(screen):
    screen.answers = ["ok"]
    assert tests_tool.start_rollback_test("quick", "Quick test", "A start-up check fails on purpose.", "w") == 0
    asked = screen.asked[0][0]
    assert asked.startswith("Quick test: A start-up check fails on purpose.\n\nWhen it comes back")
    assert "it restarts without asking and ends by itself." in asked
    assert screen.jobs == [("Making the test copy.", ["pkexec", ADMIN_PROGRAM, "test-rollback", "quick"], None,
                            "w")]
    assert screen.restarts == [("The test copy (Quick test) is ready. It starts at your next restart.",
                                "A start-up check fails on purpose.")]


def test_a_test_after_login_explains_the_login_window(screen):
    screen.answers = ["ok"]
    assert tests_tool.start_rollback_test("sound", "Sound driver blocked", "No sound.", "w") == 0
    assert "unless the steps say to. Save your work first.\n\nThe test copy takes" in screen.asked[0][0]
    assert screen.restarts[0][1].startswith("No sound. Log in when the login screen shows.")


def test_a_test_that_is_declined_runs_nothing(screen):
    screen.answers = [None]
    assert tests_tool.start_rollback_test("quick", "Quick test", "See.", "w") == 1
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
    assert tests_tool.start_rollback_test("wifi", "Wi-Fi driver blocked", "No Wi-Fi.", "w") == 1
    assert screen.said[0][0] == "warning"
    assert screen.said[0][1].startswith(text)
    assert screen.restarts == []


def test_a_test_that_fails_for_another_reason_says_nothing_changed(screen):
    screen.answers = ["ok"]
    screen.codes = [1]
    assert tests_tool.start_rollback_test("wifi", "Wi-Fi driver blocked", "No Wi-Fi.", "w") == 1
    assert screen.said[0][1].startswith("It didn't work, and nothing was changed.")


def test_the_problems_name_the_test_and_include_the_refusals():
    problems = tests_tool.rollback_test_problems("The test")
    assert set(problems) == {4, 5, 6, health.NO_SAVED_LIST, health.NOTHING_TO_BREAK, health.BUILT_IN_DRIVERS}
    assert problems[health.NOTHING_TO_BREAK].startswith("The test can't run here")
    assert problems[6].startswith("This computer is running a test copy.")


@pytest.mark.parametrize(("pick", "test"), [(0, "firmware_test"), (1, "boot_test"), (2, "unlock_test")])
def test_each_test_message_shows_the_real_readings_and_changes_nothing(screen, monkeypatch, pick, test):
    monkeypatch.setattr(tests_tool, test, lambda *_w: "readings")
    screen.picks = [pick]
    assert tests_tool.test_messages() == 0
    assert screen.said == [("warning", "Test: real readings from this computer. Nothing was changed.\n\nreadings",
                            "Test warning messages")]
    assert screen.jobs == []
    assert len(screen.picked[0][2]) == len(tests_tool.TEST_MESSAGES)


def firmware_now(monkeypatch, tmp_path, blocked=None):
    """12,345 bytes free in the firmware storage, disk unlock off, and what fwupd holds back."""
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", tmp_path / "disk-unlock-on")
    monkeypatch.setattr(evenkeel_os_bootspace, "firmware_free", lambda: 12_345)
    monkeypatch.setattr(firmware_tool, "firmware_storage_blocked", lambda: blocked)


def test_the_firmware_test_checks_for_updates_then_says_nothing_is_held_back(monkeypatch, tmp_path, screen):
    firmware_now(monkeypatch, tmp_path)
    assert tests_tool.firmware_test("w") == (
        "Measured now: 12.3 kB free in the firmware storage.\n\nThe firmware updater isn't holding back any update "
        "for room, so Update firmware doesn't show its warning. The fit check on the USB stick warns below 32.8 kB.")
    assert screen.jobs == [("Checking for firmware updates.", firmware_tool.FWUPD_REFRESH, None, "w")]


def test_the_firmware_test_shows_the_warning_with_fwupds_numbers(monkeypatch, tmp_path, screen):
    firmware_now(monkeypatch, tmp_path, ("30.7 kB", "8.6 kB"))
    found, said, warning = tests_tool.firmware_test("w").split("\n\n", 2)
    assert said == ("The firmware updater says a Secure Boot update doesn't fit: it needs 30.7 kB and has 8.6 kB. So "
                    "Update firmware shows this warning:")
    assert warning == firmware_tool.firmware_full_text("30.7 kB", "8.6 kB", False)


def test_the_firmware_test_stops_when_updates_cannot_be_checked(monkeypatch, tmp_path, screen):
    firmware_now(monkeypatch, tmp_path)
    screen.codes = [1]
    assert tests_tool.firmware_test("w") == ("Couldn't check for firmware updates. Check your internet connection "
                                             "and try again.")


def test_the_firmware_test_says_when_the_firmware_gives_no_number(monkeypatch):
    monkeypatch.setattr(evenkeel_os_bootspace, "firmware_free", lambda: None)
    assert tests_tool.firmware_test("w").startswith("This computer's firmware doesn't say how much room")


def test_the_boot_test_shows_the_measured_partition_and_the_warning_when_it_shows(monkeypatch):
    monkeypatch.setattr(evenkeel_os_bootspace, "boot_room", lambda: (267_300_000, 267_800_000, ROOM[2]))
    found, said, warning = tests_tool.boot_test().split("\n\n", 2)
    assert found == ("Measured now: the startup partition is 1000.0 MB, with 267.3 MB free. One new version (this "
                     "kernel and its startup files) takes 267.8 MB.")
    assert said == "That's less, so Home shows this warning:"
    assert warning.startswith("The startup partition holds the system's kernels. It has 267.3 MB free")


def test_the_boot_test_says_when_it_cannot_measure(monkeypatch):
    monkeypatch.setattr(evenkeel_os_bootspace, "boot_room", lambda: None)
    assert tests_tool.boot_test() == "The startup partition isn't mounted here, so it can't be measured."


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
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", unlock_on)
    monkeypatch.setattr(health, "UNLOCK_SET_UP_NOW", str(set_up_now))
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: failed)
    found, verdict, *question = tests_tool.unlock_test().split("\n\n", 2)
    assert found.startswith("Measured now: automatic disk unlock is " + ("on." if on else "off."))
    assert ("needed." if failed else "(or it can't be read).") in found
    assert verdict == ("So this question shows at your next login:" if shows else
                       "So the question doesn't show at login.")
    assert [q.startswith("Automatic disk unlock didn't work at this start") for q in question] == [True] * shows


def test_test_messages_can_be_closed(screen):
    screen.picks = [None]
    assert tests_tool.test_messages() == 1
    assert screen.said == []


def test_the_settings_test_says_exactly_what_it_deletes_and_can_be_declined(screen):
    screen.answers = ["cancel"]
    assert tests_tool.test_settings("Test automatic rollback") == 1
    text, ok, _cancel, _extra, _title = screen.asked[0]
    assert text.startswith("Important settings deleted: Important system settings are really deleted")
    assert "(/etc/passwd, /etc/shadow, /etc/group, /etc/gshadow)" in text
    assert ok == "Delete and restart"
    assert screen.jobs == []


@pytest.mark.parametrize(("rc", "start"), [
    (4, "This computer can't go back by itself"), (5, "An update is waiting for a restart."),
    (6, "This computer is running a test copy."), (7, "The computer hasn't saved a copy of its settings"),
    (8, "There's no earlier version to fall back to"), (9, "Another version is set to start at your next restart"),
    (10, "The settings are deleted, but the computer didn't restart."),
    (11, "The earlier version doesn't have the settings repair yet"),
    (126, "The administrator password wasn't given, so nothing was changed."), (1, "It didn't work.\n\nThe details")])
def test_a_settings_test_that_cannot_run_says_why(screen, rc, start):
    screen.answers = ["ok"]
    screen.codes = [rc]
    assert tests_tool.test_settings("Test automatic rollback") == 1
    assert screen.jobs == [("Deleting the settings.", ["pkexec", tests_tool.SETTINGS_TEST], None,
                            "Test automatic rollback")]
    [(kind, text, title)] = screen.said
    assert (kind, title) == ("warning", "Test automatic rollback")
    assert text.startswith(start)


def test_a_settings_test_that_runs_says_nothing_as_the_computer_restarts(screen):
    screen.answers = ["ok"]
    assert tests_tool.test_settings("Test automatic rollback") == 0
    assert screen.said == []


def test_the_freeze_after_sleep_test_says_to_save_before_test_now(screen):
    screen.answers = ["ok"]
    assert tests_tool.start_rollback_test("sleep", "Freeze after sleep", "Click Test now.", "w") == 0
    assert "Save your work before you click Test now" in screen.asked[0][0]
