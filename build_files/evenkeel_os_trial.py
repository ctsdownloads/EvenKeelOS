"""The trial start: a new version greenboot tries, asking before it restarts a failed one, and evenkeel-os-health."""
import subprocess
import sys
import time

import evenkeel_os_crashes as failures
import evenkeel_os_health as health
import evenkeel_os_screen as screen
from evenkeel_os_paths import TOOLS_PROGRAM

# While a failed trial asks the person on the screen first; the admin helper's keep-update answers with KEEP.
QUESTION = "/run/evenkeel-os/restart-question"
KEEP = "/run/evenkeel-os/restart-keep"
COUNTDOWN = 120                         # seconds a real problem waits for an answer (evenkeel-os-tools too)
KEEP_ANSWER = 3
SCREEN_LOOKS = 20                       # 5 seconds apart, after those: 2 minutes in all
LOGIN_LOOKS = 60                        # 5 seconds apart: 5 minutes
GRAPHICS_LOOKS = 4                      # 5 seconds apart, once the login screen runs

USAGE = ("Usage: evenkeel-os-health trial | graphics | sleep-offer | sleep-follow-up | record [--now] |\n"
         "                          compare [--no-wait] [--record=FILE]")
COMPARE_OPTIONS = 2     # --no-wait and --record=FILE


def grubenv():
    """The boot menu's saved settings, as name=value words."""
    return health.command_output(["grub2-editenv", "/boot/grub2/grubenv", "list"])[1].split()


def on_trial():
    """A new version greenboot is trying (named in the boot menu's settings), not a fallback to the previous one."""
    env = grubenv()
    return any(v.startswith("greenboot_next_deployment_id=") for v in env) and "boot_counter=-1" not in env


def last_start():
    """Whether greenboot goes back after this failure (its retries are used up) instead of trying again."""
    for v in grubenv():
        if v.startswith("boot_counter="):
            try:
                return int(v.split("=", 1)[1]) <= 0
            except ValueError:
                return False
    return False


# Switched on from /usr (the image build), so deleting /etc can't switch it off; systemctl is-enabled only reads /etc.
GREENBOOT_ON = "/usr/lib/systemd/system/multi-user.target.wants/greenboot-healthcheck.service"


def test_refusal():
    """Why a rollback or settings test can't start now: (exit code, reason, []), or (0, "", the system versions)."""
    masked = (health.command_output(["systemctl", "is-enabled", "greenboot-healthcheck.service"])[1].strip()
              .startswith("masked"))
    if not health.host_path(GREENBOOT_ON).exists() or masked:
        return 4, "Automatic rollback is not turned on in this version, or it was switched off (masked).", []
    if "boot_counter" not in health.read("/boot/grub2/grub.cfg"):
        return 4, "The boot menu has no rollback counter: this computer was installed before automatic rollback.", []
    if health.running_test() is not None:
        return 6, "This start is a test copy; take its test marker off first.", []
    ds = health.deployments()
    if ds is None:
        return 1, "The system versions couldn't be read.", []
    if any(d.get("staged") for d in ds):
        return 5, "An update is waiting for a restart.", []
    return 0, "", ds


def trial_kind():
    """The test this start runs, "boot-options" for the same system with other boot options, or "update"."""
    test = health.running_test()
    if test:
        return test
    # As 90-evenkeel-os-rolled-back.sh tells them apart: the running version and the other one on disk.
    return "boot-options" if health.same_system(60) else "update"


def desktop_user():
    """(name, user ID, Wayland display) of the person on the screen now, or None."""
    rc, sid = health.command_output(["loginctl", "show-seat", "seat0", "--property=ActiveSession", "--value"])
    if rc != 0 or not sid.strip():
        return None
    rc, out = health.command_output(["loginctl", "show-session", sid.strip(), "--property=Name", "--property=User",
                                     "--property=Type", "--property=Class", "--property=State"])
    p = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if rc != 0 or (p.get("Class"), p.get("Type"), p.get("State")) != ("user", "wayland", "active"):
        return None
    if not p.get("Name") or not p.get("User", "").isdigit():
        return None
    sockets = sorted(s.name for s in health.host_path(f"/run/user/{p['User']}").glob("wayland-*")
                     if not s.name.endswith(".lock"))
    return (p["Name"], p["User"], sockets[0]) if sockets else None


def question(cmd, name, cap, unit="evenkeel-os-restart-question.service"):
    """Window exit code (0 restart or test, 3 keep); 1 if it can't start, on logout, or after cap seconds."""
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return 1
    end = None if cap is None else time.monotonic() + cap
    while p.poll() is None:
        time.sleep(5)
        if p.poll() is None and (desktop_user() is None or (end and time.monotonic() > end)):
            p.kill()
            p.wait()
            health.command_output(["systemctl", f"--machine={name}@.host", "--user", "stop", unit])
            return 1
    return p.returncode


def ask_first():
    """Before greenboot restarts a failed trial, the person on the screen answers; 0 keeps this version running."""
    try:
        who = desktop_user()
        if who is None:
            print("Nobody is on the screen to ask, so it restarts now.")
            return 1
        name, _uid, display = who
        kind = trial_kind()
        start = "last" if last_start() else "first"
        bid = health.read("/proc/sys/kernel/random/boot_id").strip()
        health.host_path(KEEP).unlink(missing_ok=True)
        # The boot ID, then what broke, for the window (evenkeel_os_tool_notes.py reads it) and the admin helper.
        health.write(QUESTION, "".join(f"{line}\n" for line in [bid, *health.read(health.LOST).splitlines()[1:]]))
        # In the person's own session, so the password window works; a time limit backs up a real problem's countdown.
        cmd = ["systemd-run", f"--machine={name}@.host", "--user", "--wait", "--quiet", "--collect",
               "--unit=evenkeel-os-restart-question", f"--setenv=WAYLAND_DISPLAY={display}"]
        if kind not in health.TRIAL_TESTS:
            cmd.append(f"--property=RuntimeMaxSec={COUNTDOWN + 120}")
        cmd += [TOOLS_PROGRAM, "restart-question", kind, start]
        print(f"Asking {name} on the screen before restarting ({kind}, {start} bad start).")
        rc = question(cmd, name, None if kind in health.TRIAL_TESTS else COUNTDOWN + 180)
        k = health.host_path(KEEP)
        kept = rc == KEEP_ANSWER and k.is_file() and k.stat().st_uid == 0 and k.read_text().strip() == bid
    except Exception as e:     # noqa: BLE001  # a mistake here must never stop a restart
        print(f"Asking first failed ({e!r}), so it restarts now.")
        return 1
    finally:
        health.host_path(QUESTION).unlink(missing_ok=True)
        health.host_path(KEEP).unlink(missing_ok=True)
    if kept:
        health.host_path(health.LOST).unlink(missing_ok=True)
        print("Keep was picked, with the administrator password, so this start passes.")
        return 0
    print("Restart now was picked, or no answer came, so it restarts now.")
    return 1


def trial():
    """Whether a new version on trial lost something that worked at the last good start."""
    if not on_trial():
        print("This start isn't a new version on trial, so there's nothing to compare.")
        return 0
    return judge(health.broken_now()) or never_by_mistake(note_screen_errors)


def never_by_mistake(check):
    """The check's answer, or 0 when the check itself goes wrong: only a real problem may undo an update."""
    try:
        return check()
    except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:
        print(f"The screen check itself failed ({e!r}), so it doesn't count against this start.")
        return 0


def note_screen_errors():
    """Leave a note at login about new screen errors: someone logged in, so the update stayed."""
    errors = screen.new_errors()
    if errors and screen.someone_logged_in() and trial_kind() != "boot-options":
        screen.save_note(errors)
    return 0


def judge(gone):
    """0 when nothing broke; else note it and ask whoever is on the screen before the restart."""
    if not gone:
        return 0
    try:
        health.write(health.LOST, f"{int(time.time())}\n" + "".join(f"{name}\n" for name in gone))
    except OSError as e:
        print(f"What broke couldn't be noted: {e}")
    return ask_first()


def graphics_trial():
    """0 unless the graphics chip failed on this trial, or a new screen error came and nobody could log in."""
    if not on_trial():
        print("This start isn't a new version on trial, so there's nothing to compare.")
        return 0
    for _look in range(GRAPHICS_LOOKS):
        chip = {kind: line for kind, line in health.crashes().items() if kind in failures.GRAPHICS_FAILURES}
        if gone := screen.new_since_last_good(chip):
            return judge(gone)
        time.sleep(5)
    # Two minutes at most: later on, the login screen turns the monitor off, which can log the same errors.
    for _look in range(SCREEN_LOOKS):
        if errors := screen.new_errors():
            return wait_for_login(errors)
        if screen.someone_logged_in():
            break
        time.sleep(5)
    return 0


def wait_for_login(errors):
    """A login shows the screen works, so the update stays; with none in 5 minutes the screen counts as black."""
    print("The log has new screen errors, so this waits for a login: " + "; ".join(errors))
    by_itself = screen.logs_in_by_itself()
    for _look in range(LOGIN_LOOKS):
        if by_itself and desktop_user() is not None:
            return judge(errors)
        if not by_itself and screen.someone_logged_in():
            return 0
        time.sleep(5)
    return judge(errors)


def main(argv):
    match argv[1:]:
        case ["trial"]:
            return trial()
        case ["graphics"]:
            return never_by_mistake(graphics_trial)
        case ["record"] | ["record", "--now"]:
            print(f"Saved {health.record(0 if '--now' in argv else 240)} things that work.")
            return 0
        case ["compare", *args] if len(args) <= COMPARE_OPTIONS and all(
                a == "--no-wait" or a.startswith("--record=") for a in args):
            wait = 0 if "--no-wait" in args else None
            path = next((a.split("=", 1)[1] for a in args if a.startswith("--record=")), health.RECORD)
            return 1 if health.broken_now(wait, path) else 0
        case _:
            print(USAGE)
            return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
