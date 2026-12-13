"""The fit check's power part: a real sleep test, second graphics chip, processor power control, modes, battery."""
import glob
import os
import time

from i18n import N_
import fitcheck

SLEEP_TEST = "/usr/libexec/evenkeel-os-sleep-test"     # systemctl suspend with a 20-second alarm, as root by pkexec
SLEEP_SECONDS = 20
WOKE_EARLY = 10                 # seconds asleep below which it woke by itself (going to sleep takes some of the 20)
WOKE_LATE = 40                  # seconds asleep above which the alarm didn't wake it (someone pressed a key or button)
DEEP_ENOUGH = 0.5               # share of the sleep the hardware spent in its low-power state
GRAPHICS_WAIT = 15              # seconds the second graphics chip gets to power down
NO_CPC = "the _CPC object is not present in SBIOS"           # drivers/cpufreq/amd-pstate.c, kernel 7.x


def laptop():
    return bool(battery_paths())


def battery_paths():
    return [p for p in sorted(glob.glob(f"{fitcheck.SYS}/class/power_supply/BAT*"))
            if fitcheck.read(f"{p}/present", "1") == "1"]


def clocks():
    """(time including sleep, time without it), so their difference is how long the computer slept."""
    return time.clock_gettime(time.CLOCK_BOOTTIME), time.monotonic()


def stat(name):
    value = fitcheck.read(f"{fitcheck.SYS}/power/suspend_stats/{name}", "")
    return int(value) if value.isdigit() else None


def untestable():
    """Why sleep can't be tested here (a virtual machine, or a clock that can't wake the computer), or None."""
    part = fitcheck.words(N_("Sleep"))
    vm = fitcheck.answer(["systemd-detect-virt", "--vm", "--quiet"])
    if vm and vm.returncode == 0:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("Sleep isn't tested in a virtual machine.")), "")
    if fitcheck.read(f"{fitcheck.SYS}/class/rtc/rtc0/device/power/wakeup") != "enabled":
        return (fitcheck.LIMITED, part, fitcheck.words(N_("Sleep wasn't tested, because this computer's clock "
                                                          "can't wake it up.")), "")
    return None


def sleep_once():
    """One 20-second sleep: {"ok", "slept" (seconds), "deep" (share in the low-power state, or None if unknown)}."""
    fails, hw_before, (boot, mono) = stat("fail"), stat("total_hw_sleep"), clocks()
    r = fitcheck.answer(["pkexec", SLEEP_TEST], timeout=SLEEP_SECONDS + 160)
    boot2, mono2 = clocks()
    slept = (boot2 - boot) - (mono2 - mono)
    # Low-power microseconds, added by AMD's and Intel's drivers in s2idle (max_hw_sleep is set when one is loaded).
    hw = stat("total_hw_sleep")
    reported = ("[s2idle]" in fitcheck.read(f"{fitcheck.SYS}/power/mem_sleep") and bool(stat("max_hw_sleep"))
                and None not in (hw, hw_before))
    return {"ok": bool(r and r.returncode == 0) and stat("fail") == fails, "slept": slept,
            "deep": (hw - hw_before) / 1e6 / slept if reported and slept > 0 else None}


def sleep_result(sleeps):
    part = fitcheck.words(N_("Sleep"))
    if not sleeps or not sleeps[-1]["ok"]:
        return (fitcheck.BAD, part, fitcheck.words(N_("The computer couldn't go to sleep.")),
                fitcheck.save_results())
    early = [s for s in sleeps if s["slept"] < WOKE_EARLY]
    if early:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("It woke up by itself after {seconds} seconds instead of "
                                                          "sleeping."), seconds=round(early[0]["slept"])),
                fitcheck.words(N_("Something wakes it up, so it may not stay asleep in a bag.")))
    late = [s for s in sleeps if s["slept"] > WOKE_LATE]
    if late:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("It didn't wake up by itself after 20 seconds, so it may "
                                                          "not wake up properly.")), fitcheck.save_results())
    done = fitcheck.words(N_("Sleeps and wake-ups that worked: {times}."), times=len(sleeps))
    shallow = [s for s in sleeps if s["deep"] is not None and s["deep"] < DEEP_ENOUGH]
    if shallow:
        return (fitcheck.LIMITED, part, fitcheck.joined(done, fitcheck.words(N_("It didn't reach the low-power "
                                                                                 "state, so the battery drains "
                                                                                 "while it sleeps."))), "")
    if all(s["deep"] is not None for s in sleeps):
        return (fitcheck.GOOD, part, fitcheck.joined(done, fitcheck.words(N_("Each time it reached the "
                                                                             "low-power state."))), "")
    return (fitcheck.GOOD, part, fitcheck.joined(done, fitcheck.words(N_("This computer doesn't report whether it "
                                                                         "reached its low-power state."))), "")


def second_graphics(devices, wait=GRAPHICS_WAIT):
    """Whether a laptop's second graphics chip (not the one driving the screen) powers down when idle."""
    shown = main_display()
    second = [d for d in devices if fitcheck.kind(d, "03") and d["driver"]
              and (os.path.realpath(d["path"]) not in shown if shown
                   else fitcheck.read(f"{d['path']}/boot_vga", "0") == "0")]
    if not second or not laptop():
        return None
    part = fitcheck.words(N_("Second graphics chip"))
    for _ in range(wait):
        if all(fitcheck.read(f"{d['path']}/power/runtime_status") == "suspended" for d in second):
            return (fitcheck.GOOD, part, fitcheck.words(N_("It powers down when not in use.")), "")
        time.sleep(1)
    return (fitcheck.LIMITED, part, fitcheck.words(N_("It stays on when not in use, so the battery runs down "
                                                      "faster.")), "")


def main_display():
    """The graphics chips the kernel says drove the screen at start (boot_display), which boot_vga can miss."""
    cards = glob.glob(f"{fitcheck.SYS}/class/drm/card*/boot_display")
    chips = glob.glob(f"{fitcheck.SYS}/bus/pci/devices/*/boot_display")
    return ({os.path.realpath(os.path.join(os.path.dirname(c), "device")) for c in cards
             if fitcheck.read(c) == "1"}
            | {os.path.realpath(os.path.dirname(c)) for c in chips if fitcheck.read(c) == "1"})


def processor_power(log):
    """A laptop's processor power control: AMD's newer one, or the older one when the BIOS lacks what it needs."""
    driver = fitcheck.read(f"{fitcheck.SYS}/devices/system/cpu/cpu0/cpufreq/scaling_driver")
    if not laptop() or not driver:
        return None
    part = fitcheck.words(N_("Processor power control"))
    if driver == "acpi-cpufreq" and NO_CPC in log:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("The AMD processor uses its older, slower power control "
                                                          "because the BIOS doesn't offer the newer one, so the "
                                                          "battery runs down faster.")),
                fitcheck.words(N_("A BIOS update from the maker may add it.")))
    if driver.startswith(("amd-pstate", "intel_pstate", "intel_cpufreq")):
        return (fitcheck.GOOD, part, fitcheck.words(N_("The processor's power control works.")), "")
    return None


def power_modes():
    choices = fitcheck.read(f"{fitcheck.SYS}/firmware/acpi/platform_profile_choices").split()
    part = fitcheck.words(N_("Power modes"))
    if choices:
        return (fitcheck.GOOD, part, fitcheck.words(N_("The maker's power modes: {modes}."),
                                                    modes=", ".join(choices)), "")
    return (fitcheck.GOOD, part, fitcheck.words(N_("The maker's own power modes aren't offered. Power Saver, "
                                                   "Balanced and Performance set the processor instead.")), "")


def battery():
    paths = battery_paths()
    if not paths:
        return None
    limit = any(os.path.exists(f"{p}/charge_control_end_threshold") for p in paths)
    return (fitcheck.GOOD, fitcheck.words(N_("Battery charging")),
            fitcheck.words(N_("Battery found. A charge limit can be set.") if limit else
                           N_("Battery found. This laptop doesn't let a charge limit be set.")), "")
