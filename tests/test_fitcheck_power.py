"""The fit check's power part: the sleep test, the second graphics chip, processor power control, modes, battery."""
import sys
import types

import pytest
from conftest import ISO_SRC

sys.path.insert(0, str(ISO_SRC / "evenkeel-os-installer"))
sys.modules.setdefault("langtable", types.ModuleType("langtable"))     # only the language screens use it
import fitcheck  # noqa: E402  # after the path above
import fitcheck_power as power  # noqa: E402


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """/sys and /proc as folders here; gives put(path, text), which writes one file."""
    monkeypatch.setattr(fitcheck, "SYS", str(tmp_path / "sys"))
    monkeypatch.setattr(fitcheck, "PROC", str(tmp_path / "proc"))

    def put(path, text):
        file = tmp_path / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    return put


def test_a_laptop_has_a_battery_that_is_present(machine):
    assert not power.laptop()
    machine("sys/class/power_supply/BAT1/present", "0")
    assert not power.laptop()
    machine("sys/class/power_supply/BAT0/present", "1")
    assert power.battery_paths()[0].endswith("BAT0")


@pytest.mark.parametrize(("mode", "hw", "deep"), [
    ("[s2idle] deep", ("5000000", "23000000", "1"), 0.9), ("[s2idle] deep", ("5000000", "5000000", "1"), 0.0),
    ("[s2idle] deep", ("0", "0", "0"), None), ("s2idle [deep]", ("0", "18000000", "1"), None)])
def test_one_sleep_is_timed_by_the_clock_that_counts_sleep_and_reads_the_low_power_time_when_reported(
        machine, monkeypatch, mode, hw, deep):
    machine("sys/power/suspend_stats/fail", "0")
    machine("sys/power/mem_sleep", mode)
    machine("sys/power/suspend_stats/max_hw_sleep", hw[2])
    machine("sys/power/suspend_stats/total_hw_sleep", hw[0])
    times = iter([(100.0, 50.0), (122.0, 52.0)])
    monkeypatch.setattr(power, "clocks", lambda: next(times))
    asked = []

    def sleep_now(cmd, **_kw):
        asked.append(cmd)
        machine("sys/power/suspend_stats/total_hw_sleep", hw[1])
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(fitcheck, "answer", sleep_now)
    assert power.sleep_once() == {"ok": True, "slept": 20.0, "deep": deep}
    assert asked == [["pkexec", "/usr/libexec/evenkeel-os-sleep-test"]]


def test_a_sleep_that_fails_or_has_no_hardware_report_says_so(machine, monkeypatch):
    machine("sys/power/suspend_stats/fail", "0")
    times = iter([(0.0, 0.0), (5.0, 5.0)])
    monkeypatch.setattr(power, "clocks", lambda: next(times))
    monkeypatch.setattr(fitcheck, "answer", lambda _cmd, **_kw: None)
    assert power.sleep_once() == {"ok": False, "slept": 0.0, "deep": None}


def test_the_real_clocks_are_read(monkeypatch):
    assert all(isinstance(clock, float) and clock > 0 for clock in power.clocks())


def sleep(slept=20.0, deep=0.9, ok=True):
    return {"ok": ok, "slept": slept, "deep": deep}


@pytest.mark.parametrize(("sleeps", "level", "found"), [
    ([], "bad", "The computer couldn't go to sleep."),
    ([sleep(), sleep(ok=False)], "bad", "The computer couldn't go to sleep."),
    ([sleep(), sleep(slept=3.4)], "limited", "It woke up by itself after 3 seconds instead of sleeping."),
    ([sleep(), sleep(slept=95.0)], "limited", "It didn't wake up by itself after 20 seconds, so it may not wake up "
                                              "properly."),
    ([sleep(slept=12.0)], "good", "Sleeps and wake-ups that worked: 1. Each time it reached the low-power state."),
    ([sleep(), sleep(deep=0.1)], "limited", "Sleeps and wake-ups that worked: 2. It didn't reach the low-power "
                                            "state, so the battery drains while it sleeps."),
    ([sleep(), sleep(), sleep()], "good", "Sleeps and wake-ups that worked: 3. Each time it reached the low-power "
                                          "state."),
    ([sleep(deep=None)], "good", "Sleeps and wake-ups that worked: 1. This computer doesn't report whether it "
                                 "reached its low-power state.")])
def test_the_sleep_line_names_what_went_wrong_or_how_well_it_slept(sleeps, level, found):
    result = power.sleep_result(sleeps)
    assert (result[0], result[2].english) == (level, found)


def card(slot, boot_vga):
    return {"slot": slot, "class": "0x030000", "driver": "amdgpu", "path": f"/pci/{slot}", "boot_vga": boot_vga}


@pytest.mark.parametrize(("states", "laptop", "expected"), [
    ([], True, None), (["active"], False, None),
    (["suspended"], True, ("good", "It powers down when not in use.")),
    (["active", "active"], True, ("limited", "It stays on when not in use, so the battery runs down faster."))])
def test_a_laptop_s_second_graphics_chip_must_power_down(monkeypatch, states, laptop, expected):
    devices = [card("0000:c1:00.0", "1")] + ([card("0000:01:00.0", "0")] if states else [])
    status = iter(states)

    def read(path, default=""):
        if path.endswith("boot_vga"):
            return next(d["boot_vga"] for d in devices if path.startswith(d["path"]))
        return next(status)
    monkeypatch.setattr(fitcheck, "read", read)
    monkeypatch.setattr(power, "main_display", set)
    monkeypatch.setattr(power, "laptop", lambda: laptop)
    monkeypatch.setattr(power.time, "sleep", lambda _s: None)
    result = power.second_graphics(devices, wait=len(states))
    assert (result and (result[0], result[2].english)) == expected


NO_CPC = "amd_pstate: the _CPC object is not present in SBIOS or ACPI disabled"


@pytest.mark.parametrize(("case", "expected"), [
    (("", True, NO_CPC), None), (("acpi-cpufreq", False, NO_CPC), None),
    (("acpi-cpufreq", True, NO_CPC), ("limited", "A BIOS update from the maker may add it.")),
    (("acpi-cpufreq", True, ""), None),
    (("amd-pstate-epp", True, ""), ("good", "")), (("intel_pstate", True, ""), ("good", ""))])
def test_an_amd_laptop_on_its_slower_power_control_is_named_only_from_the_kernel_s_reason(machine, monkeypatch,
                                                                                        case, expected):
    driver, laptop, log = case
    if driver:
        machine("sys/devices/system/cpu/cpu0/cpufreq/scaling_driver", driver)
    monkeypatch.setattr(power, "laptop", lambda: laptop)
    result = power.processor_power(log)
    assert (result and (result[0], getattr(result[3], "english", result[3]))) == expected


def test_power_modes_name_the_maker_s_or_the_processor_s(machine):
    assert power.power_modes()[2].english == ("The maker's own power modes aren't offered. Power Saver, Balanced and "
                                              "Performance set the processor instead.")
    machine("sys/firmware/acpi/platform_profile_choices", "low-power balanced performance")
    assert power.power_modes()[2].english == "The maker's power modes: low-power, balanced, performance."


def test_the_battery_line_says_whether_a_charge_limit_can_be_set(machine):
    assert power.battery() is None
    machine("sys/class/power_supply/BAT0/present", "1")
    assert power.battery()[2].english == "Battery found. This laptop doesn't let a charge limit be set."
    machine("sys/class/power_supply/BAT0/charge_control_end_threshold", "100")
    assert power.battery()[2].english == "Battery found. A charge limit can be set."


@pytest.mark.parametrize("where", ["class/drm/card1", "bus/pci/devices/0000:c1:00.0"])
def test_the_chip_the_kernel_says_drives_the_screen_isn_t_taken_as_the_second_one(machine, monkeypatch, tmp_path,
                                                                                   where):
    chips = {slot: tmp_path / "sys/bus/pci/devices" / slot for slot in ("0000:c1:00.0", "0000:01:00.0")}
    for slot in chips:
        machine(f"sys/bus/pci/devices/{slot}/power/runtime_status", "active")
        machine(f"sys/bus/pci/devices/{slot}/boot_vga", "1" if slot == "0000:01:00.0" else "0")
    if where.startswith("class/drm"):
        machine(f"sys/{where}/boot_display", "1")
        (tmp_path / "sys" / where / "device").symlink_to(chips["0000:c1:00.0"])
    else:
        machine(f"sys/{where}/boot_display", "1")
    machine("sys/bus/pci/devices/0000:01:00.0/power/runtime_status", "suspended")
    monkeypatch.setattr(power, "laptop", lambda: True)
    devices = [{"slot": s, "class": "0x030000", "driver": "amdgpu", "path": str(p)} for s, p in chips.items()]
    assert power.main_display() == {str(chips["0000:c1:00.0"])}
    assert power.second_graphics(devices, wait=1)[2].english == "It powers down when not in use."


@pytest.mark.parametrize(("vm", "wakeup", "expected"), [
    (0, "enabled", "Sleep isn't tested in a virtual machine."),
    (1, "disabled", "Sleep wasn't tested, because this computer's clock can't wake it up."),
    (1, "enabled", None)])
def test_sleep_isn_t_tested_in_a_virtual_machine_or_when_the_clock_can_t_wake_it(machine, monkeypatch, vm, wakeup,
                                                                                  expected):
    machine("sys/class/rtc/rtc0/device/power/wakeup", wakeup)
    asked = []
    monkeypatch.setattr(fitcheck, "answer",
                        lambda cmd, **_kw: asked.append(cmd) or types.SimpleNamespace(returncode=vm))
    result = power.untestable()
    assert (result and result[2].english) == expected
    assert asked == [["systemd-detect-virt", "--vm", "--quiet"]]
