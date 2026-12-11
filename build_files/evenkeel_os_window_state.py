"""Wheelhouse's state, read off screen and shown after: updates, disk, network, sharing, webcam and boot options."""
import os
import shutil
from pathlib import Path

from evenkeel_os_gtk import GLib
import evenkeel_os_bootopts as bootopts
import evenkeel_os_bootspace as bootspace
import evenkeel_os_health as health
import evenkeel_os_jobs as jobs
import evenkeel_os_letin as letin
import evenkeel_os_network as net
import evenkeel_os_sharing as sharing
import evenkeel_os_webcam as webcam
from evenkeel_os_packages import zoom
from evenkeel_os_ui import _


class StateReader:
    def __init__(self, window):
        self.window = window
        self.t = window.t            # evenkeel-os-tools, for what it knows about updates and the disk

    def readers(self):
        """What refresh runs, each in a thread of its own."""
        return [self.read_state, self.read_webcam, self.read_network, self.read_boot]

    def read_network(self):
        w = self.window
        services = net.let_in(net.HOME)
        if services is not None:      # a switch is on only when the service runs and the firewall lets it in
            services = {s for s in w.network.switches if s in services and net.running(s)}
        nets = net.networks()
        GLib.idle_add(w.network.show, nets, net.default_zone(), services, letin.load())
        GLib.idle_add(w.sharing.show, sharing.load(), nets, sharing.set_up(), sharing.running())

    def read_webcam(self):
        GLib.idle_add(self.window.webcam.show, webcam.state(), webcam.browsers_installed())

    def read_boot(self):
        GLib.idle_add(self.window.show_boot, bootopts.next_start(), bootopts.running())

    def read_state(self):
        on = self.t.updates_on()
        state = {"on": on, "paused": on and self.t.paused_until(), "unlock": self.t.DISK_UNLOCK_ON.exists(),
                 "disk": shutil.disk_usage("/var/home" if os.path.isdir("/var/home") else str(Path.home())),
                 "chrome": bool(zoom.chrome_command()), "usual": zoom.uses_usual_browser()}
        ds = health.deployments() or []
        state["staged"] = next((d for d in ds if d.get("staged")), None)
        booted = next((d for d in ds if d.get("booted")), None)
        state["since"] = self.t.when(booted) if booted else ""
        state["boot_low"] = bool(bootspace.boot_low())
        state["setup_done"] = jobs.SETUP_DONE.exists()
        GLib.idle_add(self.show_state, state)

    def show_state(self, s):
        w = self.window
        cards = w.cards
        w.home.show(s)
        w.updates.show(s)
        cards.setup_row.set_visible(s["setup_done"])
        cards.show_status("updates", _("On. Turn them on or off.") if s["on"] and not s["paused"] else
                          _("Paused. Turn them on or off.") if s["paused"] else _("Off. Turn them on or off."))
        cards.show_status("disk-unlock", _("On. Skip the disk password at startup.") if s["unlock"]
                          else _("Off. Skip the disk password at startup."))
        w.apps.usual = s["usual"]
        cards.show_status("zoom", _("They open in Chrome.") if s["chrome"] else
                          _("They open in your usual browser. Choose to be asked about Chrome again.") if s["usual"]
                          else _("The first meeting asks whether to install Chrome or use your usual browser."))
        return False
