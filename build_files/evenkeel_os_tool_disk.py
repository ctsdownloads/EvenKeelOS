"""Unlock the disk automatically (TPM), free up disk space, and restart into the BIOS settings."""
import os
import shutil
from pathlib import Path

import evenkeel_os_health as health
import evenkeel_os_tool_common as common
import evenkeel_os_ui as ui
from evenkeel_os_paths import SAFE_PROGRAM
from evenkeel_os_ui import N_, _, ask, free_mb, human, offer_restart, say

UNLOCK_FAILED = N_("Automatic disk unlock didn't work at this start, so the disk password was asked. That happens "
                   "after a firmware security update, or a change to the Secure Boot settings in the BIOS.\n\nSet "
                   "it up again? It needs your disk password once.")


def disk_unlock(in_checklist=False):
    w = _("Unlock disk automatically")
    if not health.luks_uuids():
        say(_("Your disk isn't encrypted, so there's no disk password to skip. Nothing to do."), title=w)
        return 0
    if not health.has_tpm():
        say(_("This computer has no security chip (TPM) that can do this, so the disk password stays."), title=w)
        return 0
    if common.DISK_UNLOCK_ON.exists():
        return turn_off_disk_unlock(w)
    return turn_on_disk_unlock(in_checklist, w)


def turn_off_disk_unlock(w):
    if ask(_("Unlock disk automatically is on: the disk unlocks by itself when the computer starts.\n\n"
             "Turn off: you type the disk password at every start again."), ok=_("Turn off"),
           cancel=_("Keep it on"), title=w) != "ok":
        return 1
    pw = common.password(_("Type the disk password (the one you type when the computer starts):"))
    if not pw:
        return 1
    rc = common.run_with_progress(N_("Turning off automatic disk unlock."),
                                  ["pkexec", SAFE_PROGRAM, "disk-unlock", "off"], stdin=pw, title=w)
    return common.done_disk(rc, _("Unlock disk automatically is off. From your next start, the computer asks for the "
                                  "disk password again."), w)


def enroll_disk_unlock(progress, w):
    """Tie disk unlock to the security chip as it is now; the exit code, or None when no password was typed."""
    pw = common.password(_("Type the disk password (the one you type when the computer starts):"))
    if not pw:
        return None
    return common.run_with_progress(progress, ["pkexec", SAFE_PROGRAM, "disk-unlock", "on"], stdin=pw, title=w)


def turn_on_disk_unlock(in_checklist, w):
    if ask_to_turn_on_disk_unlock(w) != "ok":
        return 1
    rc = enroll_disk_unlock(N_("Turning on automatic disk unlock."), w)
    if rc is None:
        return 1
    if rc != 0:
        return common.done_disk(rc, "", w)
    text = _("It's on. From your next restart, the disk unlocks by itself.")
    if in_checklist:    # the checklist offers the restart at its end, so its last steps aren't lost
        say(text, title=w)
    else:
        offer_restart(text)
    return 0


def unlock_note():
    """At login: when automatic unlock is on but this start asked for the password, offer to set it up again."""
    if not common.DISK_UNLOCK_ON.exists() or Path(health.UNLOCK_SET_UP_NOW).exists() or not health.disk_unlock_failed():
        return 0
    w = _("Unlock disk automatically")
    if ask(_(UNLOCK_FAILED), ok=_("Set it up again"), cancel=_("Not now"), title=w) != "ok":
        return 1
    rc = enroll_disk_unlock(N_("Setting up automatic disk unlock again."), w)
    if rc is None:
        return 1
    return common.done_disk(rc, _("It's set up again. From your next restart, the disk unlocks by itself."), w)


def ask_to_turn_on_disk_unlock(w):
    if health.secure_boot_on() is False:
        return ask(_("Right now you type the disk password every time the computer starts.\n\nSecure Boot is off on "
                     "this computer, so this would be less safe: someone could change how the computer starts and "
                     "still get the disk unlocked.\n\nRecommended: Cancel, then turn Secure Boot on in the BIOS "
                     "settings first (Restart into BIOS settings, in Wheelhouse).\n\nOr Turn on anyway."),
                   ok=_("Turn on anyway"), title=w)
    return ask(_("Right now you type the disk password every time the computer starts.\n\nRecommended: Turn on. The "
                 "computer's security chip unlocks the disk for you. If the disk is ever taken out of this computer, "
                 "or its startup settings change, it asks for the password as before.\n\nNeeds the disk password "
                 "one last time, then a restart."), ok=_("Turn on"), title=w)


def free_space():
    w = _("Free up disk space")
    before = free_mb()
    now = _("{size} is free now.").format(size=human(before)) + "\n\n" if before is not None else ""
    if ask(now + _("This removes things the computer no longer needs: unused app parts, old system update files, and "
                   "unused container images. Your files and your apps aren't touched."),
           ok=_("Free up space"), title=w) != "ok":
        return 1
    # System leftovers go through the no-password helper; the rest is the user's own.
    steps = [(N_("Removing unused container images."), ["podman", "image", "prune", "-af"]),
             (N_("Removing your unused app parts."), ["flatpak", "uninstall", "--user", "--unused", "-y",
                                                      "--noninteractive"]),
             (N_("Removing old system update files and unused app parts."), ["pkexec", SAFE_PROGRAM, "free-space"])]
    brew = "/home/linuxbrew/.linuxbrew/bin/brew"
    if os.access(brew, os.X_OK):
        steps += [(N_("Removing unused command-line tools."), [brew, "autoremove"]),
                  (N_("Removing old command-line tool downloads."), [brew, "cleanup"])]
    for text, cmd in steps:
        if shutil.which(cmd[0]) or cmd[0].startswith("/"):
            common.run_with_progress(text, cmd, title=w)
    after = free_mb()
    if before is not None and after is not None:
        freed = max(after - before, 0)
        say(_("Done. {freed} freed. {free} is free now.").format(freed=human(freed), free=human(after)), title=w)
    else:
        say(_("Done."), title=w)
    return 0


def bios():
    w = _("Restart into BIOS settings")
    no_menu = _("This computer can't open its BIOS settings from here. Press the BIOS key while it starts (often "
                "F2, F10, F12 or Delete).")
    if not Path("/sys/firmware/efi").is_dir():
        say(no_menu, title=w)
        return 0
    if ask(_("The computer restarts and opens its BIOS settings screen. Save your work first.\n\nThe BIOS settings "
             "are used with the keyboard. When you're done, choose Save and Exit, or Exit, to start the computer "
             "again."), ok=_("Restart now"), title=w) != "ok":
        return 1
    r = ui.answer(["systemctl", "reboot", "--firmware-setup"], 120)
    if not r or r.returncode != 0:
        say(no_menu, title=w)
        return 1
    return 0
