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


PSR = ("xe.enable_psr=0", "xe.enable_panel_replay=0")


@pytest.mark.parametrize(("running", "upcoming", "said"), [
    (PSR, PSR, "On now."), ((), PSR, "On after you restart."), (PSR, (), "Off after you restart."), ((), (), ""),
    (PSR[:1], PSR, "On after you restart.")])
def test_each_switch_says_whether_its_settings_are_in_use_and_after_the_restart(running, upcoming, said):
    assert bootopts.switch_status(PSR, list(running), list(upcoming)) == said


def test_the_status_says_why_it_did_not_work_first():
    assert bootopts.status_words(["quiet"], ["quiet"], [], "rpm-ostree said no.") == (
        "It didn't work", "rpm-ostree said no. The switches show what the next start uses.", False)


def test_the_status_says_when_the_settings_cannot_be_read():
    title, _line, restart = bootopts.status_words(None, ["quiet"], [], "")
    assert (title, restart) == ("The boot options can't be read right now", False)


@pytest.mark.parametrize(("on", "words"), [
    ([], ("No boot options added", "The computer starts with the usual settings.", False)),
    (["amdgpu.abmlevel=0"], ("In use", "amdgpu.abmlevel=0", False))])
def test_with_nothing_waiting_it_says_what_is_in_use(on, words):
    now = ["quiet", *on]
    assert bootopts.status_words(now, now, on, "") == words


@pytest.mark.parametrize(("on", "line"), [(["amdgpu.abmlevel=0"], "The next start uses: amdgpu.abmlevel=0"),
                                          ([], "The next start uses: no boot options")])
def test_with_a_change_waiting_it_says_done_and_offers_the_restart(on, line):
    assert bootopts.status_words(["quiet", *on], ["quiet", "i915.enable_psr=0"], on, "") == (
        "Done. Your change starts when you restart.", line, True)
