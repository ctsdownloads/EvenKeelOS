#!/usr/bin/python3 -I
"""Build check: the trial check (evenkeel_os_health and _trial) on a made-up computer, working and then broken."""
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else "/usr/lib/evenkeel-os")
sys.path.append(str(Path(__file__).parent))     # the made-up computer, next to this check; the image's modules first
import evenkeel_os_health as health  # noqa: E402
import evenkeel_os_trial as trial  # noqa: E402
from check_health_computer import PCI, cmdline, setup  # noqa: E402

LOGOUT_GIVE_UP_SECONDS = 30
RECORDED = {"sound:pci:0000:00:1f.3", "wifi:pci:0000:01:00.0", "wired:pci:0000:02:00.0", "bluetooth:usb:8087:0033",
            "graphics:pci:0000:00:02.0", "camera:usb:0bda:5634", "keyboard:0011:0001:0001",
            "touchpad", "battery:acpi:PNP0C0A:00", "backlight", "thunderbolt:pci:0000:00:0d.2",
            "fingerprint", "printing", "power-modes", "update-program", "flatpak", "firmware-updater", "firewall",
            "network-places", "selinux", "clock-sync", "dns", "disk-unlock", "boot-options",
            "shared-folders", "service:ModemManager.service", "driver:pci:0000:00:1f.3", "driver:usb:8087:0033:1.0"}


def die(msg):
    sys.exit(f"ERROR: trial check: {msg}")


def case(title, change, broken, must=None):
    """A working computer is recorded, `change` breaks (or removes) something, then the check runs."""
    c = setup()
    cmdline(c)
    health.record(0)
    change(c)
    cmdline(c)
    found = health.lost(health.load())
    names = [n for _, n in found]
    keys = [k for k, _ in found]
    if bool(found) != broken or (must and not any(must in k for k in keys)):
        die(f"{title}: found {names or 'nothing'}, expected "
            f"{'something broken' + (' (' + must + ')' if must else '') if broken else 'nothing'}")
    shutil.rmtree(c.root)
    return names


SESSION = "Name=root\nUser=0\nType=wayland\nClass=user\nState=active\n"


class Asking:
    """A failed trial asks the person on the screen first: the made-up session, what was asked and what was stopped."""

    def __init__(self, computer):
        self.computer = computer
        self.plain, self.real_question = computer.command_output, trial.question
        self.seen, self.stopped = [], []
        self.status = {"deployments": [{"booted": True, "checksum": "new"}, {"booted": False, "checksum": "old"}]}
        self.session = SESSION

    def command_output(self, cmd, timeout=30):
        if cmd[:2] == ["loginctl", "show-seat"]:
            return (0, "3\n") if self.session else (0, "\n")
        if cmd[:2] == ["loginctl", "show-session"]:
            return 0, self.session
        if cmd[0] == "rpm-ostree":
            return 0, json.dumps(self.status)
        if cmd[0] == "systemctl" and "stop" in cmd:
            self.stopped.append(cmd)
            return 0, ""
        return self.plain(cmd, timeout)

    def window(self, rc, keep=None):
        """The question's window ends with the exit code rc, leaving keep as the admin helper's answer."""
        def question(cmd, name, cap):
            q = self.computer.root / "run/evenkeel-os/restart-question"
            self.seen.append((cmd, q.read_text() if q.exists() else None, cap))
            if keep is not None:
                self.computer.file("run/evenkeel-os/restart-keep", keep)
            return rc
        trial.question = question

    def trial(self, want, what):
        """A failed trial that lost sound; the windows it opened."""
        root = self.computer.root
        before = len(self.seen)
        self.computer.file("var/lib/evenkeel-os/health-lost", "1\nSound (snd_hda_intel)\n")
        if trial.ask_first() != want:
            die(f"asking first: {what} doesn't give {want}")
        if (root / "run/evenkeel-os/restart-question").exists() or (root / "run/evenkeel-os/restart-keep").exists():
            die(f"asking first: {what} leaves the question or the answer behind")
        return self.seen[before:]


def check_test_restart(asking):
    """A rollback test's Restart now: the window's command, display and question, with no time limit."""
    asked = asking.trial(1, "a test's Restart now")
    cmd, q, cap = asked[0]
    if cap is not None:
        die("asking first: a test's window has a time limit, so Not yet can't hold")
    if cmd[:3] != ["systemd-run", "--machine=root@.host", "--user"] or cmd[-2:] != ["sound", "last"]:
        die(f"asking first: the window runs as {cmd}")
    if "--setenv=WAYLAND_DISPLAY=wayland-0" not in cmd or "--wait" not in cmd or q != "b00t\nSound (snd_hda_intel)\n":
        die(f"asking first: display, waiting or question wrong: {asked}")
    if any(a.startswith("--property=RuntimeMaxSec") for a in cmd):
        die("asking first: a test's window has a time limit, so Not yet can't hold")


def check_first_bad_start(asking):
    """A first bad start is asked as the first."""
    computer = asking.computer
    computer.answers["grub2-editenv"] = (0, "greenboot_next_deployment_id=abc\n")
    computer.cmdline = "root=x evenkeel_os.test_rollback=graphics"
    cmdline(computer)
    if asking.trial(1, "the Graphics test")[0][0][-1] != "first":
        die("asking first: a first bad start isn't asked as one")


def check_keep_answers(asking):
    """A real problem's window: Keep needs the admin helper's answer for this start."""
    computer = asking.computer
    computer.cmdline = "root=x"
    cmdline(computer)
    asking.window(3, "b00t\n")
    kept = asking.trial(0, "Keep with the password")
    if kept[0][0][-2] != "update" or (computer.root / "var/lib/evenkeel-os/health-lost").exists():
        die("asking first: Keep on an update leaves the list for a rollback note")
    if f"--property=RuntimeMaxSec={trial.COUNTDOWN + 120}" not in kept[0][0] or kept[0][2] != trial.COUNTDOWN + 180:
        die("asking first: a real problem's window has no time limit behind its countdown")
    asking.window(3)
    asking.trial(1, "Keep without the answer from the admin helper")
    asking.window(3, "other-start\n")
    asking.trial(1, "Keep from another start")
    asking.window(0, "b00t\n")
    asking.trial(1, "Restart now with a leftover answer")


def check_screen_cases(asking):
    """Boot options, and the sessions that open no window: no Wayland display, X11, nobody on the screen."""
    asking.status["deployments"][1]["checksum"] = "new"
    asking.window(0)
    if asking.trial(1, "Boot options")[0][0][-2] != "boot-options":
        die("asking first: the same system with other boot options isn't Boot options")
    asking.computer.remove("run/user/0/wayland-0")
    if asking.trial(1, "no Wayland display"):
        die("asking first: a session with no Wayland display still opens a window")
    asking.computer.file("run/user/0/wayland-0", "")
    asking.session = SESSION.replace("Type=wayland", "Type=x11")
    if asking.trial(1, "an X11 session"):
        die("asking first: an X11 session still opens a window")
    asking.session = ""
    if asking.trial(1, "nobody on the screen"):
        die("asking first: nobody on the screen still opens a window")
    asking.session = SESSION


def question_fails(*_args):
    """A question window that breaks, to show a mistake while asking restarts instead of stopping."""
    raise RuntimeError("made up")


def check_real_waiting(asking):
    """The real waiting: a window still open when the person logs out, or past its time limit, counts as no answer."""
    trial.question = asking.real_question
    asking.session = ""
    started = time.monotonic()
    if trial.question(["sleep", "60"], "root", None) != 1 or time.monotonic() - started > LOGOUT_GIVE_UP_SECONDS:
        die("asking first: a window left open at logout keeps the start waiting")
    if asking.stopped[-1:] != [["systemctl", "--machine=root@.host", "--user", "stop",
                                "evenkeel-os-restart-question.service"]]:
        die(f"asking first: a window given up on isn't closed: {asking.stopped}")
    asking.session = SESSION
    if (trial.question(["sleep", "60"], "root", 6) != 1
            or trial.question(["sh", "-c", f"exit {trial.KEEP_ANSWER}"], "root", 6) != trial.KEEP_ANSWER):
        die("asking first: the time limit or the window's answer is lost")


def ask_first(c):
    """A failed trial asks the person on the screen first (with lost sound from main): who, what and the answers."""
    asking = Asking(c)
    health.command_output = asking.command_output
    c.file("proc/sys/kernel/random/boot_id", "b00t\n")
    c.file("run/user/0/wayland-0.lock", "")
    c.file("run/user/0/wayland-0", "")
    c.cmdline = "root=x rhgb quiet evenkeel_os.test_rollback=sound"
    cmdline(c)
    asking.window(0)
    check_test_restart(asking)
    check_first_bad_start(asking)
    check_keep_answers(asking)
    check_screen_cases(asking)
    trial.question = question_fails
    asking.trial(1, "a mistake while asking")
    check_real_waiting(asking)
    health.command_output = asking.plain


def check_record(record):
    """What the working made-up computer's record holds, and that nothing in it counts as lost."""
    if RECORDED - set(record["items"]):
        die(f"a working made-up computer's record lacks {sorted(RECORDED - set(record['items']))}")
    if any("0a12:0001" in k or "046d:085e" in k for k in record["items"]):
        die("a USB device in a removable or unmarked (hub or dock) port was recorded")
    if health.lost(record):
        die(f"an unchanged computer counts as broken: {health.lost(record)}")


def check_compare(c):
    """broken_now and the trial: what is lost, the note's file, and the cases where there's nothing to compare."""
    if health.broken_now(0) or (c.root / "var/lib/evenkeel-os/health-lost").exists():
        die("an unchanged computer fails compare, or leaves a note")
    c.remove("sys/class/sound/card0")
    if not health.broken_now(0) or (c.root / "var/lib/evenkeel-os/health-lost").exists():
        die("lost sound doesn't fail a check by hand, or that leaves a list for the note")
    c.answers["grub2-editenv"] = (0, "boot_success=0\n")
    if trial.main(["", "trial"]) != 0:
        die("a start that isn't on trial is compared")
    c.answers["grub2-editenv"] = (0, "greenboot_next_deployment_id=abc\nboot_counter=-1\n")
    if trial.main(["", "trial"]) != 0:
        die("a fallback to the previous version is compared")
    health.WAIT = 0
    c.answers["grub2-editenv"] = (0, "greenboot_next_deployment_id=abc\nboot_counter=0\n")
    c.answers["loginctl"] = (1, "")      # nobody on the screen: it restarts without asking, as before
    if trial.main(["", "trial"]) != 1 or "Sound" not in (c.root / "var/lib/evenkeel-os/health-lost").read_text():
        die("lost sound doesn't fail the trial, or isn't in the note")
    ask_first(c)
    if health.broken_now(0, "/var/lib/evenkeel-os/none.json"):
        die("no saved list fails compare")
    c.file("sys/class/dmi/id/product_uuid", "other-computer")
    if health.broken_now(0):
        die("a list from another computer fails compare")
    shutil.rmtree(c.root)


def main():
    c = setup()
    cmdline(c)
    health.record(0)
    check_record(health.load())
    check_compare(c)

    pci = f"{PCI}/0000:01:00.0"
    cases = [
        ("sound driver gone", lambda c: c.remove("sys/class/sound/card0"), True, "sound:"),
        ("sound driver blocked", lambda c: (c.remove("sys/class/sound/card0"), c.remove(f"{PCI}/0000:00:1f.3/driver"),
                                            c.remove(f"{PCI}/0000:00:1f.3/sof_sdw")), True, "sound:"),
        ("Wi-Fi driver gone", lambda c: (c.remove("sys/class/net/wlp1s0"), c.remove(f"{pci}/driver")), True, "wifi:"),
        ("Wi-Fi card switched off in the BIOS", lambda c: (c.remove("sys/class/net/wlp1s0"), c.remove(pci),
                                                           c.remove("sys/bus/pci/devices/0000:01:00.0")), False),
        ("another card in the Wi-Fi card's slot", lambda c: (c.remove("sys/class/net/wlp1s0"),
                                                             c.file(f"{pci}/device", "0x1234")), False),
        ("Wi-Fi switched off (airplane mode keeps the card)", lambda c: None, False),
        ("wired network driver gone", lambda c: c.remove("sys/class/net/enp2s0"), True, "wired:"),
        ("Bluetooth driver gone", lambda c: (c.remove("sys/class/bluetooth/hci0"),
                                             c.remove(f"{PCI}/0000:00:14.0/usb3/3-10/3-10:1.0/driver")), True,
         "bluetooth:"),
        ("removable Bluetooth dongle unplugged", lambda c: (c.remove("sys/class/bluetooth/hci1"),
                                                            c.remove(f"{PCI}/0000:00:14.0/usb3/3-1"),
                                                            c.remove("sys/bus/usb/devices/3-1"),
                                                            c.remove("sys/bus/usb/devices/3-1:1.0")), False),
        ("internal Bluetooth found under a new USB number", move_bluetooth, False),
        ("graphics driver gone", lambda c: (c.remove("sys/class/drm/card1"), c.remove(f"{PCI}/0000:00:02.0/driver")),
         True, "graphics:"),
        ("camera driver gone", lambda c: c.remove("sys/class/video4linux/video0"), True, "camera:"),
        ("camera privacy switch (the camera leaves USB)", lambda c: (c.remove("sys/class/video4linux/video0"),
                                                                     c.remove(f"{PCI}/0000:00:14.0/usb3/3-9"),
                                                                     c.remove("sys/bus/usb/devices/3-9"),
                                                                     c.remove("sys/bus/usb/devices/3-9:1.0")), False),
        ("keyboard driver gone", lambda c: c.remove("sys/class/input/input3"), True, "keyboard:"),
        ("touchpad driver gone", lambda c: c.remove("sys/class/input/input5"), True, "touchpad"),
        ("touchpad moved to another driver by a new kernel", move_touchpad, False),
        ("keyboard controller gone with its keyboard", lambda c: (c.remove("sys/class/input/input3"),
                                                                  c.remove("sys/devices/platform/i8042")), False),
        ("touchpad switched off in the BIOS", lambda c: (
            c.remove("sys/class/input/input5"), c.remove(f"{PCI}/0000:00:15.0/i2c-1/i2c-PNP0C50:00"),
            c.file("sys/devices/LNXSYSTM:00/LNXSYBUS:00/PNP0C50:00/status", "0")), False),
        ("battery driver gone", lambda c: c.remove("sys/class/power_supply/BAT1"), True, "battery:"),
        ("battery taken out", lambda c: (c.remove("sys/class/power_supply/BAT1"),
                                         c.file("sys/devices/LNXSYSTM:00/LNXSYBUS:00/PNP0C0A:00/status", "15")),
         False),
        ("brightness control gone", lambda c: c.remove("sys/class/backlight/intel_backlight"), True, "backlight"),
        ("brightness control gone with the lid closed", lambda c: (
            c.remove("sys/class/backlight/intel_backlight"),
            c.file("proc/acpi/button/lid/LID0/state", "state:      closed")), False),
        ("Thunderbolt driver gone", lambda c: c.remove("sys/bus/thunderbolt/devices/domain0"), True, "thunderbolt"),
        ("fingerprint reader not found by fprintd", lambda c: c.answers.update(fprint=(0, "ao 0\n")), True,
         "fingerprint"),
        ("fingerprint reader unplugged", lambda c: (c.answers.update(fprint=(0, "ao 0\n")),
                                                    c.remove(f"{PCI}/0000:00:14.0/usb3/3-4"),
                                                    c.remove("sys/bus/usb/devices/3-4"),
                                                    c.remove("sys/bus/usb/devices/3-4:1.0")), False),
        ("fingerprint reader let go by fprintd", lambda c: c.remove(f"{PCI}/0000:00:14.0/usb3/3-4/3-4:1.0/driver"),
         False),
        ("a device handed to a virtual machine", lambda c: (c.driver(f"{PCI}/0000:02:00.0", "pci", "vfio-pci"),
                                                            c.remove("sys/class/net/enp2s0")), False),
        ("printing broken", lambda c: c.answers.update({"lpstat -r": (1, "scheduler is not running\n")}), True,
         "printing"),
        ("printing switched off by its owner", printing_off, False),
        ("power modes broken", lambda c: c.answers.update(power=(1, "")), True, "power-modes"),
        ("update program broken", lambda c: c.answers.update(uupd=(1, "")), True, "update-program"),
        ("Flatpak broken", lambda c: c.answers.update(flatpak=(1, "")), True, "flatpak"),
        ("firmware updater broken", lambda c: c.answers.update(fwupd=(1, "")), True, "firmware-updater"),
        ("firewall broken", lambda c: c.answers.update({"firewall-cmd --state": (252, "not running\n")}), True,
         "firewall"),
        ("network places gone", lambda c: c.answers.update({"firewall-cmd --get-zones": (0, "public\n")}), True,
         "network-places"),
        ("SELinux off", lambda c: c.file("sys/fs/selinux/enforce", "0"), True, "selinux"),
        ("clock sync broken", lambda c: c.answers.update(chronyd=(3, "failed\n")), True, "clock-sync"),
        ("DNS broken", lambda c: c.answers.update(resolvectl=(1, "")), True, "dns"),
        ("disk unlock asked for the password", lambda c: c.answers.update(
            {"cryptsetup log": (0, "TPM2 operation failed, falling back to traditional unlocking: x\n")}), True,
         "disk-unlock"),
        ("disk unlock failed after a firmware change", lambda c: (c.answers.update(
            {"cryptsetup log": (0, "TPM2 operation failed, falling back to traditional unlocking: x\n")}),
            c.file("sys/class/tpm/tpm0/pcr-sha256/7", "NEWVALUE")), False),
        ("disk unlock switched off by its owner", lambda c: (c.answers.update(
            {"cryptsetup log": (0, "No TPM2 metadata enrolled in LUKS2 header, falling back to traditional "
                                   "unlocking.\n")}), c.remove("var/lib/evenkeel-os/disk-unlock-on")), False),
        ("Boot options setting dropped", lambda c: setattr(c, "cmdline", c.cmdline.replace(" amdgpu.abmlevel=0", "")),
         True, "boot-options"),
        ("Boot options all taken out by their owner", lambda c: (
            setattr(c, "cmdline", c.cmdline.replace(" amdgpu.abmlevel=0", "")),
            c.file("var/lib/evenkeel-os/boot-options.json", json.dumps({"options": []}))), False),
        ("Shared folders missing from Samba's settings", lambda c: c.answers.update(testparm=(0, "[global]\n")),
         True, "shared-folders"),
        ("Shared folders away from a Home network (Samba stopped)",
         lambda c: c.answers.update({"smb.service": (3, "inactive\n")}), False),
        ("a shared folder added with no sharing password yet", lambda c: c.file(
            "etc/evenkeel-os/shared-folders.json", json.dumps({"on": True, "folders": [{"name": "Music"},
                                                                                       {"name": "Photos"}]})), False),
        ("Shared folders switched off by their owner", lambda c: c.file("etc/evenkeel-os/shared-folders.json",
                                                                        json.dumps({"on": False})), False),
        ("a running service failed", lambda c: c.answers.update(failed=(0, "ModemManager.service loaded failed failed"
                                                                           " Modem Manager\n")), True, "service:"),
        ("a running service failed (shown with a dot)", lambda c: c.answers.update(
            failed=(0, "\u25cf ModemManager.service loaded failed failed Modem Manager\n")), True, "service:"),
        ("a running service stopped (not failed)", lambda c: c.answers.update(
            running=(0, "NetworkManager.service loaded active running Network Manager\n")), False),
        ("a one-time job failed offline", lambda c: c.answers.update(
            failed=(0, "NetworkManager-wait-online.service loaded failed failed Wait\n")), False),
        ("a new kernel crash", lambda c: c.answers.update({"kernel log": (0, "Oops: general protection fault, "
                                                                          "probably for address\n")}), True,
         "crash:oops"),
        ("an app's own protection fault", lambda c: c.answers.update(
            {"kernel log": (0, "traps: wine64[4242] general protection fault ip:7f sp:7f error:0\n")}), False),
        ("a GPU hang (often one app's)", lambda c: c.answers.update(
            {"kernel log": (0, "i915 0000:00:02.0: [drm] GPU HANG: ecode 12, in game [99]\n")}), False),
        ("boot options changed: graphics and SELinux off on purpose", options_change, False),
        ("boot options changed while an update waited", options_with_update, False),
        ("boot options changed and printing broke", lambda c: (options_change(c), c.answers.update(
            {"lpstat -r": (1, "scheduler is not running\n")})), True, "printing"),
        ("a GPU timeout it recovered from", lambda c: c.answers.update(
            {"kernel log": (0, "amdgpu: ring gfx_0.0.0 timeout, but soft recovered\n")}), False),
        ("a graphics chip that didn't start", lambda c: c.answers.update(
            {"kernel log": (0, "amdgpu 0000:03:00.0: amdgpu: Fatal error during GPU init\n")}), True,
         "crash:graphics-start"),
        ("a graphics chip that stopped answering", lambda c: c.answers.update(
            {"kernel log": (0, "amdgpu 0000:03:00.0: amdgpu: GPU Recovery Failed: -110\n")}), True,
         "crash:graphics-hang"),
        ("a graphics chip restarted in time", lambda c: c.answers.update(
            {"kernel log": (0, "amdgpu 0000:03:00.0: amdgpu: GPU reset end with ret = 0\n")}), False),
        ("offline (no network at all)", lambda c: None, False),
    ]
    for args in cases:
        case(*args)
    crash_seen_before()
    own_mistake()
    service_name()
    test_args()
    print(f"Trial check: {len(RECORDED)} kinds of things recorded; {len(cases)} changes, each counted or not as it "
          "should be; test copies get the right driver blocks")


def basic_graphics(c):
    """The graphics driver and the brightness control gone, as nomodeset leaves them."""
    c.remove("sys/class/drm/card1")
    c.remove(f"{PCI}/0000:00:02.0/driver")
    c.remove("sys/class/backlight/intel_backlight")


def options_change(c):
    """The same version with other boot options (Wheelhouse, Boot options): nomodeset and selinux=0."""
    c.answers["rpm-ostree"] = (0, json.dumps({"deployments": [{"booted": True, "checksum": "aaa"},
                                                              {"booted": False, "checksum": "aaa"}]}))
    basic_graphics(c)
    c.file("sys/fs/selinux/enforce", "0")


def options_with_update(c):
    """A Boot options change (nomodeset) made while an update was waiting: the start is the update's trial."""
    c.cmdline += " nomodeset"
    basic_graphics(c)


def move_touchpad(c):
    """A new kernel moves the touchpad from the I2C bus to the PS/2 port's SMBus driver: new bus, new name."""
    c.remove("sys/class/input/input5")
    tp = "sys/devices/platform/i8042/serio1/rmi4-00/input/input9"
    c.device("sys/devices/platform/i8042/serio1", "serio")
    c.device(tp, "input", name="Synaptics TM3562-003")
    c.link(f"{tp}/device", "sys/devices/platform/i8042/serio1/rmi4-00")
    c.link("sys/class/input/input9", tp)
    for k, v in {"bustype": "001d", "vendor": "06cb", "product": "0000"}.items():
        c.file(f"{tp}/id/{k}", v)
    c.answers["udevadm /sys/class/input/input9"] = "ID_INPUT=1\nID_INPUT_TOUCHPAD=1\n"


def printing_off(c):
    c.answers["lpstat -r"] = (1, "scheduler is not running\n")
    c.answers["disabled"].update({"cups.socket", "cups.service"})


def move_bluetooth(c):
    """The same internal Bluetooth found under another USB number after a restart."""
    c.remove(f"{PCI}/0000:00:14.0/usb3/3-10")
    for n in ("3-10", "3-10:1.0"):
        c.remove(f"sys/bus/usb/devices/{n}")
    c.remove("sys/class/bluetooth/hci0")
    bt = c.usb("1-10", "8087", "0033", "fixed", "btusb")
    c.link("sys/class/bluetooth/hci0", f"{bt}/bluetooth/hci0")
    c.link(f"{bt}/bluetooth/hci0/device", bt)


def service_name():
    """A service named "... service" isn't called "... service service" in the note."""
    c = setup()
    c.answers["running"] = (0, "switcheroo-control.service loaded active running Switcheroo Control Proxy service\n")
    name = health.services()["service:switcheroo-control.service"]["name"]
    if name != "The Switcheroo Control Proxy service (switcheroo-control.service)":
        die(f"a service's note reads {name!r}")
    shutil.rmtree(c.root)


def own_mistake():
    """A mistake in the check itself must not fail the start."""
    c = setup()
    cmdline(c)
    health.record(0)

    def broken(cmd, timeout=30):
        raise RuntimeError("made-up mistake")
    health.command_output = broken
    if health.broken_now(0):
        die("a mistake in the check fails the start")
    shutil.rmtree(c.root)


def crash_seen_before():
    c = setup()
    c.answers["kernel log"] = (0, "BUG: kernel NULL pointer dereference, address: 0\n")
    cmdline(c)
    health.record(0)
    if health.lost(health.load()):
        die("a crash kind already seen at the last good start counts as new")
    shutil.rmtree(c.root)


def test_args():
    c = setup()
    if health.test_args("sound") != health.NO_SAVED_LIST:
        die("a test runs with no saved list of what works")
    if health.test_args("quick") != []:
        die("the first six rollback tests need a saved list of what works")
    # A second sound card on the same chip with its own driver: both are blocked.
    audio = f"{PCI}/0000:00:1f.3"
    c.device(f"{audio}/hdmi", "platform")
    c.link("sys/class/sound/card2", f"{audio}/hdmi/sound/card2")
    c.link(f"{audio}/hdmi/sound/card2/device", f"{audio}/hdmi")
    c.driver(f"{audio}/hdmi", "platform", "snd_hda_codec_hdmi")
    cmdline(c)
    health.record(0)
    got = {k: health.test_args(k) for k in ("sound", "wifi", "bluetooth", "graphics", "printing", "service")}
    want = {"sound": ["module_blacklist=snd_hda_codec_hdmi,snd_soc_sof_sdw"], "wifi": ["module_blacklist=iwlwifi"],
            "bluetooth": ["module_blacklist=btusb"], "graphics": ["module_blacklist=i915"], "printing": [],
            "service": []}
    if got != want:
        die(f"test copies would block {got}, not {want}")
    c.cmdline += " module_blacklist=nouveau"       # the owner's own block stays in the test copy's
    cmdline(c)
    if health.test_args("graphics") != ["module_blacklist=nouveau,i915"]:
        die(f"the owner's own driver block is dropped: {health.test_args('graphics')}")
    # A basic startup screen with a built-in driver next to the real one: only the real one is blocked.
    simple = "sys/devices/platform/simple-framebuffer.0"
    c.device(simple, "platform")
    c.link("sys/class/drm/card0", f"{simple}/drm/card0")
    c.link(f"{simple}/drm/card0/device", simple)
    c.built_in_driver(simple, "platform", "simpledrm")
    health.record(0)
    if health.test_args("graphics") != ["module_blacklist=nouveau,i915"]:
        die(f"a startup screen stops the graphics test: {health.test_args('graphics')}")
    c.remove("sys/bus/pci/drivers/i915/module")   # a driver without a module link is found by its name
    if health.test_args("graphics") != ["module_blacklist=nouveau,i915"]:
        die(f"a driver without a module link isn't found: {health.test_args('graphics')}")
    c.remove("sys/module/i915/initstate")         # now every graphics driver is built in: can't be blocked
    if health.test_args("graphics") != health.BUILT_IN_DRIVERS:
        die("built-in graphics drivers aren't refused")
    c.answers["running"] = (0, "")
    c.answers["lpstat -r"] = (1, "scheduler is not running\n")
    c.remove("sys/class/net/wlp1s0")
    health.record(0)
    for kind in ("wifi", "printing", "service"):
        if health.test_args(kind) != health.NOTHING_TO_BREAK:
            die(f"the {kind} test runs on a computer without it working")
    shutil.rmtree(c.root)


if __name__ == "__main__":
    main()
