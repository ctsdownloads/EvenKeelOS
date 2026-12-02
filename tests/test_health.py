import os

import pytest

import evenkeel_os_health as health

MAKER_AND_ID = "8086:1234"


def put(computer, path, text=""):
    target = computer / path.lstrip("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    return target.parent


def make_device(computer, path, **files):
    folder = computer / path.lstrip("/")
    folder.mkdir(parents=True)
    for name, text in files.items():
        (folder / name).write_text(text)
    return folder


def usb_port(computer, removable):
    """A USB device at 1-2, called 046d:c52b, in a fixed port or a plug-in one."""
    folder = make_device(computer, "/sys/bus/usb/devices/1-2", idVendor="046d", idProduct="c52b",
                         removable="fixed" if not removable else "removable")
    os.symlink("../../../bus/usb", folder / "subsystem")
    return folder


def test_a_fixed_usb_device_that_is_present_holds(computer):
    usb_port(computer, removable=False)
    assert health.holds({"usb": "046d:c52b"})


def test_a_usb_device_that_is_gone_or_plugged_in_does_not_hold(computer):
    assert not health.holds({"usb": "046d:c52b"})
    usb_port(computer, removable=True)
    assert not health.holds({"usb": "046d:c52b"})


def test_a_service_holds_while_any_of_its_units_is_enabled(commands):
    commands.answer("systemctl", "is-enabled", "a.service", stdout="disabled\n")
    commands.answer("systemctl", "is-enabled", "b.service", stdout="static\n")
    assert health.holds({"enabled": ["a.service", "b.service"]})
    assert not health.holds({"enabled": ["a.service"]})


def test_a_file_holds_while_it_is_there(computer):
    assert not health.holds({"file": "/etc/thing.conf"})
    put(computer, "/etc/thing.conf")
    assert health.holds({"file": "/etc/thing.conf"})


def test_the_lid_holds_unless_it_is_closed(computer):
    assert health.holds({"lid": True})
    put(computer, "/proc/acpi/button/lid/LID0/state", "state:      open\n")
    assert health.holds({"lid": True})
    put(computer, "/proc/acpi/button/lid/LID0/state", "state:      closed\n")
    assert not health.holds({"lid": True})


def test_the_disk_unlock_measurements_hold_while_unchanged(computer, monkeypatch):
    monkeypatch.setattr(health, "pcrs", lambda: {"7": "aa"})
    assert health.holds({"pcrs": {"7": "aa"}})
    assert not health.holds({"pcrs": {"7": "bb"}})


def test_a_setting_holds_while_it_is_still_set(monkeypatch):
    monkeypatch.setattr(health, "boot_options", lambda: ["quiet"])
    monkeypatch.setattr(health, "shared_folders", list)
    assert health.holds({"config": "boot-options"})
    assert not health.holds({"config": "shared-folders"})


def test_the_first_key_an_item_has_decides(computer):
    make_device(computer, "/sys/devices/present")
    assert health.holds({"path": "/sys/devices/present"})
    assert not health.holds({"file": "/etc/missing", "path": "/sys/devices/present"})


def test_a_device_holds_while_its_folder_is_there(computer):
    assert not health.holds({"path": "/sys/devices/pci0000:00/0000:00:02.0"})
    make_device(computer, "/sys/devices/pci0000:00/0000:00:02.0", vendor="0x8086", device="0x1234")
    assert health.holds({"path": "/sys/devices/pci0000:00/0000:00:02.0"})


def test_a_device_given_to_a_virtual_machine_does_not_hold(computer):
    folder = make_device(computer, "/sys/devices/gpu")
    os.symlink("/sys/bus/pci/drivers/vfio-pci", folder / "driver")
    assert not health.holds({"path": "/sys/devices/gpu"})


def test_a_device_holds_only_while_it_has_the_same_id(computer):
    make_device(computer, "/sys/devices/gpu", vendor="8086", device="1234")
    assert health.holds({"path": "/sys/devices/gpu", "id": MAKER_AND_ID})
    assert not health.holds({"path": "/sys/devices/gpu", "id": "10de:1234"})


@pytest.mark.parametrize(("key", "status", "holds"), [
    ("battery", "16", True), ("battery", "0", False), ("battery", "", True), ("battery", "unknown", True),
    ("acpi", "1", True), ("acpi", "16", False),
])
def test_a_battery_or_acpi_device_holds_while_its_present_bit_is_set(computer, key, status, holds):
    make_device(computer, "/sys/devices/power", status=status)
    assert health.holds({"path": "/sys/devices/power", key: True}) is holds


@pytest.fixture
def saved(monkeypatch):
    """A saved list of what worked, made on this computer, with the items given to it."""
    record = {"machine": "this", "items": {}}
    monkeypatch.setattr(health, "load", lambda: record)
    monkeypatch.setattr(health, "machine", lambda: "this")
    return record


def test_other_kinds_of_test_need_nothing(saved):
    assert health.test_args("quick") == []
    assert health.test_args("freeze") == []


def test_a_test_needs_a_saved_list_from_this_computer(saved, monkeypatch):
    saved["machine"] = "another"
    assert health.test_args("printing") == health.NO_SAVED_LIST
    monkeypatch.setattr(health, "load", lambda: None)
    assert health.test_args("sound") == health.NO_SAVED_LIST


def test_a_software_test_needs_its_item_in_the_list(saved):
    assert health.test_args("printing") == health.NOTHING_TO_BREAK
    saved["items"]["printing"] = {}
    assert health.test_args("printing") == []
    assert health.test_args("firewall") == health.NOTHING_TO_BREAK


def test_the_service_test_needs_one_of_its_services_in_the_list(saved):
    assert health.test_args("service") == health.NOTHING_TO_BREAK
    saved["items"]["service:switcheroo-control.service"] = {}
    assert health.test_args("service") == []


def fake_sound(monkeypatch, found):
    monkeypatch.setitem(health.DRIVER_TESTS, "sound", (lambda: found, "sound:"))


def test_a_driver_test_goes_to_the_driver_check(saved, monkeypatch):
    fake_sound(monkeypatch, {})
    assert health.test_args("sound") == health.NOTHING_TO_BREAK


def test_a_driver_test_needs_a_working_device_of_its_kind(saved, monkeypatch):
    saved["items"] = {"sound:pci:1": {}, "wifi:pci:2": {}}
    fake_sound(monkeypatch, {"wifi:pci:2": {"modules": ["iwlwifi"]}, "sound:pci:9": {"modules": ["snd"]}})
    assert health.driver_test_args("sound", saved) == health.NOTHING_TO_BREAK


def test_a_driver_test_needs_drivers_that_can_be_blocked(saved, monkeypatch):
    saved["items"] = {"sound:pci:1": {}}
    fake_sound(monkeypatch, {"sound:pci:1": {"modules": ["snd_hda_intel"]}})
    monkeypatch.setattr(health, "loadable", lambda module: False)
    assert health.driver_test_args("sound", saved) == health.BUILT_IN_DRIVERS


def test_a_driver_test_blocks_the_modules_and_keeps_the_owners_own_blocks(saved, monkeypatch, computer):
    saved["items"] = {"sound:pci:1": {}, "sound:pci:2": {}, "sound:pci:3": {}}
    fake_sound(monkeypatch, {"sound:pci:1": {"modules": ["snd_hda_intel", "snd_hda_codec"]},
                             "sound:pci:2": {"modules": ["snd_hda_intel", "built_in"]},
                             "sound:pci:3": {"modules": ["snd_usb"]}})
    monkeypatch.setattr(health, "loadable", lambda module: module != "built_in")
    put(computer, "/proc/cmdline", "quiet module_blacklist=nouveau,snd_usb root=/x\n")
    assert health.test_args("sound") == ["module_blacklist=nouveau,snd_usb,snd_hda_codec,snd_hda_intel"]


@pytest.mark.parametrize(("answer", "failed"), [
    ((0, "Failed to activate with TPM2: Operation not permitted\n"), True),
    ((0, "Falling back to traditional unlocking.\n".lower()), True),
    ((0, "Unlocked with the TPM2.\n"), False),
    ((1, "Failed to activate with TPM2\n"), False),
])
def test_disk_unlock_failed_only_when_the_journal_says_so(monkeypatch, answer, failed):
    asked = []
    monkeypatch.setattr(health, "command_output", lambda cmd: asked.append(cmd) or answer)
    assert health.disk_unlock_failed() is failed
    assert asked == [["journalctl", "-b", "-o", "cat", "--no-pager", "-t", "systemd-cryptsetup"]]
