"""Progress windows, running steps, and explaining failures."""
import html
import os
import re
import signal
import subprocess
import time

import evenkeel_os_ui as ui
from evenkeel_os_ui import GUI, _, N_, ask, notify, say
from evenkeel_os_packages import common


CANCELLED = False      # set by run_steps when the person pressed Cancel
BUSY = common.CACHE / ".busy"   # what this run is doing, for a second window that has to wait for it
LOG_LIMIT = 2_000_000
LOG_KEPT = 500_000


class Progress:
    """The progress window for a run of steps; with no window (none shown, or closed), steps print instead."""

    def __init__(self, text, count, cancel):
        self.count = count
        self.bar = None
        if GUI:
            self.bar = ui.progress(text, pulsate=count == 1, cancel=cancel)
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


def wait_for(proc, label, window, cancel):
    """Wait for a step to end, saying every minute that it still runs; Cancel stops it."""
    global CANCELLED  # noqa: PLW0603  # other modules read windows.CANCELLED
    began, shown = time.time(), 0
    while proc.poll() is None:
        time.sleep(1)
        if window.closed():
            if cancel:
                CANCELLED = True
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                proc.wait()
                break
            window.drop_bar()
        mins = int(time.time() - began) // 60
        if mins > shown:
            shown = mins
            window.show("# " + html.escape(_("{label}  ({mins} min so far)").format(label=label, mins=mins)))


def run_step(label, cmd, log, window, cancel):
    """Run one step and write it to the log; True if it worked."""
    log.write("$ " + " ".join(cmd) + "\n")
    log.flush()
    try:
        # English output, in any language: explain() reads the log for the usual reasons a step fails.
        proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except OSError as e:
        log.write(f"{e}\n")
        return False
    wait_for(proc, label, window, cancel)
    return not CANCELLED and proc.returncode == 0


def run_steps(text, steps, cancel=False, quiet=False):
    """Run (label, command) steps with a progress window (quiet: none, as a login task does); True if all worked."""
    steps = [st if isinstance(st, tuple) else (text, st) for st in steps]
    if quiet:
        return all(subprocess.run(cmd, capture_output=True, check=False).returncode == 0 for _label, cmd in steps)
    global CANCELLED  # noqa: PLW0603  # other modules read windows.CANCELLED
    CANCELLED = False
    common.CACHE.mkdir(parents=True, exist_ok=True)
    trim_log()
    ok = True
    with open(common.LOG, "a") as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
        BUSY.write_text(text)
        window = Progress(text, len(steps), cancel)
        for i, (label, cmd) in enumerate(steps):
            window.announce(i, label)
            ok = run_step(label, cmd, log, window, cancel)
            if not ok:
                break
    window.finish()
    return ok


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
