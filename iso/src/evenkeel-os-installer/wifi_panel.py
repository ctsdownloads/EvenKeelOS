"""The live welcome's Wi-Fi list, like the installer's Network step: click a network, type its password, Connect."""
import threading

from gi.repository import Adw, GLib, Gtk

import data
import wifi_join
from i18n import _

LIST_HEIGHT = 200               # pixels; a long list of networks scrolls inside this


class WifiPanel(Gtk.Box):
    """Says how this computer is connected, and joins a Wi-Fi network; changed() is called whenever settled() may."""

    def __init__(self, changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.changed, self.wired, self.wifi, self.chosen, self.joining = changed, False, [], None, False
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.append(self.status)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.list.connect("row-activated", lambda _list, row: self.pick(row.get_index()))
        self.looking = False
        self.scroll = Gtk.ScrolledWindow(child=self.list, propagate_natural_height=True,
                                         max_content_height=LIST_HEIGHT,
                                         hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.append(self.scroll)
        self.password = Adw.PasswordEntryRow(title=_("Wi-Fi password"))
        self.password.connect("entry-activated", lambda _row: self.join())
        self.password_box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"],
                                         visible=False)
        self.password_box.append(self.password)
        self.append(self.password_box)
        self.buttons = Gtk.Box(spacing=12, halign=Gtk.Align.END)
        self.back = Gtk.Button(label=_("Back to the list"), visible=False)
        self.back.connect("clicked", lambda _b: self.show_list())
        self.connect_button = Gtk.Button(label=_("Connect"), visible=False, css_classes=["suggested-action"])
        self.connect_button.connect("clicked", lambda _b: self.join())
        self.refresh_button = Gtk.Button(label=_("Look for networks again"))
        self.refresh_button.connect("clicked", lambda _b: self.refresh())
        for button in (self.back, self.connect_button, self.refresh_button):
            self.buttons.append(button)
        self.append(self.buttons)
        self.refresh()

    def settled(self):
        """Whether the Wi-Fi step is done with: not looking, not typing a password, not connecting."""
        return not (self.looking or self.chosen or self.joining)

    def connected(self):
        """The network this computer is connected to ("" for a cable), or None."""
        here = [w["ssid"] for w in self.wifi if w["connected"]]
        return here[0] if here else ("" if self.wired else None)

    def refresh(self):
        self.status.set_label(_("Looking for Wi-Fi networks..."))
        self.refresh_button.set_sensitive(False)
        self.looking = True
        self.changed()
        threading.Thread(target=lambda: GLib.idle_add(self.found, *data.network()), daemon=True).start()

    def found(self, wired, wifi):
        self.wired, self.wifi, self.looking = wired, wifi, False
        self.refresh_button.set_sensitive(True)
        self.show_list()
        return False

    def show_list(self, told=""):
        self.chosen = None
        self.list.remove_all()
        for w in self.wifi:
            self.list.append(Adw.ActionRow(title=w["ssid"], subtitle=data.wifi_about(w), use_markup=False,
                                           activatable=not (w["connected"] or w["sign_in"])))
        here = self.connected()
        self.status.set_label(" ".join(x for x in (told, self.where(here)) if x))
        self.scroll.set_visible(bool(self.wifi))
        self.password_box.set_visible(False)
        self.back.set_visible(False)
        self.connect_button.set_visible(False)
        self.refresh_button.set_visible(True)
        self.changed()

    def where(self, here):
        if here:
            return _("Connected to {network}. Wi-Fi will be tested.").format(network=here)
        if here == "":
            return _("Connected by cable. To test Wi-Fi too, click a network below.") if self.wifi else \
                _("Connected by cable. No Wi-Fi networks were found, so Wi-Fi won't be tested.")
        if not self.wifi:
            return _("Not connected, and no Wi-Fi networks were found, so Wi-Fi won't be tested.")
        return _("Not connected. Click your Wi-Fi network below so Wi-Fi can be tested too.")

    def pick(self, i):
        if self.joining or self.wifi[i]["connected"] or self.wifi[i]["sign_in"]:
            return
        self.chosen = self.wifi[i]
        if not self.chosen["secured"]:
            self.join()
            return
        self.status.set_label(_("Type the password for {network}, then click Connect.").format(
            network=self.chosen["ssid"]))
        self.password.set_text("")
        self.scroll.set_visible(False)
        self.password_box.set_visible(True)
        self.back.set_visible(True)
        self.connect_button.set_visible(True)
        self.refresh_button.set_visible(False)
        self.password.grab_focus()
        self.changed()

    def join(self):
        if self.joining or (self.chosen["secured"] and not self.password.get_text()):
            return              # one join at a time, and a password network needs its password typed
        ssid, secured = self.chosen["ssid"], self.chosen["secured"]
        self.status.set_label(_("Connecting to {network}...").format(network=ssid))
        self.joining = True
        for widget in (self.connect_button, self.back, self.list, self.password, self.refresh_button):
            widget.set_sensitive(False)
        self.changed()
        wifi_join.join(ssid, self.password.get_text() if secured else "", lambda ok: self.joined(ok, ssid, secured))

    def joined(self, ok, ssid, secured):
        self.joining = False
        for widget in (self.connect_button, self.back, self.list, self.password, self.refresh_button):
            widget.set_sensitive(True)
        self.password.set_text("")
        if ok:
            self.refresh()
            return
        self.show_list((_("Couldn't connect to {network}. Check the password, then click it again.") if secured else
                        _("Couldn't connect to {network}. Click it to try again.")).format(network=ssid))
