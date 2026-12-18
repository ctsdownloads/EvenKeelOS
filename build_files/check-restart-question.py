#!/usr/bin/python3 -I
"""Build check: the window before an automatic restart gives each answer the startup check expects."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LIB = sys.argv[1] if sys.argv[1:] else "/usr/lib/evenkeel-os"
os.environ["WAYLAND_DISPLAY"] = "wayland-0"     # a desktop, so the window is shown (to the made-up zenity)
sys.path.insert(0, LIB)
import evenkeel_os_health as health  # noqa: E402
import evenkeel_os_trial as trial  # noqa: E402
import evenkeel_os_paths as paths  # noqa: E402
import evenkeel_os_tool_notes as notes  # noqa: E402
import evenkeel_os_tool_tests as rollback_tests  # noqa: E402

PASSWORD_WAIT_MIN = 60
EXPECTED_COUNTDOWN = 120


def die(msg):
    sys.exit(f"ERROR: restart question: {msg}")


if trial.COUNTDOWN != EXPECTED_COUNTDOWN:
    die(f"the countdown is {trial.COUNTDOWN} seconds, not {EXPECTED_COUNTDOWN}")
real_run = subprocess.run
notes.RESTART_QUESTION = Path(tempfile.mkdtemp(), "restart-question")


class Fake:
    """zenity answers in turn (exit codes) and pkexec's exit codes; what each window was given."""

    def __init__(self, answers, passwords=()):
        self.answers = list(answers)
        self.passwords = list(passwords)
        self.windows = []
        self.asked = 0

    def zenity(self, *args, title=None, **_kw):
        self.windows.append(dict(a[2:].split("=", 1) for a in args if "=" in a) | {"title": title})
        if not self.answers:
            die(f"the window opened again after the last answer: {self.windows[-1]}")
        return subprocess.CompletedProcess(args, self.answers.pop(0), "", "")

    def fake_subprocess_run(self, cmd, *args, **kw):
        if cmd[0] == "pkexec":
            if cmd[1:] != [paths.ADMIN_PROGRAM, "keep-update"]:
                die(f"Keep runs {cmd}")
            self.asked += 1
            if not PASSWORD_WAIT_MIN <= kw.get("timeout", 0) <= EXPECTED_COUNTDOWN:
                die(f"the password window gets {kw.get('timeout')} seconds")
            rc = self.passwords.pop(0)
            if rc == "slow":
                raise subprocess.TimeoutExpired(cmd, kw["timeout"])
            return subprocess.CompletedProcess(cmd, rc)
        return real_run(cmd, *args, **kw)


def ask(kind, start, answers, passwords=(), names=("Sound (snd_hda_intel)",)):
    f = Fake(answers, passwords)
    notes.ui.zenity = f.zenity
    notes.subprocess.run = f.fake_subprocess_run
    notes.notify = lambda text: None
    notes.RESTART_QUESTION.write_text("".join(f"{n}\n" for n in ("b00t", *names)))
    try:
        rc = notes.restart_question(kind, start)
    finally:
        notes.subprocess.run = real_run
    if f.answers or f.passwords:
        die(f"{kind} {start}: answers left over {f.answers} {f.passwords}")
    return rc, f


if set(rollback_tests.AFTER_LOGIN_TESTS) != set(health.TRIAL_TESTS):
    die(f"Wheelhouse's after-login tests {rollback_tests.AFTER_LOGIN_TESTS} aren't the trial's {health.TRIAL_TESTS}")
# Every after-login test: its own name, what broke, Restart now or Not yet, no countdown but for Graphics.
for kind, name, _about in rollback_tests.ROLLBACK_TESTS:
    if kind not in rollback_tests.AFTER_LOGIN_TESTS:
        if ask(kind, "first", [])[0] != 1:
            die(f"{kind} breaks the start before the desktop, but has a window")
        continue
    for start in ("first", "last"):
        rc, f = ask(kind, start, [0])
        w = f.windows[0]
        if rc != 0 or (w["ok-label"], w["cancel-label"]) != ("Restart now", "Not yet"):
            die(f"{kind} {start}: exit {rc}, buttons {w['ok-label']!r} {w['cancel-label']!r}")
        if not w["text"].startswith(f"{name}: the test is working.") or "• Sound (snd_hda_intel)" not in w["text"]:
            die(f"{kind} {start}: the window doesn't name the test or what broke: {w['text']!r}")
        if ("timeout" in w) != (kind == "graphics"):
            die(f"{kind} {start}: countdown {w.get('timeout')!r}")
        if ("back on this version, and the test copy is removed" in w["text"]) != (start == "last"):
            die(f"{kind} {start}: the window says the wrong next step")
# Not yet holds the restart: no countdown after it, even for Graphics; Esc opens the window again.
for kind in ("sound", "graphics"):
    answers = [4, 9, 4, 0]
    rc, f = ask(kind, "first", answers)
    if rc != 0 or len(f.windows) != len(answers) or any("timeout" in w for w in f.windows[1:]):
        die(f"{kind}: Not yet, Esc, Not yet, Restart now gave exit {rc}, windows {f.windows}")
    if not all(w["text"].startswith("Restart now is waiting") for w in f.windows[1:]):
        die(f"{kind}: after Not yet the window doesn't say Restart now is waiting")
    if f.windows[1]["text"].count("Restart now is waiting") != 1 or f.windows[3]["text"] != f.windows[1]["text"]:
        die(f"{kind}: Not yet twice says Restart now is waiting twice")
# Real problems: Restart now (or Go back now), Keep with the password, the countdown.
for kind, other in (("update", "Keep this update"), ("boot-options", "Keep these options")):
    for start, ok in (("first", "Restart now"), ("last", "Go back now")):
        rc, f = ask(kind, start, [0])
        w = f.windows[0]
        if rc != 0 or (w["ok-label"], w["cancel-label"]) != (ok, other) \
                or not 0 < int(w["timeout"]) <= EXPECTED_COUNTDOWN:
            die(f"{kind} {start}: exit {rc}, buttons {w['ok-label']!r} {w['cancel-label']!r}, "
                f"timeout {w.get('timeout')}")
        if "• Sound (snd_hda_intel)" not in w["text"] or "No answer in 2 minutes" not in w["text"]:
            die(f"{kind} {start}: the window doesn't list what broke or the countdown: {w['text']!r}")
    rc, f = ask(kind, "first", [5])
    if rc != 0:
        die(f"{kind}: no answer in time gave exit {rc}, not a restart")
    passwords = [126, 0]
    rc, f = ask(kind, "last", [4, 4], passwords=passwords)
    if rc != trial.KEEP_ANSWER or f.asked != len(passwords) \
            or not 0 < int(f.windows[1]["timeout"]) <= int(f.windows[0]["timeout"]):
        die(f"{kind}: Keep, password refused, Keep, password given gave exit {rc} ({f.asked} password asks)")
    rc, f = ask(kind, "first", [4, 0], passwords=[127])
    if rc != 0:
        die(f"{kind}: Keep without the password, then Restart now, gave exit {rc}")
    rc, f = ask(kind, "first", [4], passwords=["slow"])
    if rc != 0:
        die(f"{kind}: the password window left open past the countdown gave exit {rc}, not a restart")
# Any other way the window ends counts as no window: the startup check restarts as before.
for answers, what in (([9, 9, 9], "closing at once three times"), ([1], "no screen to open on"),
                      ([255], "zenity failing")):
    if ask("update", "first", answers)[0] != 1:
        die(f"{what} isn't taken as a window that can't show")
if ask("no-such-kind", "first", [])[0] != 1:
    die("an unknown kind gets a window")
many = [f"Thing {i}" for i in range(20)]
w = ask("update", "first", [0], names=many)[1].windows[0]
if "Thing 11" not in w["text"] or "Thing 12" in w["text"] or "and 8 more" not in w["text"]:
    die("a long list of what broke isn't cut to 12 and a count")
print("Restart question: every after-login test and real problem gives its answer; Not yet holds, Keep asks for "
      "the password, no answer in 2 minutes restarts")
