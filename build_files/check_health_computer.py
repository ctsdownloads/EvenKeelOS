"""The made-up computer check-health.py runs the trial check on: sysfs files and links, and its programs' answers."""
import json
import os
import shutil
import tempfile
from pathlib import Path

import evenkeel_os_health as health

PCI = "sys/devices/pci0000:00"


class Computer:
    """A made-up computer: sysfs files and links, and the answers its programs give."""

    def __init__(self, root):
        self.root = Path(root)
        self.answers = {}
        self.cmdline = "root=x rhgb quiet"
        self.build()

    def file(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def link(self, path, target):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.is_symlink():
            p.unlink()
        p.symlink_to(os.path.relpath(self.root / target, p.parent))

    def device(self, path, bus, **files):
        self.link(f"{path}/subsystem", f"sys/bus/{bus}")
        for k, v in files.items():
            self.file(f"{path}/{k}", v)

    def built_in_driver(self, path, bus, name):
        self.link(f"{path}/driver", f"sys/bus/{bus}/drivers/{name}")
        self.link(f"sys/bus/{bus}/drivers/{name}/module", f"sys/module/{name}")

    def driver(self, path, bus, name):
        self.built_in_driver(path, bus, name)
        self.file(f"sys/module/{name}/initstate", "live")

    def pci(self, addr, vendor, dev, drv):
        path = f"{PCI}/{addr}"
        self.device(path, "pci", vendor=vendor, device=dev)
        self.link(f"sys/bus/pci/devices/{addr}", path)
        if drv:
            self.driver(path, "pci", drv)
        return path

    def usb(self, name, vid, pid, removable, drv):
        path = f"{PCI}/0000:00:14.0/usb3/{name}"
        self.device(path, "usb", idVendor=vid, idProduct=pid, removable=removable)
        self.link(f"sys/bus/usb/devices/{name}", path)
        intf = f"{path}/{name}:1.0"
        self.device(intf, "usb")
        self.link(f"sys/bus/usb/devices/{name}:1.0", intf)
        if drv:
            self.driver(intf, "usb", drv)
        return intf

    def build(self):
        self.build_core()
        self.build_sound()
        self.build_networks()
        self.build_bluetooth()
        gpu = self.build_graphics()
        self.build_camera()
        self.build_keyboard()
        self.build_touchpad()
        self.build_battery(gpu)
        self.build_thunderbolt()
        self.build_fingerprint_reader()
        self.build_system_files()
        self.build_answers()

    def build_core(self):
        """The USB controller, the computer's ID and its uptime."""
        self.pci("0000:00:14.0", "0x8086", "0xa0ed", "xhci_hcd")
        self.file("sys/class/dmi/id/product_uuid", "abc-123")
        self.file("proc/uptime", "500.0 100.0")

    def build_sound(self):
        """SOF: the card hangs off a machine-driver device under the PCI audio device."""
        audio = self.pci("0000:00:1f.3", "0x8086", "0xa0c8", "snd_hda_intel")
        self.device(f"{audio}/sof_sdw", "platform")
        self.link("sys/class/sound/card0", f"{audio}/sof_sdw/sound/card0")
        self.link(f"{audio}/sof_sdw/sound/card0/device", f"{audio}/sof_sdw")
        self.driver(f"{audio}/sof_sdw", "platform", "snd_soc_sof_sdw")

    def build_networks(self):
        """Wi-Fi and wired network."""
        wifi = self.pci("0000:01:00.0", "0x8086", "0x2725", "iwlwifi")
        self.link("sys/class/net/wlp1s0", f"{wifi}/net/wlp1s0")
        self.link(f"{wifi}/net/wlp1s0/device", wifi)
        self.file(f"{wifi}/net/wlp1s0/phy80211/name", "phy0")
        eth = self.pci("0000:02:00.0", "0x10ec", "0x8168", "r8169")
        self.link("sys/class/net/enp2s0", f"{eth}/net/enp2s0")
        self.link(f"{eth}/net/enp2s0/device", eth)
        self.file(f"{eth}/net/enp2s0/type", "1")

    def build_bluetooth(self):
        """Bluetooth on an internal USB port, and a USB stick-style dongle in a removable port."""
        bt = self.usb("3-10", "8087", "0033", "fixed", "btusb")
        self.link("sys/class/bluetooth/hci0", f"{bt}/bluetooth/hci0")
        self.link(f"{bt}/bluetooth/hci0/device", bt)
        dongle = self.usb("3-1", "0a12", "0001", "removable", "btusb")
        self.link("sys/class/bluetooth/hci1", f"{dongle}/bluetooth/hci1")
        self.link(f"{dongle}/bluetooth/hci1/device", dongle)

    def build_graphics(self):
        """The graphics card, and the path it is at."""
        gpu = self.pci("0000:00:02.0", "0x8086", "0x46a6", "i915")
        self.link("sys/class/drm/card1", f"{gpu}/drm/card1")
        self.link(f"{gpu}/drm/card1/device", gpu)
        return gpu

    def build_camera(self):
        """Camera on an internal USB port."""
        cam = self.usb("3-9", "0bda", "5634", "fixed", "uvcvideo")
        self.link("sys/class/video4linux/video0", f"{cam}/video4linux/video0")
        self.link(f"{cam}/video4linux/video0/device", cam)
        self.file(f"{cam}/video4linux/video0/name", "Laptop Camera")

    def build_keyboard(self):
        """Keyboard on the built-in keyboard port."""
        self.device("sys/devices/platform/i8042", "platform")
        self.device("sys/devices/platform/i8042/serio0", "serio")
        kb = "sys/devices/platform/i8042/serio0/input/input3"
        self.device(kb, "input", name="AT Translated Set 2 keyboard")
        self.link(f"{kb}/device", "sys/devices/platform/i8042/serio0")
        self.link("sys/class/input/input3", kb)
        for k, v in {"bustype": "0011", "vendor": "0001", "product": "0001"}.items():
            self.file(f"{kb}/id/{k}", v)

    def build_touchpad(self):
        """Touchpad on I2C under the PCI I2C controller."""
        i2c = self.pci("0000:00:15.0", "0x8086", "0xa0e8", "intel_lpss_pci")
        self.device(f"{i2c}/i2c-1/i2c-PNP0C50:00", "i2c")
        self.device("sys/devices/LNXSYSTM:00/LNXSYBUS:00/PNP0C50:00", "acpi", status="15")
        self.link(f"{i2c}/i2c-1/i2c-PNP0C50:00/firmware_node", "sys/devices/LNXSYSTM:00/LNXSYBUS:00/PNP0C50:00")
        tp = f"{i2c}/i2c-1/i2c-PNP0C50:00/0018:093A:0274.0001/input/input5"
        self.device(tp, "input", name="PIXA3854:00 093A:0274 Touchpad")
        self.link(f"{tp}/device", f"{i2c}/i2c-1/i2c-PNP0C50:00/0018:093A:0274.0001")
        self.device(f"{i2c}/i2c-1/i2c-PNP0C50:00/0018:093A:0274.0001", "hid")
        self.link("sys/class/input/input5", tp)
        for k, v in {"bustype": "0018", "vendor": "093a", "product": "0274"}.items():
            self.file(f"{tp}/id/{k}", v)
        self.answers["udevadm /sys/class/input/input3"] = "ID_INPUT=1\nID_INPUT_KEYBOARD=1\n"
        self.answers["udevadm /sys/class/input/input5"] = "ID_INPUT=1\nID_INPUT_TOUCHPAD=1\n"

    def build_battery(self, gpu):
        """The battery (ACPI), then the backlight on the graphics card at gpu."""
        acpi = "sys/devices/LNXSYSTM:00/LNXSYBUS:00/PNP0C0A:00"
        self.device(acpi, "acpi", status="31")
        self.link("sys/class/power_supply/BAT1", f"{acpi}/power_supply/BAT1")
        self.link(f"{acpi}/power_supply/BAT1/device", acpi)
        self.file(f"{acpi}/power_supply/BAT1/type", "Battery")
        self.file(f"{acpi}/power_supply/BAT1/scope", "System")
        self.link("sys/class/backlight/intel_backlight", f"{gpu}/drm/card1/card1-eDP-1/intel_backlight")
        self.file(f"{gpu}/drm/card1/card1-eDP-1/intel_backlight/type", "raw")

    def build_thunderbolt(self):
        """The Thunderbolt controller."""
        nhi = self.pci("0000:00:0d.2", "0x8086", "0x9a1b", "thunderbolt")
        self.device(f"{nhi}/domain0", "thunderbolt")
        self.link("sys/bus/thunderbolt/devices/domain0", f"{nhi}/domain0")

    def build_fingerprint_reader(self):
        """Fingerprint reader on an internal USB port, in libfprint's list."""
        self.usb("3-4", "27c6", "609c", "fixed", "usbfs")       # usbfs: claimed by fprintd while it runs
        self.file("usr/lib/udev/hwdb.d/60-autosuspend-fingerprint-reader.hwdb",
                  "# Supported by libfprint driver goodixmoc\nusb:v27C6p609C*\n ID_AUTOSUSPEND=1\n\n"
                  "# Known unsupported devices\nusb:v1111p2222*\n ID_AUTOSUSPEND=1\n")

    def build_system_files(self):
        """SELinux, the lid, the TPM, a dock webcam and the settings files the checks read."""
        self.file("sys/fs/selinux/enforce", "1")
        self.file("proc/acpi/button/lid/LID0/state", "state:      open")
        for n in ("7", "14"):
            self.file(f"sys/class/tpm/tpm0/pcr-sha256/{n}", f"PCR{n}VALUE")
        # A USB webcam on a dock: the dock's ports aren't marked, so it's a plug-in, not listed
        self.usb("3-2.1", "046d", "085e", "unknown", "uvcvideo")
        self.file("etc/samba/evenkeel-shares.conf", "# Written by Wheelhouse\n\n[Music]\n\tpath = /x\n")
        self.file("var/lib/evenkeel-os/disk-unlock-on", "TPM2 unlock enrolled\n")
        self.cmdline += " rd.luks.uuid=luks-0000 amdgpu.abmlevel=0"
        self.file("var/lib/evenkeel-os/boot-options.json", json.dumps({"options": ["amdgpu.abmlevel=0"]}))
        self.file("etc/evenkeel-os/shared-folders.json", json.dumps({"on": True, "folders": [{"name": "Music"}]}))

    def build_answers(self):
        """What each program says while everything works."""
        self.answers.update({
            "lpstat -r": (0, "scheduler is running\n"),
            "power": (0, 's "balanced"\n'), "uupd": (0, "uupd version 1.0\n"), "rpm-ostree": (0, "{}"),
            "flatpak": (0, "flathub\n"), "fwupd": (0, 's "2.0.1"\n'), "firewall-cmd --state": (0, "running\n"),
            "firewall-cmd --get-zones": (0, "block evenkeel-home evenkeel-public evenkeel-work public\n"),
            "chronyd": (0, "active\n"), "resolvectl": (0, "localhost: 127.0.0.1\n"), "smb.service": (0, "active\n"),
            "testparm": (0, "[global]\n[Music]\n"), "cryptsetup log": (0, "Set cipher aes\n"),
            "kernel log": (0, "Linux version 6.17\nring gfx timeout, but soft recovered\n"),
            "fprint": (0, 'ao 1 "/net/reactivated/Fprint/Device/0"\n'),
            "running": (0, "NetworkManager.service loaded active running Network Manager\n"
                           "ModemManager.service loaded active running Modem Manager\n"),
            "failed": (0, ""), "disabled": set()})

    def command_output(self, cmd, timeout=30):
        if cmd[0] == "udevadm":
            return 0, self.answers.get(f"udevadm {cmd[-1].split('=', 1)[1]}", "")
        if cmd[:2] == ["systemctl", "is-enabled"]:
            return (1, "disabled\n") if cmd[2] in self.answers["disabled"] else (0, "enabled\n")
        return self.answers[self.answer_name(cmd)]

    @staticmethod
    def answer_name(cmd):
        """Which of the made-up answers a program gets."""
        if cmd[:2] == ["systemctl", "is-active"]:
            return "chronyd" if "chronyd" in cmd[2] else "smb.service"
        if cmd[:2] == ["systemctl", "list-units"]:
            return "running" if "--state=running" in cmd else "failed"
        if cmd[0] == "journalctl":
            return "kernel log" if "-k" in cmd else "cryptsetup log"
        if cmd[0] == "busctl":
            return "fprint" if "net.reactivated.Fprint" in cmd else "power" if "ActiveProfile" in cmd else "fwupd"
        joined = " ".join(cmd)
        return next((key for key in ("lpstat -r", "firewall-cmd --state", "firewall-cmd --get-zones")
                     if joined.startswith(key)), cmd[0])

    def remove(self, path):
        p = self.root / path
        if p.is_symlink() or p.is_file():
            p.unlink()
        else:
            shutil.rmtree(p)


def setup():
    d = tempfile.mkdtemp()
    c = Computer(d)
    health.ROOT = Path(d)
    health.command_output = c.command_output
    (Path(d) / "proc").mkdir(exist_ok=True)
    return c


def cmdline(c):
    c.file("proc/cmdline", c.cmdline)
