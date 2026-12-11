import evenkeel_os_health as health
import pytest

import evenkeel_os_ui

safe = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-tools-safe", "tools_safe")
NOW = 1_800_000_000
THREE_DAYS = 3 * 24 * 3600
UPDATES_FAILED, FLATPAK_FAILED, OSTREE_FAILED, USAGE_SHOWN = 5, 4, 2, 2


@pytest.fixture
def as_root(monkeypatch, tmp_path):
    """Root, as polkit runs the helper, with the pause file moved into tmp_path."""
    monkeypatch.setattr(safe.os, "geteuid", lambda: 0)
    monkeypatch.setattr(safe, "PAUSE", tmp_path / "state" / "updates-paused")
    monkeypatch.setattr(safe.time, "time", lambda: NOW)
    return safe.PAUSE


def test_main_needs_root(monkeypatch, capsys):
    monkeypatch.setattr(safe.os, "geteuid", lambda: 1000)
    assert safe.main(["evenkeel-os-tools-safe", "free-space"]) == 1
    assert capsys.readouterr().out == "This helper runs as root, through polkit.\n"


def test_updates_on_lifts_the_pause_and_turns_them_on(as_root, commands):
    as_root.parent.mkdir()
    as_root.write_text("1\n")
    commands.answer(safe.ADMIN_PROGRAM, "updates", "on", returncode=UPDATES_FAILED)
    assert safe.main(["evenkeel-os-tools-safe", "updates", "on"]) == UPDATES_FAILED
    assert not as_root.exists()
    assert commands.ran == [[safe.ADMIN_PROGRAM, "updates", "on"]]


def test_updates_pause_lasts_three_days(as_root):
    assert safe.main(["evenkeel-os-tools-safe", "updates", "pause"]) == 0
    assert as_root.read_text() == f"{NOW + THREE_DAYS}\n"


def test_updates_resume_lifts_the_pause(as_root):
    as_root.parent.mkdir()
    as_root.write_text("1\n")
    assert safe.main(["evenkeel-os-tools-safe", "updates", "resume"]) == 0
    assert not as_root.exists()


def test_disk_unlock_goes_to_the_disk_unlock_job(as_root, monkeypatch):
    monkeypatch.setattr(safe, "disk_unlock", lambda state: f"unlock {state}")
    assert safe.main(["evenkeel-os-tools-safe", "disk-unlock", "off"]) == "unlock off"


def test_free_space_cleans_the_system_and_reports_the_first_failure(as_root, commands):
    commands.answer("/usr/bin/rpm-ostree", "cleanup", "-bm")
    commands.answer("/usr/bin/flatpak", "uninstall", "--system", returncode=FLATPAK_FAILED)
    assert safe.free_space() == FLATPAK_FAILED
    assert commands.ran == [["/usr/bin/rpm-ostree", "cleanup", "-bm"],
                            ["/usr/bin/flatpak", "uninstall", "--system", "--unused", "-y", "--noninteractive"]]
    commands.ran.clear()
    commands.answer("/usr/bin/rpm-ostree", "cleanup", returncode=OSTREE_FAILED)
    assert safe.main(["evenkeel-os-tools-safe", "free-space"]) == OSTREE_FAILED
    assert commands.ran == [["/usr/bin/rpm-ostree", "cleanup", "-bm"],
                            ["/usr/bin/flatpak", "uninstall", "--system", "--unused", "-y", "--noninteractive"]]


@pytest.mark.parametrize("argv", [[], ["updates"], ["updates", "restart"], ["disk-unlock", "check"], ["nope"]])
def test_anything_else_prints_the_usage_text(as_root, capsys, argv):
    assert safe.main(["evenkeel-os-tools-safe", *argv]) == USAGE_SHOWN
    assert capsys.readouterr().out == safe.__doc__ + "\n"


@pytest.mark.parametrize(("code", "noted"), [(health.WRONG_DISK_PASSWORD, True), (0, False)])
def test_disk_unlock_notes_a_wrong_password_and_clears_the_notes_when_right(monkeypatch, tmp_path, commands, code,
                                                                             noted):
    monkeypatch.setattr(safe, "FAILURES", tmp_path / "state" / "wrong")
    safe.FAILURES.parent.mkdir()
    safe.FAILURES.write_text("")
    commands.answer(safe.ADMIN_PROGRAM, "disk-unlock", "on", returncode=code)
    assert safe.disk_unlock("on") == code
    assert commands.ran == [[safe.ADMIN_PROGRAM, "disk-unlock", "on"]]
    assert safe.FAILURES.exists() is noted
