"""Screen errors in the log that weren't there at the last good start: a login shows the screen works all the same."""
import time

import evenkeel_os_crashes as failures
import evenkeel_os_health as health

# "<the version's name> <time>", then an error a line; for the note at login
NOTE = "/var/lib/evenkeel-os/screen-errors"
NEW_SESSION = "8d45620c1a4348dbb17410da57c60c66"
LOGIN_SETTINGS = "/etc/gdm/custom.conf"


def new_since_last_good(found):
    """What was found that the last good start was checked for and didn't have, in words; none without a saved list."""
    record = health.load()
    if record is None or record.get("machine") != health.machine():
        return []
    return [failures.in_words(kind, line) for kind, line in failures.new_since(record, found).items()]


def new_errors():
    return new_since_last_good(health.screen_errors())


def logs_in_by_itself():
    """Whether the login screen logs someone in without a person there, which says nothing about the screen."""
    settings = [line.replace(" ", "").lower() for line in health.read(LOGIN_SETTINGS).splitlines()]
    return "automaticloginenable=true" in settings or "timedloginenable=true" in settings


def booted_version():
    """The running version's name, or "" when it can't be read."""
    return next((health.version_name(d) for d in health.deployments() or [] if d.get("booted")), "")


def someone_logged_in():
    """Whether anyone logged in since this start, at the screen or over the network (logind's "new session" record)."""
    return bool(health.command_output(["journalctl", "-b", "-q", "-o", "cat", "--no-pager", f"MESSAGE_ID={NEW_SESSION}",
                                       "CLASS=user"], 60)[1].strip())


def save_note(errors):
    """Leave the running version's new screen errors for a note at login."""
    health.write(NOTE, f"{booted_version()} {int(time.time())}\n" + "".join(f"{line}\n" for line in errors))


def read_note():
    """(when it was found, the errors) for the version running now, or None."""
    first, *errors = health.read(NOTE).splitlines() or [""]
    version, _space, stamp = first.partition(" ")
    if not errors or not stamp.isdigit() or version != booted_version():
        return None
    return stamp, errors
