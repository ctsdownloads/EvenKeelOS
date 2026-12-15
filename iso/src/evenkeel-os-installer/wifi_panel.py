"""The live welcome's Wi-Fi list, like the installer's Network step: click a network, type its password, Connect."""
import threading

from gi.repository import Adw, GLib, Gtk

import data
import wifi_join
from i18n import N_, _

LIST_HEIGHT = 200               # pixels; a long list of networks scrolls inside this
INTRO = N_("Connecting lets the test check that Wi-Fi works by downloading a small test file. If you install "
           "EvenKeelOS afterwards, this computer stays connected to this network. If you skip it, Wi-Fi isn't tested "
           "and the rest of the test still runs.")


class WifiPanel(Gtk.Box):
    """Says how this computer is connected, and joins a Wi-Fi network; changed() is called whenever decided() may."""

    def __init__(self, changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.changed, self.wired, self.wifi, self.chosen, self.joining = changed, False, [], None, False
        self.looking = self.skipped = False
        self.append(Gtk.Label(label=_(INTRO), xalign=0, wrap=True))
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.append(self.status)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.list.connect("row-activated", lambda _list, row: self.pick(row.get_index()))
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
        self.skip_button = Gtk.Button(label=_("Skip Wi-Fi"))
        self.skip_button.connect("clicked", lambda _b: self.skip())
        self.unskip = Gtk.Button(label=_("Connect to Wi-Fi after all"), visible=False)
        self.unskip.connect("clicked", lambda _b: self.show_list())
        for button in (self.back, self.connect_button, self.refresh_button, self.skip_button, self.unskip):
            self.buttons.append(button)
        self.append(self.buttons)
        self.refresh()

    def settled(self):
        """Whether the Wi-Fi step is done with: not looking, not typing a password, not connecting."""
        return not (self.looking or self.chosen or self.joining)

    def decided(self):
        """Whether the person is done with the Wi-Fi step: connected to Wi-Fi, skipped it, or there's none to join."""
        return self.skipped or (self.settled() and (bool(self.connected()) or not self.wifi))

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
        if self.connected():
            self.skipped = False
        if self.skipped:
            self.skip()
        else:
            self.show_list()
        return False

    def show_list(self, told=""):
        self.chosen, self.skipped = None, False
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
        self.unskip.set_visible(False)
        self.refresh_button.set_visible(True)
        self.skip_button.set_visible(bool(self.wifi) and not here)
        self.changed()

    def where(self, here):
        if here:
            return _("Connected to {network}.").format(network=here)
        if here == "":
            return _("Connected by cable. To test Wi-Fi too, click the name of your Wi-Fi network.") if self.wifi \
                else _("Connected by cable. No Wi-Fi networks were found, so Wi-Fi won't be tested.")
        if not self.wifi:
            return _("Not connected, and no Wi-Fi networks were found, so Wi-Fi won't be tested.")
        return _("Click the name of your Wi-Fi network.")

    def skip(self):
        """Skip Wi-Fi: the list goes away, and Wi-Fi is marked as not tested."""
        if self.joining:
            return              # a join already started finishes first
        self.chosen, self.skipped = None, True
        self.status.set_label(_("You skipped Wi-Fi, so Wi-Fi won't be tested."))
        for widget in (self.scroll, self.password_box, self.back, self.connect_button, self.refresh_button,
                       self.skip_button):
            widget.set_visible(False)
        self.unskip.set_visible(True)
        self.changed()

    def pick(self, i):
        if self.joining or self.wifi[i]["connected"] or self.wifi[i]["sign_in"]:
            return
        self.chosen = self.wifi[i]
        if not self.chosen["secured"]:
            self.join()
            return
        ssid = self.chosen["ssid"]
        self.status.set_label(_("Type the password for {network} in the box below. It's the same password your phone "
                                "or other computers use for this network. It's often printed on a sticker on your "
                                "Wi-Fi router.").format(network=ssid))
        self.password.set_title(_("Wi-Fi password for {network}").format(network=ssid))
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
        for widget in (self.connect_button, self.back, self.list, self.password, self.refresh_button,
                       self.skip_button):
            widget.set_sensitive(False)
        self.changed()
        wifi_join.join(ssid, self.password.get_text() if secured else "", lambda ok: self.joined(ok, ssid, secured))

    def joined(self, ok, ssid, secured):
        self.joining = False
        for widget in (self.connect_button, self.back, self.list, self.password, self.refresh_button,
                       self.skip_button):
            widget.set_sensitive(True)
        self.password.set_text("")
        if ok:
            self.refresh()
            return
        self.show_list((_("Couldn't connect to {network}. The password may be wrong. Click the network to try "
                          "again.") if secured else
                        _("Couldn't connect to {network}. Click it to try again.")).format(network=ssid))
