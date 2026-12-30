"""The kernel log's crashes and graphics chip failures: what counts, and what each is called."""
import re
from types import MappingProxyType

from evenkeel_os_ui import N_

# Only the system core's own crashes count: not an app's fault (traps: ...) or firmware restarts.
CRASHES = {"kernel-bug": re.compile(r"\bBUG: |kernel BUG at "), "oops": re.compile(r"\bOops: "),
           "gpf": re.compile(r"^(?!traps: ).*general protection fault")}
OLD_KINDS = tuple(CRASHES)              # what lists saved before the graphics kinds looked for
# A graphics chip that didn't start, or that restarting didn't bring back (check-graphics-messages.py checks the words).
GRAPHICS_FAILURES = {
    "graphics-start": re.compile(r"Fatal error during GPU init|Failed to initialize GPU, declaring it wedged"),
    "graphics-hang": re.compile(r"GPU Recovery Failed: -\d|GPU reset end with ret = -\d|"
                                r"re-initialize GPU.*declaring it wedged|has declared device .* as wedged")}
CRASHES |= GRAPHICS_FAILURES
# Signs of a black screen, but a working one can log them too, so after a login they never undo an update.
SCREEN_ERRORS = {
    "screen-firmware": re.compile(r"(amdgpu|i915|xe|nouveau).*Direct firmware load for .* failed"),
    "screen-link": re.compile(r"enabling link \d+ failed"),
    "screen-stuck": re.compile(r"flip_done timed out|commit wait timed out"),
    "screen-lost": re.compile(r"amdgpu.*device lost from bus"),
    "screen-draw": re.compile(r"Failed to post KMS update|Failed to lock front buffer")}
CRASH_NAMES = {"kernel-bug": N_("The system core reported a bug"),
               "oops": N_("The system core crashed (an oops)"),
               "gpf": N_("The system core crashed (a protection fault)"),
               "graphics-start": N_("The graphics chip didn't start"),
               "graphics-hang": N_("The graphics chip stopped answering"),
               "screen-firmware": N_("The graphics chip's software didn't load"),
               "screen-link": N_("The connection to the screen failed"),
               "screen-stuck": N_("The screen stopped updating"),
               "screen-lost": N_("The graphics chip dropped out"),
               "screen-draw": N_("The desktop couldn't draw on the screen")}


def kinds(log, patterns=MappingProxyType(CRASHES)):
    """The first line of each kind of crash (or screen error) in a log."""
    found = {}
    for line in log.splitlines():
        for kind, pattern in patterns.items():
            if kind not in found and pattern.search(line):
                found[kind] = line.strip()[:160]
    return found


def new_since(record, now):
    """Of the kinds found now, those the last good start was checked for and didn't have."""
    checked, seen = record.get("crash_kinds", OLD_KINDS), record.get("crashes", {})
    return {kind: line for kind, line in now.items() if kind in checked and kind not in seen}


def in_words(kind, line):
    return f"{CRASH_NAMES[kind]}: {line}"
