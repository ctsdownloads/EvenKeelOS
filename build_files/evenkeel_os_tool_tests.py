"""Test automatic rollback, and see a warning with this computer's real readings (Test warning messages)."""
from pathlib import Path

import evenkeel_os_bootspace as bootspace
import evenkeel_os_health as health
import evenkeel_os_tool_common as common
import evenkeel_os_tool_disk as disk
import evenkeel_os_tool_firmware as firmware
from evenkeel_os_paths import ADMIN_PROGRAM
from evenkeel_os_ui import N_, _, ask, offer_restart, pick_from_list, say

TEST_LIST_SIZE = {"width": 560, "height": 620}
SETTINGS_TEST = "/usr/libexec/evenkeel-os-settings-test"   # its own polkit action: the password every time


TEST_MESSAGES = [("firmware", N_("Firmware storage full")), ("boot", N_("Startup partition nearly full")),
                 ("unlock", N_("Automatic disk unlock stopped working"))]


def firmware_test(w):
    """The firmware storage measured now, and what the firmware updater says after checking for updates."""
    free = bootspace.firmware_free()
    if free is None:
        return _("This computer's firmware doesn't say how much room its storage has, so there's nothing to "
                 "measure. The fit check and Update firmware show no number for it either.")
    checked = common.run_with_progress(N_("Checking for firmware updates."), firmware.FWUPD_REFRESH, title=w)
    if checked not in (0, firmware.FWUPD_NOTHING_TO_DO):
        return _(firmware.NOT_CHECKED)
    found = _("Measured now: {free} kB free in the firmware storage.").format(free=bootspace.kb(free))
    blocked = firmware.firmware_storage_blocked()
    if not blocked:
        return found + "\n\n" + _("The firmware updater isn't holding back any update for room, so Update firmware "
                                  "doesn't show its warning. The fit check on the USB stick warns below "
                                  "{needed}.").format(needed=f"{bootspace.kb(bootspace.FIRMWARE_NEEDED)} kB")
    return (found + "\n\n" + _("The firmware updater says a Secure Boot update doesn't fit: it needs {needed} and "
                               "has {free}. So Update firmware shows this warning:").format(needed=blocked[0],
                                                                                         free=blocked[1]) +
            "\n\n" + firmware.firmware_full_text(*blocked, common.DISK_UNLOCK_ON.exists()))


def boot_test():
    """The startup partition measured now, and Home's warning when it would show."""
    room = bootspace.boot_room()
    if room is None:
        return _("The startup partition isn't mounted here, so it can't be measured.")
    free, needed, size = room
    found = _("Measured now: the startup partition is {size}, with {free} free. One new version (this kernel and its "
              "startup files) takes {needed}.").format(size=firmware.megabytes(size), free=firmware.megabytes(free),
                                                     needed=firmware.megabytes(needed))
    if free < needed:
        return found + "\n\n" + _("That's less, so Home shows this warning:") + "\n\n" + firmware.boot_space_text(*room)
    return found + "\n\n" + _("That's enough, so Home doesn't show its warning.")


def unlock_test():
    """Disk unlock and this start's log as read now, and the login question when it would show."""
    on, failed = common.DISK_UNLOCK_ON.exists(), health.disk_unlock_failed()
    found = (_("Measured now: automatic disk unlock is on.") if on else
             _("Measured now: automatic disk unlock is off.")) + " " + (
        _("This start's log shows the disk password was needed.") if failed else
        _("This start's log shows no failed automatic unlock (or it can't be read)."))
    if on and failed and not Path(health.UNLOCK_SET_UP_NOW).exists():
        return found + "\n\n" + _("So this question shows at your next login:") + "\n\n" + _(disk.UNLOCK_FAILED)
    return found + "\n\n" + _("So the question doesn't show at login.")


def test_messages():
    w = _("Test warning messages")
    i = pick_from_list(_("Pick a warning to see this computer's real readings and the warning with them. Nothing on "
                         "the computer changes."),
                       [_("Warning")], [(_(t),) for _key, t in TEST_MESSAGES], **TEST_LIST_SIZE)
    if i is None:
        return 1
    tests = {"firmware": lambda: firmware_test(w), "boot": boot_test, "unlock": unlock_test}
    say(_("Test: real readings from this computer. Nothing was changed.") + "\n\n" + tests[TEST_MESSAGES[i][0]](),
        "warning", title=w)
    return 0


# Kinds match TEST_KINDS in evenkeel-os-tools-admin, in order; the tests from Sound on are checked after a login.
AFTER_LOGIN_TESTS = ("sound", "wifi", "bluetooth", "graphics", "printing", "firewall", "update-program", "service")
AFTER_LOGIN = N_("Log in when the login screen shows. About 3 minutes after you log in, a window asks before the "
                 "computer restarts. That happens on 2 starts, and the third start is back on this version. If "
                 "nobody logs in, each start waits 15 minutes first, then restarts by itself.")
ROLLBACK_TESTS = [
    ("quick", N_("Quick test"), N_("A start-up check fails on purpose. The computer restarts by itself within "
                                   "seconds, twice, and the third start is back on this version.")),
    ("no-login-screen", N_("No login screen"), N_("The login screen fails to start, so you never see it. The "
                                                  "computer restarts by itself within seconds, twice, and the third "
                                                  "start is back on this version.")),
    ("no-networking", N_("No networking"), N_("Networking fails to start. The computer restarts by itself within "
                                              "seconds, usually before the login screen shows, twice, and the third "
                                              "start is back on this version.")),
    ("stuck", N_("Stuck while starting"), N_("Starting hangs on the startup screen and the login screen never "
                                             "shows. After 3 minutes the computer restarts by itself. That happens "
                                             "twice (about 7 minutes), and the third start is back on this "
                                             "version.")),
    ("login-loop", N_("Login loop"), N_("The login screen works, but logging in drops you back to it. Log in a "
                                        "second time; after the second drop the computer restarts by itself. Do "
                                        "that on 2 starts, and the third start is back on this version.")),
    ("freeze", N_("Freeze"), N_("About 20 seconds after the login screen shows, the computer locks up. Hold the "
                                "power button until it turns off, then turn it on. After the second freeze, the "
                                "next start is back on this version.")),
    ("lockup", N_("Locks up while starting"), N_("On the startup screen, before the login screen shows, the computer "
                                                 "locks up. Hold the power button until it turns off, then turn it on. "
                                                 "After the second lock-up, the next start is back on this version.")),
    ("graphics-hang", N_("Graphics chip stops answering"),
     N_("The log says the graphics chip stopped answering, as when the screen goes black; nothing really breaks. The "
        "computer restarts by itself soon after the login screen shows, twice, and the third start is back on this "
        "version.")),
    ("black-screen", N_("Black screen"),
     N_("The log says the screen stopped updating; nothing really breaks. Don't log in: after about 5 minutes the "
        "computer restarts by itself. That happens twice, and the third start is back on this version. If you log in "
        "instead, the version stays and a message shows the error; then open this test again to remove the test "
        "marker. A computer that logs in by itself restarts soon after the desktop shows, without asking.")),
    ("sleep", N_("Freeze after sleep"),
     N_("After you log in, a window offers the sleep test: click Test now. The computer sleeps for 20 seconds and "
        "locks up as it wakes. Hold the power button until it turns off, then turn it on. It goes back to this version "
        "by itself.")),
    ("sound", N_("Sound driver blocked"), N_("The sound chip's driver is blocked, so there's no sound.")),
    ("wifi", N_("Wi-Fi driver blocked"), N_("The Wi-Fi card's driver is blocked, so there's no Wi-Fi.")),
    ("bluetooth", N_("Bluetooth driver blocked"), N_("The Bluetooth driver is blocked, so there's no Bluetooth.")),
    ("graphics", N_("Graphics driver blocked"), N_("The graphics driver is blocked, so the screen runs in a basic "
                                                   "mode: it may look blurry or slow, or stay black (then just "
                                                   "wait).")),
    ("printing", N_("Printing service off"), N_("The printing service fails to start.")),
    ("firewall", N_("Firewall off"), N_("The firewall fails to start, so during the test the computer has no "
                                        "firewall.")),
    ("update-program", N_("Update program broken"), N_("The update program is swapped for one that always fails "
                                                       "(until the next restart; nothing on the disk changes).")),
    ("service", N_("A system service fails"), N_("A background service that runs on this computer fails to start "
                                                 "(the mobile broadband service, or the graphics switching "
                                                 "service).")),
]


TEST_SHORT = {"quick": N_("A start-up check fails"), "no-login-screen": N_("The login screen doesn't start"),
              "no-networking": N_("Networking doesn't start"), "stuck": N_("Starting hangs (about 7 minutes)"),
              "login-loop": N_("Logging in drops you back"), "freeze": N_("The computer locks up"),
              "lockup": N_("The computer locks up while starting"),
              "graphics-hang": N_("The screen can go black"),
              "black-screen": N_("The log says the screen stopped updating"),
              "sleep": N_("The computer locks up as it wakes"),
              "sound": N_("No sound"), "wifi": N_("No Wi-Fi"), "bluetooth": N_("No Bluetooth"),
              "graphics": N_("Basic graphics only"), "printing": N_("Printing doesn't start"),
              "firewall": N_("The firewall doesn't start"), "update-program": N_("Updates can't run"),
              "service": N_("A background service fails"), "settings": N_("Settings are really deleted")}
# Not a test copy: really deletes settings in /etc (evenkeel-os-settings-test).
SETTINGS_TEST_ROW = (N_("Important settings deleted"),
                     N_("Important system settings are really deleted, and the computer restarts right away. The "
                        "next start finds them missing, puts them back from the copy it saved, and restarts once "
                        "more by itself. A message at login then lists what was put back."))

# Important settings in plain words: every one the test deletes (TEST_DELETE in evenkeel-os-settings), and more.
SETTINGS_NAMES = {"/etc/passwd": N_("user accounts"), "/etc/shadow": N_("passwords"), "/etc/group": N_("groups"),
                  "/etc/gshadow": N_("group passwords"), "/etc/fstab": N_("the list of disks"),
                  "/etc/pam.d": N_("login rules"), "/etc/sudoers": N_("administrator rules"),
                  "/etc/machine-id": N_("the computer's ID"), "/etc/authselect": N_("login setup"),
                  "/etc/security": N_("login limits"), "/etc/selinux/targeted": N_("the SELinux security policy"),
                  "/etc/nsswitch.conf": N_("account lookup")}



def test_refusals():
    """Why either kind of test won't start, by the helpers' exit codes."""
    return {4: _("This computer can't go back by itself: it was installed before automatic rollback was added, or "
                 "automatic rollback was switched off. Computers installed from a newer USB have it."),
            5: _("An update is waiting for a restart. Restart first, then run the test."),
            6: _("This computer is running a test copy. Open Test automatic rollback again to remove its marker.")}


def test_rollback():
    w = _("Test automatic rollback")
    kind = health.running_test()
    if kind:
        return remove_test_marker(kind, w)
    i = pick_from_list(_("Pick a problem to test. Your computer should fix it by itself."),
                       [_("Problem"), _("What happens")],
                       [(_(t), _(TEST_SHORT[k])) for k, t, _see in ROLLBACK_TESTS] +
                       [(_(SETTINGS_TEST_ROW[0]), _(TEST_SHORT["settings"]))], **TEST_LIST_SIZE)
    if i is None:
        return 1
    if i == len(ROLLBACK_TESTS):
        return test_settings(w)
    return start_rollback_test(*ROLLBACK_TESTS[i], w)


def remove_test_marker(kind, w):
    name = _(next((t for k, t, _see in ROLLBACK_TESTS if k == kind), kind))
    if ask(_("This computer is running a test copy ({name}) as its normal version, so a new test can't start "
             "from it.\n\nRecommended: Remove the test marker. The version without it starts at your next "
             "restart. Needs your password.").format(name=name), ok=_("Remove the test marker"), title=w) != "ok":
        return 1
    rc = common.run_with_progress(N_("Removing the test marker."), ["pkexec", ADMIN_PROGRAM, "test-rollback", "clear"],
                                  title=w)
    if rc != 0:
        common.not_changed(w, rc)
        return 1
    offer_restart(_("The test marker is removed. The version without it starts at your next restart."))
    return 0


def start_rollback_test(kind, name, see, w):
    name, see = _(name), _(see)
    if kind in AFTER_LOGIN_TESTS:
        see = f"{see} {_(AFTER_LOGIN)}"
    # Tests that break the start before the desktop have no window to ask on.
    if kind in AFTER_LOGIN_TESTS:
        first = _("Save your work first.")
    elif kind == "sleep":
        first = _("Save your work before you click Test now: the computer locks up as it wakes.")
    else:
        first = _("Save your work first: once it starts, it can't be stopped. It breaks the start before there's a "
                  "desktop to ask on, so it restarts without asking and ends by itself.")
    # Translators: {name} is the test's name, {steps} what it does, {save} what to do before it starts.
    if ask(_("{name}: {steps}\n\nWhen it comes back, a message says the test worked, and the test copy is removed. "
             "Don't turn the computer off during the test unless the steps say to. {save}\n\nThe test copy takes "
             "the place of the earlier version kept for Undo the last update, so Undo has nothing to go back to "
             "until the next update.").format(name=name, steps=see, save=first),
           ok=_("Start the test"), title=w) != "ok":
        return 1
    rc = common.run_with_progress(N_("Making the test copy."), ["pkexec", ADMIN_PROGRAM, "test-rollback", kind],
                                  title=w)
    problem = rollback_test_problems(name).get(rc)
    if problem:
        say(problem, "warning", title=w)
        return 1
    if rc != 0:
        common.not_changed(w, rc)
        return 1
    offer_restart(_("The test copy ({name}) is ready. It starts at your next restart.").format(name=name), see)
    return 0


def rollback_test_problems(name):
    """What to say for each exit code that means the test couldn't start."""
    return {
        **test_refusals(),
        health.NO_SAVED_LIST: _("Your computer saves its list of what works 4 minutes after a good start, and it "
                                "hasn't saved one yet. Wait a few minutes and try again."),
        health.NOTHING_TO_BREAK: _("{name} can't run here: this computer doesn't have it, or it wasn't working at "
                                   "this start, so there's nothing for the test to break.").format(name=name),
        health.BUILT_IN_DRIVERS: _("{name} can't run here: the driver is built into the system, so it can't be "
                                   "blocked.").format(name=name)}


def test_settings(w):
    name, see = _(SETTINGS_TEST_ROW[0]), _(SETTINGS_TEST_ROW[1])
    # Translators: {name} is the test's name, {steps} what it does.
    if ask(_("{name}: {steps}\n\nThis really deletes these files from this computer: the user accounts and "
             "passwords (/etc/passwd, /etc/shadow, /etc/group, /etc/gshadow), the list of disks (/etc/fstab), the "
             "login rules (/etc/pam.d) and the administrator rules (/etc/sudoers). Your own files and apps aren't "
             "touched.\n\nSave your work and close your apps first: the computer restarts as soon as they're "
             "deleted.\n\nIf putting them back doesn't work: when a start hangs or stays broken, hold the power "
             "button until the computer turns off, then turn it on. After 2 bad starts, the next start is the "
             "earlier version kept for Undo the last update, which has its own copy of these "
             "settings.").format(name=name, steps=see), ok=_("Delete and restart"), title=w) != "ok":
        return 1
    rc = common.run_with_progress(N_("Deleting the settings."), ["pkexec", SETTINGS_TEST], title=w)
    problems = {
        **test_refusals(),
        7: _("The computer hasn't saved a copy of its settings since this start yet. Wait a few minutes and try "
             "again. If it keeps saying this, tell your helper: the copy isn't being saved."),
        8: _("There's no earlier version to fall back to if putting the settings back doesn't work, so the test "
             "doesn't run. Try it after the next update."),
        10: _("The settings are deleted, but the computer didn't restart. Restart it now: the next start puts them "
              "back."),
        11: _("The earlier version doesn't have the settings repair yet, so if the repair didn't work, going back to "
              "it would give a wrong message. Run the test after the next update."),
        9: _("Another version is set to start at your next restart (after Undo the last update, or picking a "
             "version in the boot menu), so the test wouldn't test anything. Restart first, then run the test.")}
    if rc in problems:
        say(problems[rc], "warning", title=w)
        return 1
    if rc != 0:
        say(common.failure(rc, _("It didn't work.\n\nThe details are in {log}").format(log=common.LOG)), "warning",
            title=w)
        return 1
    return 0
