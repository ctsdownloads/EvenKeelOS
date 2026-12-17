"""What the Wheelhouse jobs share: the password box, the progress window and what to say when a job didn't work."""
import getpass
import subprocess
import time
from pathlib import Path

import evenkeel_os_health as health
import evenkeel_os_ui as ui
from evenkeel_os_ui import GUI, _, say

SAFE = "/usr/libexec/evenkeel-os-tools-safe"
CACHE = Path.home() / ".cache" / "evenkeel-os"
LOG = CACHE / "tools.log"
DISK_UNLOCK_ON = Path(health.DISK_UNLOCK_ON)


def password(text):
    """The disk password, typed. None when cancelled."""
    if GUI:
        r = ui.zenity("--password", f"--text={text}")
        return r.stdout.rstrip("\n") if r.returncode == 0 and r.stdout.strip() else None
    try:
        return getpass.getpass(text + " ") or None
    except EOFError:
        return None


def busy(text, title=None):
    """Show a moving progress window with this text (or print it without a desktop). Close it with ui.finish."""
    if not GUI:
        print(text)
        return None
    return ui.progress(text, title=title)


def run_with_progress(text, cmd, stdin=None, title=None):
    """Run one command with a progress window; its exit code. text is English (N_): the log keeps it as is."""
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n$ {' '.join(cmd)}\n")
        log.flush()
        bar = busy(_(text), title)
        try:
            rc = subprocess.run(cmd, input=stdin, stdout=log, stderr=subprocess.STDOUT, text=True,
                                check=False).returncode
        except OSError as e:
            log.write(f"{e}\n")
            rc = 127
        ui.finish(bar)
    return rc


def failure(rc, other):
    """What to say when a job run through pkexec stopped: the password wasn't given (126, 127), or other."""
    return _("The administrator password wasn't given, so nothing was changed.") if rc in (126, 127) else other


def not_changed(w, rc=1):
    """A job that stopped without changing anything: no administrator password, or a failure in the log."""
    say(failure(rc, _("It didn't work, and nothing was changed.\n\nThe details are in {log}").format(log=LOG)),
        "warning", title=w)


def done_disk(rc, text, w):
    if rc == 0:
        say(text, title=w)
        return 0
    if rc == health.WRONG_DISK_PASSWORD:
        say(_("That isn't the disk password, so nothing was changed. Try again."), "warning", title=w)
    elif rc == health.DISK_PASSWORD_LOCKED:
        say(_("That was the wrong disk password too many times, so it's locked for an hour. Nothing was changed. "
              "Try again after that."), "warning", title=w)
    else:
        say(failure(rc, _("It didn't work, and nothing was changed. Try again later.\n\nThe details are in {log}")
                    .format(log=LOG)), "warning", title=w)
    return 1
