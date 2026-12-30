#!/usr/bin/python3 -I
"""Build check: the graphics drivers and GNOME still log the failures the trial check looks for, in these words."""
import lzma
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[2] if sys.argv[2:] else "/usr/lib/evenkeel-os")
import evenkeel_os_crashes as failures  # noqa: E402

# Each driver's words as its code has them (%d and %s filled in when logged), and what a filled-in line looks like.
MESSAGES = {
    "amdgpu": {"Fatal error during GPU init": "Fatal error during GPU init",
               "GPU Recovery Failed: %d": "GPU Recovery Failed: -110",
               "GPU reset end with ret = %d": "GPU reset end with ret = -110",
               "enabling link %u failed: %d": "amdgpu 0000:c1:00.0: [drm] enabling link 0 failed: 15",
               "device lost from bus!": "amdgpu 0000:c1:00.0: amdgpu: device lost from bus!"},
    "i915": {"Failed to initialize GPU, declaring it wedged!": "GT0: Failed to initialize GPU, declaring it wedged!",
             "Failed to re-initialize GPU[%u], declaring it wedged!":
                 "Failed to re-initialize GPU[1], declaring it wedged!"},
    "xe": {"has declared device %s as wedged.": "CRITICAL: Xe has declared device 0000:00:02.0 as wedged."}}


# GNOME's part that draws the screen; the kernel's own messages are checked when the live USB is built.
MUTTER = {"Failed to post KMS update: %s": "Failed to post KMS update: Invalid argument",
          "Failed to lock front buffer on %s: %s": "Failed to lock front buffer on /dev/dri/card1: No space"}
PATTERNS = [*failures.GRAPHICS_FAILURES.values(), *failures.SCREEN_ERRORS.values()]


def unmatched(name, code, messages):
    """The messages a program no longer holds, and the lines the trial check wouldn't notice."""
    return ([f"{name} doesn't say {words!r} any more" for words in messages if words.encode() not in code] +
            [f"the trial check doesn't notice {line!r}" for line in messages.values()
             if not any(p.search(line) for p in PATTERNS)])


def problems(modules, libraries):
    """What no longer matches, for the drivers in a kernel's module folder and GNOME's library."""
    mutter = sorted(libraries.glob("libmutter-*.so.0"))
    found = unmatched("GNOME", mutter[0].read_bytes(), MUTTER) if mutter else [f"libmutter isn't in {libraries}"]
    for driver, messages in MESSAGES.items():
        files = sorted(modules.rglob(f"{driver}.ko.xz"))
        if not files:
            found.append(f"the {driver} driver isn't in {modules}")
            continue
        found += unmatched(driver, lzma.decompress(files[0].read_bytes()), messages)
    return found


def main(arguments):
    found = problems(Path(arguments[0]), Path(arguments[2]))
    if found:
        sys.exit("ERROR: graphics failures: " + "; ".join(found))
    print(f"Graphics failures: {', '.join(MESSAGES)} and GNOME still log every message the trial check looks for.")


if __name__ == "__main__":
    main(sys.argv[1:])
