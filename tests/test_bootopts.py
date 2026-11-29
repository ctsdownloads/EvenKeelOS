import pytest

import evenkeel_os_bootopts as bootopts


@pytest.mark.parametrize(("setting", "why"), [
    ("nopti", bootopts.SECURITY),
    ("rd.break", bootopts.NO_DESKTOP),
    ("nomodeset", bootopts.NO_PICTURE),
    ("maxcpus=1", bootopts.NO_START),
    ("rd.shell", bootopts.SHELL), ("systemd.debug_shell=tty9", bootopts.SHELL), ("rd.shell=1", bootopts.SHELL),
    ("rd.shell=off", ""), ("systemd.debug-shell=0", ""),
    ("selinux=0", "It turns off SELinux, which keeps apps and services from reaching what they shouldn't."),
    ("selinux=00", "It turns off SELinux, which keeps apps and services from reaching what they shouldn't."),
    ("selinux=1", ""), ("mitigations=off", "It turns off protection against processor security flaws."),
    ("mitigations=auto", ""), ("pti=off", bootopts.SECURITY), ("acpi=noirq", bootopts.NO_START),
    ("systemd.unit=rescue.target", bootopts.NO_DESKTOP),
    ("rd.systemd.unit=emergency.target", bootopts.NO_DESKTOP),
    ("systemd.unit=graphical.target", ""),
    ("modprobe.blacklist=nouveau", "It stops a driver from loading. If it's the drive's or the screen's driver, "
                                   "the computer won't start."),
    ("nouveau.modeset=0", bootopts.NO_PICTURE),
    ("nouveau.modeset=1", ""),
    ("quiet", ""),
    ("amdgpu.abmlevel=0", ""),
])
def test_risk_says_why_a_setting_is_risky_and_nothing_for_safe_ones(setting, why):
    assert bootopts.risk(setting) == why


def test_listed_risk_is_none_for_a_setting_that_is_not_listed():
    assert bootopts.listed_risk("quiet", "") is None
    assert bootopts.listed_risk("selinux", "1") == ""
