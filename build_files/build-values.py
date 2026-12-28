#!/usr/bin/python3 -I
"""What the build reads from EvenKeelOS's own modules, one value a line: build-values.py <name of the value>."""
import sys

sys.path.insert(0, "/usr/lib/evenkeel-os")
import evenkeel_os_health as health  # noqa: E402
from evenkeel_os_packages import artcraft  # noqa: E402
from evenkeel_os_ui import load_program  # noqa: E402

ARGUMENTS = 2      # the program and the value
VALUES = {
    "artcraft-fingerprint": lambda: [artcraft.FINGERPRINT],      # the ArtCraft release key the apps must be signed by
    "test-services": lambda: list(health.TEST_SERVICES),         # the services "A system service fails" may break
    "fingerprint-readers": lambda: [str(len(health.fprint_ids()))],  # how many readers the trial check knows
    "update-worked": lambda: [load_program("/usr/libexec/evenkeel-os-updates-stuck", "stuck").WORKED],  # uupd's words
    "updaters": lambda: list(load_program("/usr/libexec/evenkeel-os-update-history", "note").UNITS),  # their services
}


def main(arguments):
    if len(arguments) != ARGUMENTS or arguments[1] not in VALUES:
        return f"usage: build-values.py {' | '.join(VALUES)}"
    print(*VALUES[arguments[1]](), sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
