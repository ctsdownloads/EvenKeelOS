"""Update firmware, what to do when its storage is too full, and room on the startup partition."""
import json
import locale
import re

import evenkeel_os_bootspace as bootspace
import evenkeel_os_tool_common as common
import evenkeel_os_ui as ui
from evenkeel_os_paths import ADMIN_PROGRAM
from evenkeel_os_ui import N_, _, ask, notify, offer_restart, say

FWUPD_NOTHING_TO_DO = 2
FWUPD_REFRESH = ["fwupdmgr", "refresh", "--force", "--no-remote-check", "--no-metadata-check", "--no-unreported-check"]
BYTES_PER_MB = 1_000_000
NOT_CHECKED = N_("Couldn't check for firmware updates. Check your internet connection and try again.")


def firmware():
    w = _("Update firmware")
    up_to_date = _("Your computer's firmware is up to date.")
    checked = common.run_with_progress(N_("Checking for firmware updates."), FWUPD_REFRESH, title=w)
    if checked not in (0, FWUPD_NOTHING_TO_DO):
        say(_(NOT_CHECKED), "warning", title=w)
        return 1
    devices = firmware_update_lines(w)
    if devices is None:
        return 1
    blocked = firmware_storage_blocked()
    if blocked:
        firmware_storage_full(*blocked, w)
        if not devices:
            return 0
    if not devices:
        say(up_to_date, title=w)
        return 0
    if not firmware_update_accepted(devices, w):
        return 1
    return install_firmware(up_to_date, w)


def firmware_update_lines(w):
    """The firmware updates waiting, one line each; None, after saying so, when they couldn't be checked."""
    r = ui.answer(["fwupdmgr", "get-updates", "--json", "--no-unreported-check", "--no-metadata-check"], 120)
    try:
        found = json.loads(r.stdout).get("Devices", []) if r and r.returncode == 0 else []
        devices = ["  - " + _("{name}: {old} to {new}").format(
            name=d.get("Name", _("A device")), old=d.get("Version", "?"),
            new=(d.get("Releases") or [{}])[0].get("Version", "?")) for d in found]
    except (ValueError, AttributeError):
        r = None
    if not r or r.returncode not in (0, FWUPD_NOTHING_TO_DO):
        say(_("Couldn't check for firmware updates. Try again later."), "warning", title=w)
        return None
    return devices


def firmware_storage_blocked():
    """(needed, free) as fwupd says them ("30.7 kB") when it holds back a Secure Boot update for room; else None."""
    r = ui.answer(["fwupdmgr", "get-devices", "--json"], 120)
    size = r"([\d.,]+ (?:bytes|[kMG]B))"           # g_format_size, as fwupd writes sizes
    found = re.search(rf"efivarfs space, requested {size} and got {size}", r.stdout) if r and r.returncode == 0 \
        else None
    return found.groups() if found else None


def firmware_full_text(needed, free, unlock_on):
    """What to do when the firmware's storage is too full; the sizes as fwupd gives them."""
    text = _("Your computer's firmware storage is too full for a Secure Boot security update: it has {free} free, "
             "and the update needs {needed}. That's a limit of the computer's own chip, not of EvenKeelOS, "
             "and the computer is safe to use.\n\nTo make room:\n1. Restart into BIOS settings (Updates and disk "
             "in Wheelhouse).\n2. In the Secure Boot settings, pick the option that restores the factory keys: Restore "
             "Factory Keys, Restore Secure Boot to Factory Settings or Reset All Keys, depending on the maker.\n3. If "
             "there's an option to allow Microsoft's third-party certificate (Allow Microsoft 3rd Party UEFI CA, or "
             "Enable Microsoft UEFI CA), turn it on. Without it, EvenKeelOS can't start while Secure Boot is on.\n4. "
             "Save and exit, then run Update firmware again.\n\nIf it's still too full after that, a BIOS update from "
             "the computer's maker is the next step.").format(free=free, needed=needed)
    if unlock_on:
        text += "\n\n" + _("Unlock disk automatically is on, so make sure you know your disk password first: after "
                           "the keys change, the computer asks for it at the next start. Wheelhouse then offers to set "
                           "up automatic unlock again.")
    return text


def firmware_storage_full(needed, free, w):
    """Delete old crash reports if there are any, or say how to make room."""
    reports = bootspace.crash_reports()
    if reports and ask(_("Your computer's firmware storage holds crash reports left by a Linux system. Deleting them "
                         "is safe and may make enough room. Needs your password."), ok=_("Delete"), title=w) == "ok":
        rc = common.run_with_progress(N_("Deleting old crash reports."),
                                      ["pkexec", ADMIN_PROGRAM, "crash-reports", "delete"], title=w)
        if rc == 0:
            say(_("Deleted. Restart the computer, then run Update firmware again: the firmware frees the room while "
                  "it starts."), title=w)
            return
        common.not_changed(w, rc)
    say(firmware_full_text(needed, free, common.DISK_UNLOCK_ON.exists()), "warning", title=w)


def firmware_update_accepted(devices, w):
    note = ""
    if common.DISK_UNLOCK_ON.exists():
        note = "\n\n" + _("Unlock disk automatically is on. After some firmware updates, the computer asks for the "
                          "disk password at the next start. Wheelhouse then offers to set up automatic unlock "
                          "again.")
    return ask(_("Firmware updates are available for:") + "\n" + "\n".join(devices) + "\n\n" +
               _("Firmware is the software built into the computer's own parts, like the BIOS.") + "\n\n" +
               _("Recommended: Update. Keep the computer plugged in. Some updates finish while the computer "
                 "restarts.") + note, ok=_("Update"), title=w) == "ok"


def install_firmware(up_to_date, w):
    rc = common.run_with_progress(N_("Updating firmware. Keep the computer plugged in."),
                                  ["fwupdmgr", "update", "--assume-yes", "--no-reboot-check", "--no-remote-check",
                                   "--no-metadata-check", "--no-unreported-check"], title=w)
    if rc == FWUPD_NOTHING_TO_DO:     # nothing to do after all
        say(up_to_date, title=w)
        return 0
    if rc != 0:
        say(_("The firmware update didn't finish. Try again later."), "warning", title=w)
        return 1
    notify(_("Firmware updated."))
    offer_restart(_("Firmware updated. Some updates finish while the computer restarts."))
    return 0


def megabytes(n):
    """Bytes as megabytes with one decimal, so close sizes don't round to the same number."""
    return _("{n} MB").format(n=locale.format_string("%.1f", n / BYTES_PER_MB))


def boot_space_text(free, needed, size):
    """The startup partition warning; sizes in bytes."""
    return _("The startup partition holds the system's kernels. It has {free} free, less than one new version needs "
             "({needed}). An update then has to drop the earlier version kept for Undo the last update to make "
             "room, and later updates may stop installing.\n\nIt's {size} on this computer. Installing from a newer "
             "EvenKeelOS USB stick makes it 2 GB, which fixes this for good; back up your files before reinstalling. "
             "Your files and apps are safe until then.\n\nTell your helper.").format(
                 free=megabytes(free), needed=megabytes(needed), size=megabytes(size))


def boot_space():
    w = _("Startup partition")
    low = bootspace.boot_low()
    if not low:
        say(_("The startup partition has room for the next update."), title=w)
        return 0
    say(boot_space_text(*low), "warning", title=w)
    return 0
