import sys
import types
from pathlib import Path

from conftest import ISO_SRC

sys.path.insert(0, str(ISO_SRC / "evenkeel-os-installer"))
sys.modules.setdefault("langtable", types.ModuleType("langtable"))     # only the language screens use it
import fitcheck  # noqa: E402  # after the path above


def test_firmware_storage_with_room_is_fine_and_shows_the_numbers(monkeypatch):
    monkeypatch.setattr(fitcheck, "firmware_free", lambda: 40_000)
    level, part, found, todo = fitcheck.firmware_storage()
    assert (level, part, todo) == (fitcheck.GOOD, "Firmware storage", "")
    assert found == "40.0 kB free. Secure Boot security updates need about 32.8 kB."
    assert found.english == found


def test_firmware_storage_too_full_says_to_restore_the_factory_keys(monkeypatch):
    monkeypatch.setattr(fitcheck, "firmware_free", lambda: fitcheck.PRETEND_FREE)
    level, _part, found, todo = fitcheck.firmware_storage()
    assert level == fitcheck.LIMITED
    assert found == "8.2 kB free. Secure Boot security updates need about 32.8 kB. Those updates won't fit later."
    assert todo.startswith("Before installing, restart into the BIOS")
    assert "Allow Microsoft 3rd Party UEFI CA" in todo


def test_no_firmware_storage_line_when_it_cannot_be_read(monkeypatch):
    monkeypatch.setattr(fitcheck, "firmware_free", lambda: None)
    assert fitcheck.firmware_storage() is None


def test_the_check_lists_firmware_storage_after_the_start_mode(monkeypatch):
    for name in ("pci_devices", "raid_hidden", "disks", "wifi", "graphics", "sound", "memory", "camera",
                 "bluetooth", "touchpad"):
        monkeypatch.setattr(fitcheck, name, lambda *_args, name=name: name)
    monkeypatch.setattr(fitcheck, "start_mode", lambda: "start")
    monkeypatch.setattr(fitcheck, "firmware_storage", lambda: "firmware")
    assert fitcheck.check()[:3] == ["start", "firmware", "disks"]


def test_the_report_file_names_the_firmware_storage_in_english(monkeypatch):
    monkeypatch.setattr(fitcheck, "pci_devices", list)
    monkeypatch.setattr(fitcheck, "firmware_free", lambda: 1000)
    line = fitcheck.report([fitcheck.firmware_storage()]).splitlines()[2]
    assert line.startswith("[LIMITED] Firmware storage: 1.0 kB free.")


def test_the_usb_sticks_test_entry_pretends_the_firmware_storage_is_full(monkeypatch, tmp_path):
    cmdline = tmp_path / "cmdline"
    cmdline.write_text("quiet rd.live.image evenkeel.test=firmware-full\n")
    monkeypatch.setattr(fitcheck, "PROC", str(tmp_path))
    monkeypatch.setattr(fitcheck, "read", lambda path, default="": Path(path).read_text())
    monkeypatch.setattr(fitcheck, "firmware_free", lambda: 10 ** 6)
    assert fitcheck.firmware_storage()[0] == fitcheck.LIMITED


def test_the_newer_kind_of_laptop_camera_is_named_and_others_are_not(monkeypatch, tmp_path):
    monkeypatch.setattr(fitcheck, "SYS", str(tmp_path))
    ipu = {"vendor": "0x8086", "class": "0x048000", "driver": ""}
    level, _part, found, todo = fitcheck.camera([ipu])
    assert (level, found) == (fitcheck.LIMITED, "A built-in camera of the newer laptop kind was found.")
    assert todo.startswith("It may not work yet.")
    assert not fitcheck.newer_camera([{**ipu, "driver": "snd_hda_intel"}, {**ipu, "vendor": "0x1022"}])
