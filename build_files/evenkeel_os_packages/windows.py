"""Progress windows, running steps, and explaining failures."""
import html
import os
import re
import signal
import subprocess
import sys
import time

import evenkeel_os_ui as ui
from evenkeel_os_ui import GUI, _, N_, ask, notify, say
from evenkeel_os_packages import common


BUSY = common.CACHE / ".busy"   # what this run is doing, for a second window that has to wait for it
LOG_LIMIT = 2_000_000
LOG_KEPT = 500_000


DONE, FAILED, STOPPED = "done", "failed", "stopped"     # how a run of steps ended; stopped: the person pressed Cancel


class Progress:
    """The progress window for a run of steps; with no window (none shown, or closed), steps print instead."""

    def __init__(self, text, count, options):
        self.count = count
        self.bar = None
        self.cancels = ui.NO_CANCEL not in options      # closing the window stops the run, instead of hiding it
        if GUI:
            self.bar = ui.progress(text, ((ui.PULSATE,) if count == 1 else ()) + options)
        else:
            print(text)

    def show(self, *lines):
        if self.bar:
            ui.feed(self.bar, *lines)

    def announce(self, i, label):
        """Show which step starts: with a percentage when there are several."""
        self.show(*([str(int(100 * i / self.count))] if self.count > 1 else []), "# " + html.escape(label))
        if not self.bar:
            print("  " + label)

    def closed(self):
        return bool(self.bar) and self.bar.poll() is not None

    def drop_bar(self):
        """Go on without the window, which the person closed: steps print instead."""
        self.bar = None

    def finish(self):
        if self.bar:
            ui.finish(self.bar)


def trim_log():
    """Keep the log from growing without end: only its last part is kept once it is too big."""
    if common.LOG.exists() and common.LOG.stat().st_size > LOG_LIMIT:
        common.LOG.write_bytes(common.LOG.read_bytes()[-LOG_KEPT:])


def log_note(text):
    """Add a dated line to the install log, the one a failed install points to; else show it in the terminal."""
    line = f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n"
    try:
        common.CACHE.mkdir(parents=True, exist_ok=True)
        trim_log()
        with open(common.LOG, "a") as log:
            log.write(line)
    except OSError as e:       # a log that can't be written mustn't stop what is being noted
        print(f"{line.strip()} (not saved to {common.LOG}: {e})", file=sys.stderr)


def wait_for(proc, label, window):
    """Wait for a step to end, saying every minute that it still runs; True if the person stopped it with Cancel."""
    began, shown = time.time(), 0
    while proc.poll() is None:
        time.sleep(1)
        if window.closed():
            if window.cancels:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                proc.wait()
                return True
            window.drop_bar()
        mins = int(time.time() - began) // 60
        if mins > shown:
            shown = mins
            window.show("# " + html.escape(_("{label}  ({mins} min so far)").format(label=label, mins=mins)))
    return False


def run_step(label, cmd, log, window):
    """Run one step and write it to the log; DONE, FAILED or STOPPED."""
    log.write("$ " + " ".join(cmd) + "\n")
    log.flush()
    try:
        # English output, in any language: explain() reads the log for the usual reasons a step fails.
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except OSError as e:
        log.write(f"{e}\n")
        return FAILED
    if wait_for(proc, label, window):
        return STOPPED
    return DONE if proc.returncode == 0 else FAILED


def labelled(text, steps):
    """The steps as (label, command) pairs: a plain command takes the run's text as its label."""
    return [st if isinstance(st, tuple) else (text, st) for st in steps]


def run_steps_quietly(text, steps):
    """Run (label, command) steps with no window, as a login task does; True if all worked."""
    commands = [cmd for _label, cmd in labelled(text, steps)]
    return all(subprocess.run(cmd, capture_output=True, check=False).returncode == 0 for cmd in commands)


def run_steps(text, steps):
    """Run (label, command) steps with a progress window; True if all worked."""
    return run_in_window(text, steps, (ui.NO_CANCEL,)) == DONE


def run_steps_or_stop(text, steps):
    """Run steps with a progress window that has a Cancel button; DONE, FAILED or STOPPED."""
    return run_in_window(text, steps, ())


def run_in_window(text, steps, options):
    """Run the steps one after another in a progress window with these options, until one doesn't end DONE."""
    steps = labelled(text, steps)
    common.CACHE.mkdir(parents=True, exist_ok=True)
    trim_log()
    ended = DONE
    with open(common.LOG, "a") as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
        BUSY.write_text(text)
        window = Progress(text, len(steps), options)
        for i, (label, cmd) in enumerate(steps):
            window.announce(i, label)
            ended = run_step(label, cmd, log, window)
            if ended != DONE:
                break
    window.finish()
    return ended


def log_tail(n=4000):
    try:
        with open(common.LOG, errors="replace") as f:
            text = f.read()
        return text[text.rfind("\n=== "):][-n:] if "\n=== " in text else text[-n:]
    except OSError:
        return ""


# Usual reasons an install fails: (what the log holds, what to say), in the order they are tried.
REASONS = (
    (r"no space left on device", N_("The disk is full. Free some space, then try again.")),
    (r"could not resolve|temporary failure resolving|name or service not known|network is unreachable|"
     r"connection timed out|curl error|failed to download|cannot download|tls handshake",
     N_("It could not reach the internet. Check the connection, then try again.")),
    (r"conflicts with file from package|file [^\n]* conflicts",
     N_("It would replace a file that belongs to the system, so it was not added.")),
    (r"different architecture|wrong architecture|incompatible architecture",
     N_("It is made for a different kind of processor than this computer has.")),
    (r"not authorized|accessdenied|authentication (failed|dismissed)|request dismissed",
     N_("The administrator password was not given, so nothing was changed.")),
    (r"no such container|error: container .* does not exist|cannot find container",
     N_("The box is missing or broken.")),
)


def missing_package(low):
    """The reason when a package the file needs is not in Fedora or the Ubuntu box, or ''."""
    m = re.search(r"nothing provides ([^\s]+)", low)
    if m:
        return _("It needs {name}, which Fedora {version} does not have. "
                 "It may be made for a different Fedora version.").format(name=m.group(1),
                                                                          version=common.fedora_version())
    m = re.search(r"depends: ([^\s]+)[^\n]*but (it is not installable|it is not going to be installed|[^\n]*is to be "
                  r"installed)", low)
    if m:
        return _("It needs {name}, which the Ubuntu box (Ubuntu 24.04) does not have. "
                 "It may be made for a newer or older Ubuntu.").format(name=m.group(1))
    if "unmet dependencies" in low:
        return _("It needs parts that the Ubuntu box (Ubuntu 24.04) does not have. "
                 "It may be made for a newer or older Ubuntu.")
    return ""


def explain(log):
    """The usual reasons an install fails, in plain words, or ''."""
    low = log.lower()
    return missing_package(low) or next((_(text) for pattern, text in REASONS if re.search(pattern, low)), "")


def failed(what, offer=None, reason=""):
    """Say that something did not work, in plain words when the reason is a usual one. offer: (button, action)."""
    log = log_tail()
    reason = reason or explain(log)
    if not reason:
        lines = [line for line in log.splitlines() if line.strip() and not line.startswith(("===", "$ "))]
        reason = _("The last lines of the log:") + "\n" + "\n".join(lines[-4:]) if lines else ""
    notify(_("{what} did not work.").format(what=what))
    text = _("{what} did not work.\n\n{reason}\n\nThe full details are in {log}").format(
        what=what, reason=reason, log=common.LOG)
    if offer:
        if ask(text, ok=offer[0], cancel=_("Close")) == "ok":
            return offer[1]()
        return 1
    say(text, "error")
    return 1
