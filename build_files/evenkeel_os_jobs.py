"""The jobs evenkeel-os-tools runs: each one's name and one line about it, for its own list and Wheelhouse's rows."""
import os
from pathlib import Path

from evenkeel_os_ui import N_

STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "evenkeel-os"
SETUP_DONE = STATE / "setup-done"       # the setup checklist got to its end, so Home stops offering it
SLEEP_OFFER_OFF = STATE / "sleep-test-off"   # "Don't ask again" clicked in the sleep test offered after an update
GUIDE_HIDDEN = STATE / "guide-hidden"     # "Don't show this again" ticked in New to EvenKeelOS?


def remember(path, text=""):
    """Save a mark or note for this user in the state folder, making the folder the first time."""
    STATE.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def setup_done():
    remember(SETUP_DONE)

JOBS = {
    "firmware": (N_("Update firmware"), N_("Updates for the computer's own parts, like the BIOS")),
    "disk-unlock": (N_("Unlock disk automatically"),
                    N_("Skip the disk password at startup. Uses the computer's security chip.")),
    "free-space": (N_("Free up disk space"), N_("Remove things the computer no longer needs")),
    "bios": (N_("Restart into BIOS settings"), N_("Open the computer's own settings screen")),
    "updates": (N_("Automatic updates"), N_("Turn them on or off")),
    "undo-update": (N_("Undo the last update"), N_("Go back to the version from before the last update")),
    "test-sleep": (N_("Test sleep"), N_("Sleep for 20 seconds, then check that everything still works")),
    "problem-details": (N_("Save problem details"), N_("A file of recent errors to email to your helper")),
    "setup": (N_("Setup checklist"), N_("Media codecs, disk unlock, getting apps and Webcam Control, one at a time")),
    "layout": (N_("Desktop layout"), N_("Standard top bar, or Windows-style bottom bar and start menu")),
    "vpn": (N_("Get a VPN"), N_("Mullvad, Proton, IVPN or NordVPN, kept up to date")),
    "test-rollback": (N_("Test automatic rollback"),
                      N_("Check that the computer goes back by itself when a new version won't start, and puts back "
                         "deleted settings")),
    "test-messages": (N_("Test warning messages"),
                      N_("See the warnings for full firmware storage, a full startup partition and disk unlock")),
}
