#!/usr/bin/python3 -I
"""Live USB build checks on the installed installer: check-live-usb.py <check>; each fails with what is wrong."""
import ast
import importlib
import runpy
import sys
from pathlib import Path

LIB = "/usr/lib/evenkeel-os"
INSTALLER = "/usr/lib/evenkeel-os-installer"
ENGINE = "/usr/libexec/evenkeel-os-install-engine"
WELCOME = "/usr/libexec/evenkeel-os-live-welcome"
ARGUMENTS = 2       # the program and the check
MIN_KEYBOARDS = 500
MIN_TIMEZONES = 9
RAID_HIDDEN = "ahci 0000:00:17.0: Found 1 remapped NVMe devices."     # a disk hidden by the BIOS's RAID setting
NOT_HIDDEN = "ahci 0000:00:17.0: AHCI 0001.0301 32 slots"
NVIDIA, AMD = "0x10de", "0x1002"


def installer_module(name):
    if INSTALLER not in sys.path:
        sys.path.insert(0, INSTALLER)
    return importlib.import_module(name)


def windows_extensions():
    """Prints the extensions the installer turns on for the Windows layout."""
    print(*runpy.run_path(ENGINE)["layout_extensions"]("", "windows"))


def guide_hidden():
    """The installer's "I already use Linux" file is the one Wheelhouse looks for at login (run with HOME set)."""
    sys.path.insert(0, LIB)
    jobs = importlib.import_module("evenkeel_os_jobs")
    written = f"{Path.home()}/{runpy.run_path(ENGINE)['GUIDE_HIDDEN']}"
    if str(jobs.GUIDE_HIDDEN) != written:
        return f"the installer writes {written}, but Wheelhouse looks for {jobs.GUIDE_HIDDEN}"
    return None


def card(vendor, driver):
    return {"class": "0x030000", "vendor": vendor, "driver": driver, "slot": "0000:01:00.0"}


def fit_check():
    """The fit check runs, knows the BIOS RAID message, and judges graphics drivers right."""
    fitcheck = installer_module("fitcheck")
    results = fitcheck.check()
    if not results or any(r[0] not in (fitcheck.GOOD, fitcheck.LIMITED, fitcheck.BAD) for r in results):
        return f"the fit check gave no results or an unknown one: {results}"
    if not fitcheck.raid_hidden(RAID_HIDDEN) or fitcheck.raid_hidden(NOT_HIDDEN):
        return "the fit check doesn't know the kernel's message for a disk hidden by the BIOS's RAID setting"
    fitcheck.report(results)
    fitcheck.read = lambda _path: ""      # NVIDIA's open-source driver is fine; a chip with no driver is a problem
    if fitcheck.graphics([card(NVIDIA, "nouveau")])[0] != fitcheck.GOOD:
        return "the fit check doesn't take NVIDIA with its open-source driver as fine"
    if "AMD graphics drive the screen" not in fitcheck.graphics([card(AMD, "amdgpu"), card(NVIDIA, "nouveau")])[3]:
        return "the fit check doesn't say AMD graphics drive the screen next to an NVIDIA chip"
    if fitcheck.graphics([card(NVIDIA, "")])[0] != fitcheck.BAD:
        return "the fit check doesn't take a graphics chip with no driver as a problem"
    return None


def welcome_syntax():
    try:
        ast.parse(Path(WELCOME).read_text(encoding="utf-8"))
    except SyntaxError as e:
        return f"the live welcome window has a syntax error: {e}"
    return None


def installer_lists():
    """The installer window's toolkit loads, and its language, keyboard and time zone lists come out right."""
    gi = importlib.import_module("gi")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    langtable, *_loaded = (importlib.import_module(name) for name in
                           ("langtable", "gi.repository.Adw", "gi.repository.Gtk", "pwquality"))
    data, i18n = installer_module("data"), installer_module("i18n")
    translated = {langtable.parse_locale(t).language for t in i18n.translations()} | {"en"}
    if {lang for lang, *_rest in data.languages()} != translated:
        return "the installer's languages are not the ones EvenKeelOS is translated into"
    if len(data.keyboards()) < MIN_KEYBOARDS:
        return "the installer lists too few keyboards"
    # kbd-misc ships with the image, so the installed system has these keymaps for the disk password.
    if not (data.has_console_keymap("us") and data.has_console_keymap("de(nodeadkeys)")):
        return "the keyboards for the disk password are missing"
    if len(data.timezones()) < MIN_TIMEZONES:
        return "the installer lists too few time zones"
    return None


CHECKS = {"windows-extensions": windows_extensions, "guide-hidden": guide_hidden, "fit-check": fit_check,
          "welcome-syntax": welcome_syntax, "installer-lists": installer_lists}


def main(arguments):
    if len(arguments) != ARGUMENTS or arguments[1] not in CHECKS:
        return f"usage: check-live-usb.py {' | '.join(CHECKS)}"
    return CHECKS[arguments[1]]() or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
