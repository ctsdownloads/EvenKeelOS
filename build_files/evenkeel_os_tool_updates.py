"""Automatic updates on or off, the pause after an undo, and Undo the last update."""
import time
from pathlib import Path

import evenkeel_os_health as health
import evenkeel_os_jobs as jobs
import evenkeel_os_tool_common as common
import evenkeel_os_ui as ui
from evenkeel_os_paths import ADMIN_PROGRAM, SAFE_PROGRAM
from evenkeel_os_ui import N_, _, ask, offer_restart, say

PAUSE = Path(health.PAUSE)
SLEEP_WORKS = N_("Sleep works: the computer slept, woke up by itself, and everything still works.")


def updates_on():
    r = ui.answer(["systemctl", "is-enabled", "uupd.timer"], 120)
    return bool(r) and r.stdout.strip() == "enabled"


def paused_until():
    """When an undo's pause on automatic updates ends, or None when there is none."""
    try:
        until = int(PAUSE.read_text())
    except (OSError, ValueError):
        return None
    return until if until > time.time() else None


def pause_updates(w):
    """After an undo: pause automatic updates, so the next one doesn't bring the update straight back."""
    if not updates_on():
        return ""
    common.run_with_progress(N_("Pausing automatic updates."), ["pkexec", SAFE_PROGRAM, "updates", "pause"], title=w)
    until = paused_until()
    if not until:
        return _("Automatic updates could not be paused, so the next one may bring the update back. If it does, turn "
                 "off Automatic updates in Wheelhouse and tell your helper.")
    return _("Automatic updates are paused until {day}, so the bad update doesn't come back. They turn back on by "
             "themselves.").format(day=ui.day_text(until))


def updates():
    w = _("Automatic updates")
    off = (N_("Turning off automatic updates."), ["pkexec", ADMIN_PROGRAM, "updates", "off"],
           _("Automatic updates are off. Run System Update yourself to update."))
    until = paused_until() if updates_on() else None
    if until:
        answer = ask(_("Automatic updates are paused until {day}, after an undo, so the bad update doesn't come back. "
                       "They turn back on by themselves.\n\nRecommended: Keep the pause.\n\nOr Resume now: the next "
                       "daily update runs as normal. Or Turn off: nothing updates until you run System Update "
                       "yourself.").format(day=ui.day_text(until)),
                     ok=_("Resume now"), cancel=_("Keep the pause"), extra=_("Turn off"), title=w)
        if answer == "ok":
            step, cmd, text = (N_("Turning automatic updates back on."), ["pkexec", SAFE_PROGRAM, "updates", "resume"],
                               _("Automatic updates are back on. The next daily update runs as normal."))
        elif answer == "extra":
            step, cmd, text = off
        else:
            return 1
    elif updates_on():
        if ask(_("Automatic updates are on: everything updates by itself every day at 4 am.\n\nRecommended: Keep "
                 "them on. Updates fix security problems.\n\nOr Turn off: nothing updates until you run System "
                 "Update yourself."), ok=_("Turn off"), cancel=_("Keep them on"), title=w) != "ok":
            return 1
        step, cmd, text = off
    else:
        if ask(_("Automatic updates are off: nothing updates until you run System Update yourself.\n\nRecommended: "
                 "Turn on. Everything then updates by itself every day at 4 am, and updates fix security problems."),
               ok=_("Turn on"), cancel=_("Keep them off"), title=w) != "ok":
            return 1
        step, cmd, text = (N_("Turning on automatic updates."), ["pkexec", SAFE_PROGRAM, "updates", "on"],
                           _("Automatic updates are on."))
    rc = common.run_with_progress(step, cmd, title=w)
    if rc == 0:
        say(text, title=w)
        return 0
    common.not_changed(w, rc)
    return 1


def built(d):
    try:
        return time.localtime(int(d["timestamp"]))
    except (KeyError, ValueError, TypeError):
        return None


def when(d, other=None):
    """A version's date ("October 14"), with the time ("October 14, 1:03 AM") if `other` is from that day too."""
    t = built(d)
    if t is None:
        return _("an earlier date")
    o = built(other) if other is not None else None
    same_day = o is not None and t[:3] == o[:3]
    return ui.date_time_text(t) if same_day else ui.date_text(t)


def undo_update():
    w = _("Undo the last update")
    ds = health.deployments()
    if ds is None:
        say(_("Couldn't read which system versions are on this computer. Try again later."), "warning", title=w)
        return 1
    booted = next((d for d in ds if d.get("booted")), None)
    staged = next((d for d in ds if d.get("staged")), None)
    later = ("\n\n" + _("Automatic updates then pause for 3 days, so the bad update doesn't come straight back. If "
                        "the problem returns after that, turn off Automatic updates in Wheelhouse and tell your "
                        "helper.") if updates_on() else "")
    waiting_options = waiting_boot_options(ds, booted)
    if waiting_options:
        return drop_waiting_boot_options(waiting_options, w)
    if staged:
        return drop_waiting_update(staged, booted, later, w)
    return undo_without_waiting(ds, booted, later, w)


def waiting_boot_options(ds, booted):
    """The version waiting to start that is this system with other boot options (not an update), or None."""
    nxt = ds[0] if ds and not ds[0].get("booted") else None
    if nxt and booted and nxt.get("checksum") == booted.get("checksum") and \
            int(nxt.get("serial", 0)) > int(booted.get("serial", 0)):
        return nxt
    return None


def drop_waiting_boot_options(waiting, w):
    if ask(_("A change to the boot options is waiting. It starts at your next restart. It isn't an "
             "update.\n\nIf you don't want it: Don't use it. The computer starts with the boot options it has "
             "now, and automatic updates aren't paused.\n\nOr Keep it."), ok=_("Don't use it"),
           cancel=_("Keep it"), title=w) != "ok":
        return 1
    drop = ["rpm-ostree", "cleanup", "-p"] if waiting.get("staged") else ["rpm-ostree", "rollback"]
    if common.run_with_progress(N_("Removing the waiting change."), drop, title=w) != 0:
        common.not_changed(w)
        return 1
    say(_("Done. The computer starts with the boot options it has now."), title=w)
    return 0


def drop_waiting_update(staged, booted, later, w):
    # Translators: {booted} is a date such as "Oct 14", or the words "before it" when the date isn't known.
    if ask(_("An update from {staged} is waiting. It starts at your next restart. The version you're using now "
             "is from {booted}.\n\nIf you don't want it: Don't use it. Your computer keeps the version it has "
             "now. A boot options change made since the update came is dropped with it.").format(
                 staged=when(staged, booted), booted=when(booted, staged) if booted else _("before it")) +
           later + "\n\n" + _("Or Keep it."),
           ok=_("Don't use it"), cancel=_("Keep it"), title=w) != "ok":
        return 1
    if common.run_with_progress(N_("Removing the waiting update."), ["rpm-ostree", "cleanup", "-p"], title=w) != 0:
        common.not_changed(w)
        return 1
    note = pause_updates(w)
    say(_("Done. Your computer keeps the version it has now.") + (f"\n\n{note}" if note else ""), title=w)
    return 0


def explain_start_on_other_version(booted, newest, w):
    if int(newest.get("timestamp", 0)) <= int(booted.get("timestamp", 0)):
        # An earlier undo: the older version is set to start next time.
        offer_restart(_("It's already set: the version from {date} starts at your next restart.").format(
            date=when(newest, booted)))
    else:
        # Started from the boot menu on the older version: the newer one is still the one that starts.
        say(_("You're using the version from {current}, picked when the computer started. At your next restart "
              "the newer version, from {newer}, starts again.\n\nTo stay on this one, pick it again when the "
              "computer starts, and tell your helper.").format(current=when(booted, newest),
                                                               newer=when(newest, booted)), title=w)
    return 0


def undo_without_waiting(ds, booted, later, w):
    """Undo when no update or boot options change is waiting: by what the older version is."""
    if booted is not None and ds and ds[0] is not booted:
        return explain_start_on_other_version(booted, ds[0], w)
    older = next((d for d in ds if not d.get("booted") and not d.get("staged")), None)
    if older is None:
        say(_("There's no earlier version on this computer to go back to. Only the version you're using now is "
              "kept."), title=w)
        return 0
    if booted is not None and int(older.get("timestamp", 0)) > int(booted.get("timestamp", 0)):
        return use_newer_version(booted, older, w)
    if booted and older.get("checksum") == booted.get("checksum"):
        return undo_boot_options_change(w)
    return undo_to_older_version(booted, older, later, w)


def use_newer_version(booted, older, w):
    """The version not in use is the newer one, so an update was undone."""
    if ask(_("You're using an earlier version, from {current}, after an undo. The newer one, from {newer}, is "
             "still on this computer.\n\nIf the problem is fixed or you want it back: Use the newer version. It "
             "starts at your next restart.\n\nOr Cancel: the newer version comes back with the next update after "
             "the pause.").format(current=when(booted, older), newer=when(older, booted)),
           ok=_("Use the newer version"), title=w) != "ok":
        return 1
    rc = common.run_with_progress(N_("Setting the newer version to start next time."), ["rpm-ostree", "rollback"],
                                  title=w)
    if rc != 0:
        common.not_changed(w, rc)
        return 1
    back = ""
    if paused_until():
        common.run_with_progress(N_("Turning automatic updates back on."),
                                 ["pkexec", SAFE_PROGRAM, "updates", "resume"], title=w)
        back = (_("Automatic updates are still paused after the undo. Resume them in Automatic updates.")
                if paused_until() else _("Automatic updates are back on."))
    offer_restart(_("Done. The version from {date} starts at your next restart.").format(
        date=when(older, booted)), back)
    return 0


def undo_boot_options_change(w):
    """The version running now differs from the one before only in its boot options."""
    if ask(_("The version you're using now is the one before it with boot options changed in "
             "Wheelhouse.\n\nUndo the change: the computer starts with the boot options it had before, at your "
             "next restart. Automatic updates aren't paused.\n\nOr Cancel."), ok=_("Undo the change"),
           title=w) != "ok":
        return 1
    if common.run_with_progress(N_("Setting the earlier boot options to start next time."), ["rpm-ostree", "rollback"],
                                title=w) != 0:
        common.not_changed(w)
        return 1
    offer_restart(_("Done. The earlier boot options start at your next restart."))
    return 0


def undo_to_older_version(booted, older, later, w):
    # Translators: {current} is a date such as "Oct 14", or the words "the last update" when the date isn't known.
    if ask(_("The version you're using now is from {current}. The one from before it, from {older}, is still on this "
             "computer.\n\nIf something stopped working after the last update: Undo the update. The version from "
             "{older} starts at your next restart. Your files and your apps aren't touched.").format(
                 current=when(booted, older) if booted else _("the last update"), older=when(older, booted)) +
           later + "\n\n" + _("Or Cancel."),
           ok=_("Undo the update"), title=w) != "ok":
        return 1
    rc = common.run_with_progress(N_("Setting the earlier version to start next time."), ["rpm-ostree", "rollback"],
                                  title=w)
    if rc != 0:
        common.not_changed(w, rc)
        return 1
    offer_restart(_("Done. The version from {date} starts at your next restart.").format(
        date=when(older, booted)), pause_updates(w))
    return 0


SLEEP_TEST_TIME = 400       # seconds for the password, the sleep (up to 2 minutes) and a minute for things to come back
SLEEP_BROKEN = 3            # the admin helper's sleep-test: something stopped working
SLEEP_UNTESTABLE = 4        # the admin helper's sleep-test: sleep can't be tested here


def test_sleep():
    """Wheelhouse's Test sleep: one 20-second sleep, then whether everything still works, and Undo if not."""
    w = _("Test sleep")
    again = _("Ask after updates again") if jobs.SLEEP_OFFER_OFF.exists() else None
    answer = ask(_("The computer sleeps for about 20 seconds, then wakes up by itself. The screen goes dark while it "
                   "sleeps. Then it checks that everything that worked before still works.\n\nSave your work first. If "
                   "it doesn't wake up, or the screen stays black, hold the power button until it turns off, turn it "
                   "on, and use Undo the last update if this started after an update."),
                 ok=_("Test sleep"), extra=again, title=w)
    if answer == "extra":
        jobs.SLEEP_OFFER_OFF.unlink(missing_ok=True)
        say(_("After an update that can affect sleep, your computer offers the sleep test again."), title=w)
        return 0
    if answer != "ok":
        return 1
    bar = common.busy(_("Testing sleep."), w)
    r = ui.answer(["pkexec", ADMIN_PROGRAM, "sleep-test"], SLEEP_TEST_TIME)
    ui.finish(bar)
    return sleep_result(w, r.returncode if r else 1, r.stdout if r else "")


def sleep_result(w, rc, broke):
    """Say what the sleep test found, and offer Undo when something broke."""
    if rc == 0:
        say(_(SLEEP_WORKS), title=w)
    elif rc == SLEEP_BROKEN:
        names = "\n".join(f"  \u2022 {health.display(n)}" for n in broke.splitlines() if n)
        if ask(_("Sleep doesn't work right.\n\nThese broke during the sleep test:\n{broke}\n\nIf this started "
                 "after an update, Undo the last update can take you back to the version from before "
                 "it.").format(broke=names), ok=_("Undo the last update"), cancel=_("Close"), title=w) == "ok":
            return undo_update()
    elif rc == SLEEP_UNTESTABLE:
        say(_("Sleep can't be tested on this computer: it hasn't slept and woken up here yet, its clock can't "
              "wake it up, sleep is switched off, or it's a virtual machine."), "warning", title=w)
    else:
        common.not_changed(w, rc)
    return min(rc, 1)
