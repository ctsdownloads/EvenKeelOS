"""At login, what the computer did by itself (went back, put settings back), and the question before a restart."""
import os
import subprocess
import time
from pathlib import Path

import evenkeel_os_health as health
import evenkeel_os_jobs as jobs
import evenkeel_os_screen as screen
import evenkeel_os_sleep as sleep
import evenkeel_os_tool_problems as problems
import evenkeel_os_tool_tests as rollback_tests
import evenkeel_os_tool_updates as updates
import evenkeel_os_trial as trial
import evenkeel_os_ui as ui
from evenkeel_os_paths import ADMIN_PROGRAM, TOOLS_PROGRAM
from evenkeel_os_ui import GUI, N_, _, ngettext, notify, say

# "update|test|boot-options|settings-test|settings-failed <time>", written by greenboot (90-evenkeel-os-rolled-back.sh)
ROLLED_BACK = Path("/var/lib/evenkeel-os/rolled-back")
ROLLED_BACK_WHY = Path("/var/lib/evenkeel-os/rolled-back-why")   # what the trial check found broken, for this note
ROLLED_BACK_SHOWN = jobs.STATE / "rolled-back-shown"     # the automatic rollback note this user has seen
# "repair|test <time> <saved time>", then the paths put back; written by evenkeel-os-settings in greenboot's red.d
SETTINGS_REPAIRED = Path("/var/lib/evenkeel-os/settings-repaired")
SETTINGS_SHOWN = jobs.STATE / "settings-repaired-shown"   # the settings repair note this user has seen
SCREEN_SHOWN = jobs.STATE / "screen-errors-shown"         # the screen errors note this user has seen
NOTE_DAYS = 3
LISTED_PATHS = 10
MAX_LISTED_NAMES = 12
ZENITY_CANCEL_CODE = 4
ZENITY_ESC_CODE = 9
ZENITY_TIMEOUT_CODE = 5
QUICK_CLOSE_LIMIT = 3


def greenboot_state():
    """Whether greenboot's start-up checks are "active" (done and passed), "activating" (running), or neither."""
    r = ui.answer(["systemctl", "is-active", "greenboot-healthcheck.service"])
    return r.stdout.strip() if r else ""


def updates_stuck():
    """Say that automatic updates have failed for 3 days, with a way to the Updates tab."""
    if ui.ask(_("Automatic updates haven't worked for 3 days.\n\nYour computer keeps trying by itself. This happens "
                "when it's offline, on low battery or power saver, very busy, or a download keeps failing. Open "
                "Updates to try again now."),
              ok=_("Open Updates"), cancel=_("Close"), title=_("Updates")) == "ok":
        ui.launch([TOOLS_PROGRAM, "--page=updates"])
    return 0


def settings_note():
    """Say once, at login, that missing settings were put back (only once this start passed its checks)."""
    w = _("Settings put back")
    if greenboot_state() != "active":
        return 0
    try:
        lines = SETTINGS_REPAIRED.read_text().splitlines()
        kind, stamp, saved = lines[0].split()
        saved = ui.date_time_text(time.localtime(int(saved)))
    except (OSError, ValueError, IndexError):
        return 0
    # Only soon after: an account made later doesn't get an old message.
    if time.time() - int(stamp) > 3 * 86400:
        return 0
    if SETTINGS_SHOWN.is_file() and SETTINGS_SHOWN.read_text().strip() == stamp:
        return 0
    paths = lines[1:]
    named = [_(rollback_tests.SETTINGS_NAMES[p]) for p in paths if p in rollback_tests.SETTINGS_NAMES]
    rest = [p for p in paths if p not in rollback_tests.SETTINGS_NAMES]
    what = ", ".join(named + rest[:LISTED_PATHS]) + (
        " " + _("and {n} more").format(n=len(rest) - LISTED_PATHS) if len(rest) > LISTED_PATHS else "")
    if kind == "test":
        notify(_("The settings repair test worked."))
        say(ngettext("The test worked. At the next start your computer found important settings missing, put back "
                     "{n} setting from the copy it saved {saved}, and restarted by itself.\n\nPut back: {what}.",
                     "The test worked. At the next start your computer found important settings missing, put back "
                     "{n} settings from the copy it saved {saved}, and restarted by itself.\n\nPut back: {what}.",
                     len(paths)).format(n=len(paths), saved=saved, what=what), title=w)
    else:
        notify(_("Your computer put back missing system settings."))
        say(ngettext("The last start failed its start-up checks, and some system settings were missing or replaced. "
                     "Your computer put back {n} from the copy it saved {saved}, then restarted. Your files and "
                     "apps aren't touched.\n\nPut back: {what}.\n\nIf it happens again, tell your helper. Save "
                     "problem details in Wheelhouse makes a file to send them.",
                     "The last start failed its start-up checks, and some system settings were missing or replaced. "
                     "Your computer put back {n} from the copy it saved {saved}, then restarted. Your files and "
                     "apps aren't touched.\n\nPut back: {what}.\n\nIf it happens again, tell your helper. Save "
                     "problem details in Wheelhouse makes a file to send them.",
                     len(paths)).format(n=len(paths), saved=saved, what=what), "warning", title=w)
    jobs.remember(SETTINGS_SHOWN, stamp)
    return 0


def what_broke(stamp):
    """What the trial check found broken on the newer version, in plain words, if it was this rollback's cause."""
    try:
        found, *names = ROLLED_BACK_WHY.read_text().splitlines()
        found = int(found)
    except (OSError, ValueError):
        return ""
    # Written by the failed start, shortly before the rollback's note.
    if not 0 <= int(stamp) - found <= ui.SECONDS_PER_DAY or not names:
        return ""
    return bullets(list(dict.fromkeys(n for n in names if n)))


def rolled_back_note():
    """Say once, at login, that the computer went back to the previous version by itself."""
    w = _("Automatic rollback")
    # greenboot may still be checking this start (it waits for a login); the note is written when it's done.
    for _wait in range(240):
        if greenboot_state() != "activating":
            break
        time.sleep(5)
    try:
        kind, stamp = ROLLED_BACK.read_text().split()
    except (OSError, ValueError):
        return 0
    if ROLLED_BACK_SHOWN.is_file() and ROLLED_BACK_SHOWN.read_text().strip() == stamp:
        return 0
    ds = health.deployments() or []
    booted = next((d for d in ds if d.get("booted")), None)
    # Translators: {since} is a date such as "Oct 14", or the words "before the update" when the date isn't known.
    since = updates.when(booted) if booted else _("before the update")
    went_back = _("Your computer went back to the previous version.")
    notify({"settings-test": _("The settings repair test didn't work."),
            "test": _("The automatic rollback test worked.")}.get(kind, went_back))
    if kind == "settings-test":
        say(_("The settings repair test didn't work: your computer couldn't put the deleted settings back, so it went "
              "back to the version from {since}, which has its own settings. Your files and apps aren't touched, "
              "and automatic updates aren't paused.\n\nTell your helper. Save problem details in Wheelhouse makes "
              "a file to send them.").format(since=since), "warning", title=w)
    elif kind == "settings-failed":
        say(_("Some important system settings were broken, and putting them back didn't fix the start, so your "
              "computer went back to the version from {since}, which has its own settings. Your files and apps "
              "aren't touched, and automatic updates aren't paused.\n\nTell your helper. Save problem details in "
              "Wheelhouse makes a file to send them.").format(since=since), "warning", title=w)
    elif kind == "boot-options":
        broke = what_broke(stamp)
        say(_("The computer didn't start properly with the boot options changed in Wheelhouse, so it went back to "
              "the version from {since}, with the boot options it had before.").format(since=since) +
            ("\n\n" + _("What stopped working with them:") + f"\n{broke}\n\n" if broke else " ") +
            _("Your files and apps aren't touched, and automatic updates aren't paused.\n\nThe setting that caused "
              "it isn't in use. Updates and disk, Boot options in Wheelhouse shows what's in use now."), "warning",
            title=w)
    elif kind == "test":
        broke = what_broke(stamp)
        say(_("The test worked. Your computer went back by itself to the version from {since}, and the test copy is "
              "removed.").format(since=since) +
            ("\n\n" + _("What the test copy found broken:") + f"\n{broke}" if broke else ""), title=w)
    else:
        until = updates.paused_until()
        pause = (_("Automatic updates are paused until {day}, so the same update doesn't come straight back. They "
                   "turn back on by themselves.").format(day=ui.day_text(until)) if until else "")
        broke = what_broke(stamp)
        if broke:
            why = _("Your computer went back to the version from {since}, because these stopped working on the newer "
                    "version:\n{broke}\n\nYour files and your apps aren't touched.").format(since=since, broke=broke)
        else:
            why = _("Your computer went back to the version from {since}, because the newer version didn't start "
                    "properly. Your files and your apps aren't touched.").format(since=since)
        say(why + (f"\n\n{pause}" if pause else "") +
            "\n\n" + _("If it happens again, tell your helper. Save problem details in Wheelhouse makes a file to "
                       "send them."), "warning", title=w)
    jobs.remember(ROLLED_BACK_SHOWN, stamp)
    return 0


def screen_note():
    """Say once, at login, that the update stayed though the log has new screen errors, and save them to a file."""
    found = screen.read_note()
    if found is None or greenboot_state() != "active":
        return 0
    stamp, errors = found
    if time.time() - int(stamp) > NOTE_DAYS * ui.SECONDS_PER_DAY:      # an account made later gets no old message
        return 0
    if SCREEN_SHOWN.is_file() and SCREEN_SHOWN.read_text().strip() == stamp:
        return 0
    text = (_("The update works, but the log has screen errors that weren't there before it:\n{errors}").format(
        errors=bullets(errors)) + "\n\n" +
        _("Your computer kept the update, because you could log in. Watch for a screen that flickers, freezes or goes "
          "black. If that happens, now or later, you can go back to the version before: open Wheelhouse, Updates and "
          "disk, Undo the last update."))
    name = f"screen-errors-{time.strftime('%Y-%m-%d-%H%M', time.localtime(int(stamp)))}.txt"
    try:
        folder = problems.documents()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text + "\n")
        text += "\n\n" + _("This is saved in {name}, in your Documents folder.").format(name=name)
    except OSError:
        print("The screen errors couldn't be saved to a file.")
    notify(_("The update works, but the log has screen errors."))
    answer = ui.ask(text, ok=_("Open Wheelhouse"), cancel=_("Close"), title=_("Screen errors"))
    jobs.remember(SCREEN_SHOWN, stamp)
    if answer == "ok":
        ui.launch([TOOLS_PROGRAM, "--page=updates"])
    return 0


RESTART_QUESTION = Path(trial.QUESTION)    # the boot ID, then what broke


def bullets(names):
    """Saved item names as a list in the person's language, at most 12 and a count of the rest."""
    more = "\n  " + _("and {n} more").format(n=len(names) - MAX_LISTED_NAMES) if len(names) > MAX_LISTED_NAMES else ""
    return "\n".join(f"  \u2022 {health.display(n)}" for n in names[:MAX_LISTED_NAMES]) + more


def restart_question(kind, start):
    """Ask before an automatic restart: 0 restart now, 3 keep (password given), 1 window couldn't show."""
    try:
        names = [n[:200] for n in RESTART_QUESTION.read_text().splitlines()[1:] if n]
    except OSError:
        return 1
    broke = bullets(names)
    test = next((_(t) for k, t, _see in rollback_tests.ROLLBACK_TESTS
                 if k == kind and k in rollback_tests.AFTER_LOGIN_TESTS), None)
    last = start == "last"
    if test:
        text, ok, other = restart_test_wording(test, kind, last, broke)
        timed = kind == "graphics"
    elif kind in ("update", "boot-options"):
        text, ok, other = restart_update_wording(kind, last, broke)
        timed = True
    else:
        return 1
    if not GUI:
        return 1
    return ask_before_restart(text, ok, other, timed, bool(test))


def restart_test_wording(test, kind, last, broke):
    """(the question, the button that restarts, the other button) for a test that runs after login."""
    found = (_("This start found these still broken, as the test expects:") if last else
             _("This start found these broken, as the test expects:"))
    then = (_("Restart now: the computer restarts back on this version, and the test copy is removed. At login, a "
              "note says the test worked.") if last else
            _("Restart now: the computer restarts and tries the test copy once more. About 3 minutes after you "
              "log in, this window shows once more, and the start after that is back on this version, with the "
              "test copy removed."))
    text = (_("{test}: the test is working.").format(test=test) + f"\n\n{found}\n{broke}\n\n{then}\n\n" +
            _("Not yet: nothing restarts until you click Restart now, so you can save your work first."))
    if kind == "graphics":
        text += "\n\n" + _("No answer in 2 minutes: it restarts by itself, because this test can leave the "
                           "screen black.")
    return text, _("Restart now"), _("Not yet")


def sleep_dialog(*args):
    """zenity's result for a sleep window; its exit code 1 is then only a window that couldn't open or was lost."""
    os.environ.update(ZENITY_CANCEL=str(ZENITY_CANCEL_CODE), ZENITY_ESC=str(ZENITY_ESC_CODE))
    return ui.zenity(*args, "--no-markup", title=_("Sleep test"))


def answered(text, ok, cancel, *more):
    """The button clicked in a sleep window, "esc" when it was closed, or None when it couldn't show or was lost."""
    r = sleep_dialog("--question", f"--text={text}", f"--ok-label={ok}", f"--cancel-label={cancel}", *more)
    if r.stdout.strip():                 # the third button, by its words
        return r.stdout.strip()
    return {0: ok, ZENITY_CANCEL_CODE: cancel, ZENITY_ESC_CODE: "esc"}.get(r.returncode)


def sleep_offer(kind):
    """Offer the sleep test after an update: sleep.RAN to run it, sleep.NO_THANKS, or 1 when no window could show."""
    if not GUI:
        return 1
    if kind == "update" and jobs.SLEEP_OFFER_OFF.exists():
        return sleep.NO_THANKS
    text = (_("Check that sleep still works after this update?") + "\n\n" +
            _("The screen goes dark for about 20 seconds while the computer sleeps, then it wakes up by itself. Then "
              "it checks that everything came back, for up to a minute, and a window says how it went. Save your "
              "work first.") + "\n\n" +
            _("If something broke, the window offers to go back to the version before the update. If the computer "
              "doesn't wake up, or the screen stays black, hold the power button until it turns off, then turn it on: "
              "it goes back by itself."))
    test_now, stop = _("Test now"), _("Don't ask again")
    answer = answered(text, test_now, _("No thanks"), f"--extra-button={stop}")
    if answer == stop:
        jobs.remember(jobs.SLEEP_OFFER_OFF)
    if answer is None:
        return 1
    return sleep.RAN if answer == test_now else sleep.NO_THANKS


def sleep_broken(names):
    """After the sleep test found a problem: sleep.RAN to go back, sleep.NO_THANKS to keep it, 1 for no answer."""
    if not GUI:
        return 1
    go, keep = _("Go back now"), _("Keep this update")
    text = (_("Sleep doesn't work right on this version.\n\nThese broke during the sleep test:\n{broke}").format(
        broke=bullets(names)) + "\n\n" +
        _("Go back now: the computer restarts on the version from before the update, so save your work first. Your "
          "files and apps aren't touched. If automatic updates are on, they pause for 3 days, so the same update "
          "doesn't come straight back.") + "\n\n" +
        _("Keep this update: choose this if sleep already had this problem before the update. Undo the last update in "
          "Wheelhouse can still take you back later."))
    return {go: sleep.RAN, keep: sleep.NO_THANKS}.get(answered(text, go, keep, "--default-cancel"), 1)


SLEEP_ENDED = {"fine": updates.SLEEP_WORKS,
               "same": N_("Nothing new broke in the sleep test. What was already broken after a sleep still is."),
               "stays": N_("Going back didn't work now. To go back, use Undo the last update in Wheelhouse."),
               "restart": N_("Restart your computer to go back to the version from before the update.")}


def sleep_told(what):
    """Say how the sleep test ended when there's nothing to choose; 0 once it's been seen, 1 if it couldn't show."""
    if not GUI:
        return 1
    seen = (0, ZENITY_CANCEL_CODE, ZENITY_ESC_CODE)
    return int(sleep_dialog("--info", f"--text={_(SLEEP_ENDED[what])}").returncode not in seen)


def sleep_window(window, words):
    """One of the sleep test's windows, by the name the startup check starts it with."""
    if window == "sleep-broken":
        return sleep_broken(words)
    return sleep_offer(words[0]) if window == "sleep-offer" else sleep_told(words[0])


def restart_update_wording(kind, last, broke):
    """(the question, the button that restarts or goes back, the button that keeps it) for an update or boot options."""
    if last:
        head = (_("Still not working after a restart.\n\nThese still don't work since the update:\n{broke}")
                if kind == "update" else
                _("Still not working after a restart.\n\nThese still don't work since the Boot options "
                  "change:\n{broke}")).format(broke=broke)
        go = (_("Recommended: Go back now. The computer restarts on the version that worked before. Your files "
                "and apps aren't touched. If automatic updates are on, they pause for 3 days, so the same update "
                "doesn't come straight back.") if kind == "update" else
              _("Recommended: Go back now. The computer restarts with the boot options you had before."))
        ok = _("Go back now")
    else:
        head = (_("Something stopped working after the update.\n\nThese worked before the update and don't "
                  "now:\n{broke}") if kind == "update" else
                _("Something stopped working after the Boot options change.\n\nThese worked before the Boot "
                  "options change and don't now:\n{broke}")).format(broke=broke)
        go = _("Recommended: Restart now. The computer restarts and tries once more. If it's still broken, this "
               "window asks once more about 3 minutes after you log in, and then it can go back.")
        ok = _("Restart now")
    other = _("Keep this update") if kind == "update" else _("Keep these options")
    later = (_("Undo the last update in Wheelhouse can still take you back later.") if kind == "update" else
             _("Boot options in Wheelhouse can change them back later."))
    text = (f"{head}\n\n{go}\n\n" +
            _("{other}: no more automatic restarts, and what broke stays broken. Needs an administrator to "
              "approve it.").format(other=other) + f" {later}\n\n" +
            (_("No answer in 2 minutes: it goes back by itself.") if last else
             _("No answer in 2 minutes: it restarts by itself.")))
    return text, ok, other


def ask_before_restart(text, ok, other, timed, waits_for_restart_click):
    """Show the question until it's answered (see restart_question for the exit codes)."""
    # zenity's own exit code 1 is a window that couldn't open or lost the screen; Esc opens it again.
    os.environ.update(ZENITY_CANCEL=str(ZENITY_CANCEL_CODE), ZENITY_ESC=str(ZENITY_ESC_CODE))
    notify(_("Your computer needs an answer before it restarts."))
    end = time.monotonic() + trial.COUNTDOWN if timed else None
    quick = 0
    waiting = False
    while True:
        left = int(end - time.monotonic()) if end else 0
        if end and left <= 0:
            return 0
        opened = time.monotonic()
        r = ui.zenity("--question", "--no-markup", f"--text={text}", f"--ok-label={ok}", f"--cancel-label={other}",
                      *([f"--timeout={left}"] if end else []), title=_("Automatic rollback"))
        if r.returncode in (0, ZENITY_TIMEOUT_CODE):      # Restart now (or Go back now), or no answer in time
            return 0
        if r.returncode == ZENITY_ESC_CODE:
            quick = quick + 1 if time.monotonic() - opened < 1 else 0
            if quick >= QUICK_CLOSE_LIMIT:              # it closes as soon as it opens: it can't show
                return 1
            continue
        if r.returncode != ZENITY_CANCEL_CODE:
            return 1
        if waits_for_restart_click:
            if not waiting:
                text = _("Restart now is waiting: click it once your work is saved.") + "\n\n" + text
                waiting = True
            end = None                  # Not yet: no restart until Restart now
            continue
        answer = ask_administrator_to_keep(end)
        if answer is not None:
            return answer


def ask_administrator_to_keep(end):
    """Ask for the password to keep the update: 0 when time ran out, the keep answer when given, else None."""
    # The password window gets what's left of the countdown, and at least a minute to type in.
    try:
        rc = subprocess.run(["pkexec", ADMIN_PROGRAM, "keep-update"], capture_output=True,
                            timeout=max(int(end - time.monotonic()), 60), check=False).returncode
    except subprocess.TimeoutExpired:
        return 0
    return trial.KEEP_ANSWER if rc == 0 else None
