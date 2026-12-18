"""Boot options: kernel settings the computer starts with, changed in Wheelhouse."""
import re
from pathlib import Path

import evenkeel_os_health as health
from evenkeel_os_ui import _, N_, answer

# The settings Wheelhouse added, so it can take them out; in /var, the same for every version.
STATE = Path(health.BOOT_OPTIONS)
MAX = 20
CHANGED = N_("Done. Your change starts when you restart.")    # the helper's reply, and the page's status after it
SETTING = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}(=[A-Za-z0-9_.,:/+=@!-]{1,128})?$")

# (settings, title, what it fixes). Settings with the same name before "=" replace each other.
COMMON = [
    (("amdgpu.sg_display=0",), N_("AMD: white flickering"),
     N_("The screen flashes white, often with an outside display")),
    (("amdgpu.dcdebugmask=0x10",), N_("AMD: flicker, turn off Panel Self Refresh"),
     N_("Flicker or glitches when the picture is still. The usual fix to try first")),
    (("amdgpu.dcdebugmask=0x400",), N_("AMD: flicker, turn off Panel Replay"), N_("Glitches on newer AMD chips")),
    (("amdgpu.dcdebugmask=0x410",), N_("AMD: flicker, turn off both"), N_("When neither of the two above is enough")),
    (("amdgpu.abmlevel=0",), N_("AMD: screen dims or shifts colors on its own"), N_("Turns off adaptive backlight")),
    (("i915.enable_psr=0",), N_("Intel (older chips): flicker or freezes"), N_("Turns off Panel Self Refresh")),
    (("xe.enable_psr=0", "xe.enable_panel_replay=0"), N_("Intel (newest chips): flicker or black flashes"),
     N_("Turns off Panel Self Refresh and Panel Replay")),
    (("nvme_core.default_ps_max_latency_us=0",), N_("Drive freezes or disappears"),
     N_("Keeps the drive out of its deepest power saving")),
]
COMMON_SETTINGS = {s for settings, _title, _fixes in COMMON for s in settings}

SECURITY = N_("It turns off or weakens a security protection.")
NO_DESKTOP = N_("The computer would start without the desktop: a text screen or a rescue shell.")
NO_PICTURE = N_("It turns off the graphics driver: low resolution, no outside screens, and sleep may not work.")
NO_START = N_("The computer may not start, or may lose its drive, memory or processors.")
SHELL = N_("It gives anyone at the keyboard a shell with full control, with no password.")
OFF = {"0", "n", "no", "off", "f", "false"}
# Name (with - read as _, as the kernel does) -> why it's risky: asked about first, added only if confirmed.
ALWAYS_RISKY = {
    "security": SECURITY, "lsm": SECURITY, "lockdown": SECURITY, "nopti": SECURITY, "nokaslr": SECURITY,
    "nospectre_v1": SECURITY, "nospectre_v2": SECURITY, "sysrq_always_enabled": SECURITY,
    "nospec_store_bypass_disable": SECURITY, "nosmap": SECURITY, "nosmep": SECURITY,
    "rd.break": NO_DESKTOP, "single": NO_DESKTOP, "emergency": NO_DESKTOP, "rescue": NO_DESKTOP,
    "rd.rescue": NO_DESKTOP, "rd.emergency": NO_DESKTOP, "s": NO_DESKTOP, "1": NO_DESKTOP, "2": NO_DESKTOP,
    "3": NO_DESKTOP, "4": NO_DESKTOP, "systemd.mask": NO_DESKTOP, "rd.systemd.mask": NO_DESKTOP,
    "nomodeset": NO_PICTURE,
    "noapic": NO_START, "nolapic": NO_START, "nosmp": NO_START, "noefi": NO_START, "mem": NO_START,
    "memmap": NO_START, "maxcpus": NO_START, "nr_cpus": NO_START,
}
# Name -> (values that are risky, why). Other values are fine: selinux=1 only makes it stricter.
RISKY_WHEN = {
    "selinux": ({"0"}, N_("It turns off SELinux, which keeps apps and services from reaching what they shouldn't.")),
    "enforcing": ({"0"}, N_("SELinux would stop blocking anything.")),
    "module.sig_enforce": ({"0", "n", "off", "no"}, N_("Unsigned kernel drivers could load.")),
    "mitigations": ({"off"}, N_("It turns off protection against processor security flaws.")),
    "pti": ({"off"}, SECURITY), "spectre_v2": ({"off"}, SECURITY), "iommu": ({"off"}, SECURITY),
    "intel_iommu": ({"off"}, SECURITY), "amd_iommu": ({"off"}, SECURITY), "audit": ({"0"}, SECURITY),
    "spectre_v2_user": ({"off"}, SECURITY), "spec_store_bypass_disable": ({"off"}, SECURITY),
    "l1tf": ({"off"}, SECURITY), "mds": ({"off"}, SECURITY), "retbleed": ({"off"}, SECURITY),
    "tsx": ({"on"}, SECURITY), "kvm.nx_huge_pages": ({"off"}, SECURITY),
    "acpi": ({"off", "noirq"}, NO_START), "efi": ({"noruntime"}, NO_START), "amdgpu.dc": ({"0"}, NO_PICTURE),
}
# Shells: risky with any value but a clear "off" (systemd also takes a screen name, like tty9).
SHELLS = ("rd.shell", "systemd.debug_shell", "rd.systemd.debug_shell")
# Set by the system itself; changing them stops it starting, so they can't be added here.
SYSTEM = {"root", "rootflags", "rootfstype", "ostree", "rw", "ro", "boot_image", "initrd", "fstab", "rd.fstab",
          "rd.auto", "systemd.volatile", "luks"}
SYSTEM_PREFIXES = ("rd.luks", "luks.", "rd.lvm", "rd.md", "rd.dm", "ostree.", "composefs", "mount.usr")
# Run a program with full control while starting: refused, since anything that changed the file would run as root.
RUNS_PROGRAM = ("init", "rdinit", "systemd.run")


def name(setting):
    """The part before "=", read the way the kernel and systemd read it (- and _ are the same)."""
    return setting.split("=", 1)[0].replace("-", "_").lower()


def number(value):
    """A number written any way the kernel takes it (00, 0x0) as plain digits; anything else in lowercase."""
    try:
        return str(int(value, 0))
    except ValueError:
        return value.lower()


def problem(setting):
    """Why a setting can't be added ("" when it can)."""
    if '"' in setting or "'" in setting:
        return _("Settings with quotes or spaces in their value can't be added here.")
    if not SETTING.match(setting):
        return _("{setting} isn't a kernel setting. Use letters, numbers and . _ - like amdgpu.abmlevel=0.").format(
            setting=repr(setting))
    key = name(setting)
    if key.startswith("evenkeel_os."):
        return _("{setting} is for Wheelhouse's own tests (Test automatic rollback).").format(setting=key)
    if key in SYSTEM or key.startswith(SYSTEM_PREFIXES):
        return _("{setting} is set by the system itself. Changing it would stop the computer starting.").format(
            setting=key)
    if key in RUNS_PROGRAM or key.startswith("systemd.run"):
        return _("{setting} runs a program with full control while the computer starts, so it can't be added "
                 "here.").format(setting=key)
    return ""


def risk(setting):
    """Why a setting is risky ("" when it isn't)."""
    key, value = name(setting), number(setting.partition("=")[2])
    listed = listed_risk(key, value)
    if listed is not None:
        return listed
    if key in ("systemd.unit", "rd.systemd.unit") and value != "graphical.target":
        return _(NO_DESKTOP)
    if "blacklist" in key:
        return _("It stops a driver from loading. If it's the drive's or the screen's driver, the computer won't "
                 "start.")
    if key.endswith(".modeset") and value == "0":
        return _(NO_PICTURE)
    return ""


def listed_risk(key, value):
    """Why a setting with its own entry in the risky lists is risky ("" when its value is fine); None when unlisted."""
    if key in ALWAYS_RISKY:
        return _(ALWAYS_RISKY[key])
    if key in SHELLS:
        return "" if value in OFF else _(SHELL)
    if key in RISKY_WHEN:
        values, why = RISKY_WHEN[key]
        return _(why) if value in values else ""
    return None


def merged(current, adding):
    """current with adding put in: a setting with the same name replaces the old one, and none is doubled."""
    replaced = {name(a) for a in adding}
    out = [s for s in current if name(s) not in replaced]
    for s in adding:
        if name(s) not in {name(x) for x in out}:
            out.append(s)
    return out


def added():
    """The settings Wheelhouse added (and may take out)."""
    return [s for s in health.boot_options() if not problem(s)]


def next_start():
    """The settings the next start uses (a waiting version's, or this one's), or None when unreadable."""
    r = answer(["/usr/bin/rpm-ostree", "kargs"], 60)
    return r.stdout.split() if r and r.returncode == 0 else None


def running():
    """The settings this start used."""
    return health.read("/proc/cmdline").split()


def same(next_settings, running_settings):
    """Whether the next start uses the settings this one did (the boot menu's own entries aside)."""
    return health.own_args(next_settings) == health.own_args(running_settings)


def switch_status(settings, running, upcoming):
    """What a switch says about its settings now and after the restart (English, for _()); "" when off in both."""
    now, after = all(s in running for s in settings), all(s in upcoming for s in settings)
    if now:
        return N_("On now.") if after else N_("Off after you restart.")
    return N_("On after you restart.") if after else ""


def status_words(upcoming, running, on, failed):
    """(title, line, whether Restart now shows) for the section's status row, when nothing is being saved."""
    if failed:
        return _("It didn't work"), failed + " " + _("The switches show what the next start uses."), False
    if upcoming is None:
        return (_("The boot options can't be read right now"),
                _("Try again in a minute. If this stays, use Save problem details in Help."), False)
    if same(upcoming, running):
        return (_("In use") if on else _("No boot options added"),
                " ".join(on) or _("The computer starts with the usual settings."), False)
    return (_(CHANGED),
            _("The next start uses: {settings}").format(settings=" ".join(on) or _("no boot options")), True)
