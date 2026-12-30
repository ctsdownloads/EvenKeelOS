"""The sleep test after an update: offered at a login, and the version before it comes back when sleep is broken."""
import json
import os
import signal
import subprocess
import sys
import time

import evenkeel_os_crashes as failures
import evenkeel_os_health as health
import evenkeel_os_trial as trial
from evenkeel_os_paths import SAFE_PROGRAM, TOOLS_PROGRAM
from evenkeel_os_ui import N_

SLEEP_TEST = "/usr/libexec/evenkeel-os-sleep-test"    # one 20-second sleep, woken by the clock
STATE = "/var/lib/evenkeel-os/sleep-test"             # a test under way, or a way back not finished; JSON
ASKED = "/var/lib/evenkeel-os/sleep-test-asked"       # the system version last asked about
KNOWN = "/var/lib/evenkeel-os/sleep-known"             # what someone kept broken, until a test shows it works; JSON
NOTE = "/var/lib/evenkeel-os/rolled-back"             # the login note, as 90-evenkeel-os-rolled-back.sh leaves it
WHY = "/var/lib/evenkeel-os/rolled-back-why"
TESTING, WENT_BACK = "testing", "went-back"
RAN, NO_THANKS = 0, 5                                 # the offer window's answers; anything else is no answer
SEE_TIME = 600                                        # seconds someone gets to see a window after the wake
LOGIN_CHECK = 30                                      # seconds between looks for someone on the screen
GO_BACK_TRIES = 5                                     # 20 seconds apart: another update job may be at work
WAKE_WAIT = 60                                        # seconds what worked gets to come back after the wake
FAILED = N_("Sleep: the computer didn't sleep and wake up by itself")
FROZE = N_("Sleep: the computer didn't come back after the sleep test")
# What sleep depends on: the test is offered only after an update that changed one of these.
PACKAGES = ("kernel-core", "systemd", "linux-firmware", "amd-gpu-firmware", "intel-gpu-firmware",
            "nvidia-gpu-firmware", "amd-ucode-firmware", "microcode_ctl")


def versions():
    """(the running version, the one before it that Undo goes back to); None for one that isn't there."""
    ds = health.deployments() or []
    booted = next((d for d in ds if d.get("booted")), None)
    return booted, next((d for d in ds if not d.get("booted") and not d.get("staged")), None)


def parts(deployment):
    """The versions of what sleep depends on in a system version, or None when they can't be read."""
    r = health.command_output(["rpm", "-q", f"--dbpath={health.version_folder(deployment)}/usr/share/rpm",
                               "--qf=%{NAME} %{VERSION}-%{RELEASE}\\n", *PACKAGES], 60)
    lines = sorted(line for line in r[1].splitlines() if line.startswith(PACKAGES))
    return lines or None


def worth_testing(booted, before):
    """Whether this is a newer version than the one before it, with a change in what sleep depends on."""
    if booted["checksum"] == before["checksum"] or booted.get("timestamp", 0) < before.get("timestamp", 0):
        return False
    new, old = parts(booted), parts(before)
    return bool(new and old) and new != old


def missing_after(before, wait):
    """Names of things in before (from gather) still missing or failed after waiting up to wait seconds."""
    end = time.monotonic() + wait
    while True:
        now, failed = health.gather(), health.failed_services()
        gone = [item["name"] for key, item in before.items()
                if (key.split(":", 1)[1] in failed if key.startswith("service:") else key not in now)]
        if not gone or time.monotonic() >= end:
            return gone
        time.sleep(5)


def test_sleep_once():
    """One 20-second sleep: the names of what stopped working, none when all is well."""
    before, crashes = health.gather(), health.crashes()
    slept = subprocess.run([SLEEP_TEST], check=False).returncode == 0
    gone = ([] if slept else [FAILED]) + missing_after(before, WAKE_WAIT)
    return gone + [failures.in_words(kind, line) for kind, line in health.crashes().items()
                   if kind not in crashes]


def save_state(**state):
    """On the disk before the computer sleeps, as a crash loses what isn't written yet."""
    health.write(STATE, json.dumps(state) + "\n")
    os.sync()


def forget():
    health.host_path(STATE).unlink(missing_ok=True)


def forget_when_stopped(_signal, _frame):
    """A restart or shutdown during the test isn't a freeze: a frozen computer never gets here."""
    forget()
    sys.exit(0)


def known():
    """What was already broken after a sleep when someone chose to keep the update."""
    try:
        return set(json.loads(health.read(KNOWN)))
    except (ValueError, TypeError):
        return set()


def set_previous(tries):
    """Make the version before this one start next; False when that can't be done now."""
    for attempt in range(tries):
        if attempt:
            time.sleep(20)
        ds = health.deployments()
        if not ds:
            continue
        waiting = any(d.get("staged") for d in ds)
        kept = [d for d in ds if not d.get("staged")]
        if kept and not kept[0].get("booted"):               # it's already next, after an Undo
            return not waiting
        if waiting:                                          # an update waiting would start instead
            health.command_output(["rpm-ostree", "cleanup", "-p"], 300)
        if health.command_output(["rpm-ostree", "rollback"], 300)[0] == 0:
            return True
    return False


def go_back(kind, name, broke, tries):
    """Restart into the version before; what to tell when it can't, or None."""
    if not set_previous(tries):
        print("Going back didn't work, so this version stays.")
        return "stays"
    save_state(step=WENT_BACK, name=name, kind=kind, broke=broke)
    print("Going back to the version before, because of: " + "; ".join(broke))
    return "restart" if subprocess.run(["systemctl", "reboot"], check=False).returncode else None


def show(*words, cap=None):
    """One of the sleep windows, for whoever is on the screen: its answer; 1 with nobody there, or after cap."""
    who = trial.desktop_user()
    if who is None:
        return 1
    name, _uid, display = who
    unit = "evenkeel-os-sleep-window"
    cmd = ["systemd-run", f"--machine={name}@.host", "--user", "--wait", "--quiet", "--collect", f"--unit={unit}",
           "--expand-environment=no", f"--setenv=WAYLAND_DISPLAY={display}", TOOLS_PROGRAM, *words]
    return trial.question(cmd, name, cap, f"{unit}.service")


def show_after_wake(*words):
    """A window someone gets SEE_TIME to see: its answer, or 1. The screen or the whole desktop may be gone."""
    end = time.monotonic() + SEE_TIME
    while (left := end - time.monotonic()) > 0:
        if (answer := show(*words, cap=left)) in (RAN, NO_THANKS):
            return answer
        time.sleep(5)
    return 1


def ask_someone(*words):
    """Ask whoever is on the screen, now or at the next login, until there's an answer: True for the yes button."""
    while (answer := show(*words)) not in (RAN, NO_THANKS):
        time.sleep(LOGIN_CHECK)
    return answer == RAN


def offer():
    """After the first good start of a new version: offer the sleep test, and go back if sleep broke."""
    booted, before = versions()
    kind = "sleep" if health.running_test() == "sleep" else "update"
    if booted is None or before is None or not health.sleep_testable():
        print("There's no version to go back to, or sleep can't be tested here, so the test isn't offered.")
        return 0
    name = health.version_name(booted)
    if kind == "update" and (health.read(ASKED).strip() == name or not worth_testing(booted, before)):
        print("Nothing sleep depends on is new, so the test isn't offered.")
        return 0
    if not ask_someone("sleep-offer", kind):
        health.write(ASKED, name + "\n")
        return end_test(name) if kind == "sleep" else 0
    new, answer = tested(name, kind)
    if new and answer not in (RAN, NO_THANKS):
        answer = RAN if ask_someone("sleep-broken", *new) else NO_THANKS
    if new and answer == RAN:
        if problem := go_back(kind, name, new, GO_BACK_TRIES):
            show("sleep-told", problem)
        return 0
    if not new and answer != RAN:        # nobody saw that it worked, so it's offered again at the next start
        return 0
    health.write(ASKED, name + "\n")
    health.write(KNOWN, json.dumps(sorted(known() | set(new))) + "\n")
    return 0


def tested(name, kind):
    """Sleep once: (what is newly broken, the answer in the window about it)."""
    # The note stays until that window is seen: turning off a frozen or black computer goes back at the next start.
    signal.signal(signal.SIGTERM, forget_when_stopped)
    save_state(step=TESTING, name=name, kind=kind, broke=[FROZE])
    broke = set(test_sleep_once())
    same = broke & known()
    health.write(KNOWN, json.dumps(sorted(same)) + "\n")       # what works again counts again
    new = sorted(broke - same)
    answer = show_after_wake(*(["sleep-broken", *new] if new else ["sleep-told", "same" if same else "fine"]))
    forget()
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    return new, answer


def end_test(name):
    """No thanks on the rollback test's copy: the next restart is back on the real version, with the copy removed."""
    if not set_previous(GO_BACK_TRIES):
        return 1
    save_state(step=WENT_BACK, name=name, kind="sleep", broke=[])
    return 0


def leave_note(kind, broke):
    """The login note says why; after an update, automatic updates pause so it doesn't come straight back."""
    now = int(time.time())
    if kind == "sleep":
        health.command_output(["rpm-ostree", "cleanup", "-r"], 300)
    if not broke:                    # the rollback test, ended before it ran
        return
    health.write(WHY, f"{now}\n" + "".join(f"{b}\n" for b in broke))
    if kind == "sleep":
        health.write(NOTE, f"test {now}\n")
        return
    if health.command_output(["systemctl", "is-enabled", "uupd.timer"])[0] == 0:
        health.command_output([SAFE_PROGRAM, "updates", "pause"])
    health.write(NOTE, f"update {now}\n")


def follow_up():
    """At each start: go back when the last sleep test never came back, or finish a way back."""
    try:
        state = json.loads(health.read(STATE))
        step, name, kind, broke = (state[key] for key in ("step", "name", "kind", "broke"))
    except (ValueError, KeyError, TypeError):
        forget()
        return 0
    booted, before = versions()
    if booted is None:                   # can't be read now: the next start looks again
        return 0
    here = health.version_name(booted) == name
    if step == TESTING and here and before is not None:
        forget()                         # one try: a start is never held up twice, and the offer comes again at login
        go_back(kind, name, broke, 1)
        return 0
    if step == WENT_BACK and not here:
        leave_note(kind, broke)
    forget()
    return 0
