"""Webcam Control in Wheelhouse: its switch, and Install Brave or Chrome when neither is there."""
from evenkeel_os_gtk import Adw, Gtk
import evenkeel_os_panel_words as panel_words
from evenkeel_os_paths import TOOLS_PROGRAM
from evenkeel_os_ui import N_, _


class WebcamPage:
    """The section; window is Wheelhouse's (run_tool and admin_reply); card is the Apps page's, kept up to date."""

    def __init__(self, window):
        self.window = window
        self.updating = self.busy = False
        self.card = None        # set when the Apps page is made, before anything is read
        self.group = Adw.PreferencesGroup()
        self.switch = Adw.SwitchRow(title=_("Webcam Control"), sensitive=False, use_markup=False)
        self.switch.add_prefix(Gtk.Image.new_from_icon_name("camera-video-symbolic"))
        self.switch.connect("notify::active", self.on_switch)
        self.installs = []
        for command, label in (("install-brave", _("Install Brave")), ("install-chrome", _("Install Chrome"))):
            b = Gtk.Button(label=label, valign=Gtk.Align.CENTER, visible=False)
            b.connect("clicked", lambda *_args, c=command: window.run_tool(N_("Webcam Control"), [TOOLS_PROGRAM, c]))
            self.switch.add_suffix(b)
            self.installs.append(b)
        self.group.add(self.switch)

    def show(self, state, browsers):
        """What was read; nothing while a change is waiting for its password, so the switch doesn't jump back."""
        if self.busy:
            return False
        self.updating = True         # set_active below calls on_switch at once
        self.switch.set_sensitive(True)
        self.switch.set_active(state == "on")
        self.switch.set_subtitle(panel_words.webcam_line(state, browsers))
        self.card.set_subtitle(panel_words.webcam_line(state, browsers))
        for b in self.installs:
            b.set_visible(not browsers)
        self.updating = False
        return False

    def on_switch(self, row, _param):
        if self.updating:
            return
        on = row.get_active()
        self.busy = True         # one change at a time
        row.set_sensitive(False)

        def done():
            self.busy = False
        self.window.admin_reply(["webcam-control", "on" if on else "off"],
                                _("Webcam Control is on. If Brave or Chrome is open, close it and open it again.")
                                if on else _("Webcam Control is off. Brave and Chrome take it out by themselves."),
                                after_any=done)
