
import types

import evenkeel_os_health as health
import evenkeel_os_ui
import pytest
from evenkeel_os_paths import SAFE_PROGRAM
from tool_fakes import common_tool, disk_tool, everywhere


@pytest.fixture
def disk(monkeypatch, screen, tmp_path):
    """An encrypted disk with a TPM and Secure Boot on; unlock is off until the file is written."""
    unlock_on = tmp_path / "disk-unlock-on"
    monkeypatch.setattr(common_tool, "DISK_UNLOCK_ON", unlock_on)
    monkeypatch.setattr(health, "luks_uuids", lambda: ["uuid"])
    monkeypatch.setattr(health, "has_tpm", lambda: True)
    monkeypatch.setattr(health, "secure_boot_on", lambda: True)
    screen.passwords = ["secret"]
    return unlock_on


def test_disk_unlock_has_nothing_to_do_without_an_encrypted_disk(disk, screen, monkeypatch):
    monkeypatch.setattr(health, "luks_uuids", list)
    assert disk_tool.disk_unlock() == 0
    assert screen.texts() == ["Your disk isn't encrypted, so there's no disk password to skip. Nothing to do."]


def test_disk_unlock_has_nothing_to_do_without_a_tpm(disk, screen, monkeypatch):
    monkeypatch.setattr(health, "has_tpm", lambda: False)
    assert disk_tool.disk_unlock() == 0
    assert screen.texts() == ["This computer has no security chip (TPM) that can do this, so the disk password "
                              "stays."]


def test_disk_unlock_that_is_on_goes_to_turning_it_off(disk, screen, monkeypatch):
    disk.write_text("")
    monkeypatch.setattr(disk_tool, "turn_off_disk_unlock", lambda w: ("off", w))
    monkeypatch.setattr(disk_tool, "turn_on_disk_unlock", lambda in_checklist, w: ("on", in_checklist, w))
    assert disk_tool.disk_unlock() == ("off", "Unlock disk automatically")
    disk.unlink()
    assert disk_tool.disk_unlock(in_checklist=True) == ("on", True, "Unlock disk automatically")


def test_turning_off_disk_unlock_needs_the_answer_and_the_password(disk, screen):
    screen.answers = [None, "ok", "ok"]
    screen.passwords = [None, "secret"]
    assert disk_tool.turn_off_disk_unlock("w") == 1
    assert disk_tool.turn_off_disk_unlock("w") == 1
    assert screen.jobs == []
    assert disk_tool.turn_off_disk_unlock("w") == 0
    assert screen.jobs == [("Turning off automatic disk unlock.", ["pkexec", SAFE_PROGRAM, "disk-unlock", "off"],
                            "secret", "w")]
    assert screen.said == [("info", "Unlock disk automatically is off. From your next start, the computer asks for "
                            "the disk password again.", "w")]


def test_turning_off_disk_unlock_that_fails_says_why(disk, screen):
    screen.answers = ["ok"]
    screen.codes = [health.WRONG_DISK_PASSWORD]
    assert disk_tool.turn_off_disk_unlock("w") == 1
    assert screen.said == [("warning", "That isn't the disk password, so nothing was changed. Try again.", "w")]


def test_the_question_for_turning_on_depends_on_secure_boot(disk, screen, monkeypatch):
    screen.answers = ["ok", "ok", "ok"]
    assert disk_tool.ask_to_turn_on_disk_unlock("w") == "ok"
    assert screen.asked[0][1] == "Turn on"
    assert "Recommended: Turn on." in screen.asked[0][0]
    monkeypatch.setattr(health, "secure_boot_on", lambda: False)
    assert disk_tool.ask_to_turn_on_disk_unlock("w") == "ok"
    assert screen.asked[1][1] == "Turn on anyway"
    assert "Secure Boot is off on this computer" in screen.asked[1][0]
    monkeypatch.setattr(health, "secure_boot_on", lambda: None)
    disk_tool.ask_to_turn_on_disk_unlock("w")
    assert screen.asked[2][1] == "Turn on"


def test_turning_on_disk_unlock_needs_the_answer_and_the_password(disk, screen):
    screen.answers = [None, "ok"]
    screen.passwords = [None]
    assert disk_tool.turn_on_disk_unlock(False, "w") == 1
    assert disk_tool.turn_on_disk_unlock(False, "w") == 1
    assert screen.jobs == []


def test_turning_on_disk_unlock_offers_a_restart(disk, screen):
    screen.answers = ["ok"]
    assert disk_tool.turn_on_disk_unlock(False, "w") == 0
    assert screen.jobs == [("Turning on automatic disk unlock.", ["pkexec", SAFE_PROGRAM, "disk-unlock", "on"],
                            "secret", "w")]
    assert screen.restarts == [("It's on. From your next restart, the disk unlocks by itself.", "")]
    assert screen.said == []


def test_turning_on_disk_unlock_from_the_checklist_only_says_so(disk, screen):
    screen.answers = ["ok"]
    assert disk_tool.turn_on_disk_unlock(True, "w") == 0
    assert screen.said == [("info", "It's on. From your next restart, the disk unlocks by itself.", "w")]
    assert screen.restarts == []


def test_turning_on_disk_unlock_that_fails_says_why(disk, screen):
    screen.answers = ["ok"]
    screen.codes = [health.DISK_PASSWORD_LOCKED]
    assert disk_tool.turn_on_disk_unlock(False, "w") == 1
    assert screen.said[0][1].startswith("That was the wrong disk password too many times")


@pytest.fixture
def unlock_failed(disk, monkeypatch, tmp_path):
    disk.write_text("")
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: True)
    monkeypatch.setattr(health, "UNLOCK_SET_UP_NOW", str(tmp_path / "set-up-now"))
    return disk


def test_no_unlock_question_once_it_was_set_up_again_since_this_start(unlock_failed, screen):
    (unlock_failed.parent / "set-up-now").write_text("")
    assert disk_tool.unlock_note() == 0
    assert screen.asked == []


def test_no_unlock_question_when_unlock_is_off_or_worked(disk, screen, monkeypatch):
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: True)
    assert disk_tool.unlock_note() == 0
    disk.write_text("")
    monkeypatch.setattr(health, "disk_unlock_failed", lambda: False)
    assert disk_tool.unlock_note() == 0
    assert screen.asked == []


def test_unlock_question_sets_it_up_again_with_the_disk_password(unlock_failed, screen):
    assert unlock_failed.exists()
    screen.answers = ["ok"]
    assert disk_tool.unlock_note() == 0
    assert screen.asked[0] == (evenkeel_os_ui._(disk_tool.UNLOCK_FAILED), "Set it up again", "Not now", None,
                               "Unlock disk automatically")
    assert screen.jobs == [("Setting up automatic disk unlock again.",
                            ["pkexec", SAFE_PROGRAM, "disk-unlock", "on"], "secret", "Unlock disk automatically")]
    assert screen.said == [("info", "It's set up again. From your next restart, the disk unlocks by itself.",
                            "Unlock disk automatically")]


def test_unlock_question_needs_the_answer_and_the_password(unlock_failed, screen):
    assert unlock_failed.exists()
    screen.answers = [None, "ok"]
    screen.passwords = [""]
    assert disk_tool.unlock_note() == 1
    assert disk_tool.unlock_note() == 1
    assert screen.jobs == []


BREW = "/home/linuxbrew/.linuxbrew/bin/brew"


def free_space_reads(monkeypatch, *sizes):
    """Free space reads these sizes in turn (None: it can't be read), each shown as plain megabytes."""
    left = iter(sizes)
    everywhere(monkeypatch, "free_mb", lambda: next(left))
    everywhere(monkeypatch, "human", lambda mb: f"{mb} MB")


def test_freeing_space_says_what_it_removes_and_can_be_declined(monkeypatch, screen):
    free_space_reads(monkeypatch, 2048)
    screen.answers = ["cancel"]
    assert disk_tool.free_space() == 1
    text, ok, _cancel, _extra, title = screen.asked[0]
    assert text.startswith("2048 MB is free now.\n\nThis removes things the computer no longer needs")
    assert (ok, title) == ("Free up space", "Free up disk space")
    assert screen.jobs == []


def test_freeing_space_runs_each_cleanup_there_is_and_says_what_it_freed(monkeypatch, screen):
    free_space_reads(monkeypatch, 1000, 1500)
    monkeypatch.setattr(disk_tool.shutil, "which", lambda name: name in ("flatpak", "pkexec"))
    monkeypatch.setattr(disk_tool.os, "access", lambda path, mode: path == BREW)
    screen.answers = ["ok"]
    assert disk_tool.free_space() == 0
    assert [job[1] for job in screen.jobs] == [["flatpak", "uninstall", "--user", "--unused", "-y",
                                                "--noninteractive"], ["pkexec", SAFE_PROGRAM, "free-space"],
                                               [BREW, "autoremove"], [BREW, "cleanup"]]
    assert screen.said == [("info", "Done. 500 MB freed. 1500 MB is free now.", "Free up disk space")]


def test_freeing_space_without_a_reading_of_free_space_just_says_done(monkeypatch, screen):
    free_space_reads(monkeypatch, None, None)
    monkeypatch.setattr(disk_tool.shutil, "which", lambda name: None)
    monkeypatch.setattr(disk_tool.os, "access", lambda path, mode: False)
    screen.answers = ["ok"]
    assert disk_tool.free_space() == 0
    assert screen.asked[0][0].startswith("This removes things")
    assert screen.jobs == []
    assert screen.said == [("info", "Done.", "Free up disk space")]


NO_MENU = ("This computer can't open its BIOS settings from here. Press the BIOS key while it starts (often F2, F10, "
           "F12 or Delete).")


def uefi(monkeypatch, has_it):
    monkeypatch.setattr(disk_tool, "Path", lambda path: types.SimpleNamespace(
        is_dir=lambda: has_it and path == "/sys/firmware/efi"))


def test_without_uefi_the_bios_key_is_named_instead(monkeypatch, screen):
    uefi(monkeypatch, False)
    assert disk_tool.bios() == 0
    assert screen.said == [("info", NO_MENU, "Restart into BIOS settings")]


def test_the_bios_restart_can_be_declined(monkeypatch, screen):
    uefi(monkeypatch, True)
    screen.answers = ["cancel"]
    assert disk_tool.bios() == 1
    assert screen.asked[0][1] == "Restart now"


@pytest.mark.parametrize(("rc", "said"), [(0, []), (1, [("info", NO_MENU, "Restart into BIOS settings")])])
def test_the_bios_restart_asks_systemd_and_says_when_it_cannot(monkeypatch, screen, commands, rc, said):
    uefi(monkeypatch, True)
    commands.answer("systemctl", "reboot", "--firmware-setup", returncode=rc)
    screen.answers = ["ok"]
    assert disk_tool.bios() == rc
    assert commands.ran[-1] == ["systemctl", "reboot", "--firmware-setup"]
    assert screen.said == said
