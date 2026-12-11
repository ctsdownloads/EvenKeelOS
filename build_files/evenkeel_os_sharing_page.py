"""Shared folders in Wheelhouse: sharing on or off, its password, and the folders shared."""
import os

from evenkeel_os_gtk import Adw, Gio, GLib, Gtk
import evenkeel_os_network as net
import evenkeel_os_panel_words as panel_words
import evenkeel_os_sharing as sharing
import evenkeel_os_tiles as tiles
from evenkeel_os_ui import _, ngettext, short_home


class SharingPage:
    """The tab; window is Wheelhouse's (admin_reply, home, and the parent of the dialogs)."""

    def __init__(self, window):
        self.window = window
        self.rows, self.updating, self.state = [], False, sharing.load()
        self.banner = tiles.Banner("folder-remote-symbolic", tiles.CROWS_NEST, _("Checking sharing…"))
        self.tile = tiles.Tile("folder-symbolic", _("Share folders on Home networks"))
        self.switch = self.tile.corner(Gtk.Switch(sensitive=False))
        self.switch.update_property([Gtk.AccessibleProperty.LABEL], [_("Share folders on Home networks")])
        self.switch.connect("notify::active", self.on_switch)
        self.password = tiles.Tile("dialog-password-symbolic", _("Sharing password"))
        self.password_button = self.password.button(_("Set"), lambda: self.ask_password(False), ("pill", "ek-outline"))
        self.list = tiles.grid([])

    def fill(self, page):
        """Whether sharing is on and working here, the sharing password, and the folders shared."""
        page.add(self.banner.root)
        add = tiles.Tile("list-add-symbolic", _("Add a folder"), _("From your home folder"), self.pick_folder,
                         ("ek-dashed",))
        page.add(tiles.section(_("Sharing"), tiles.grid([self.tile, self.password, add]), line=_(
            "For everyone on this computer, on Home networks only, never on Work or a Public place. Changes ask for "
            "an administrator password.")))
        page.add(tiles.section(_("Folders"), self.list,
                               line=_("Other computers open these as you, so whatever they save belongs to you.")))

    def show(self, state, nets, ready, running):
        self.updating = True
        self.state = state
        user = GLib.get_user_name()
        has_password = user in state["passwords"]
        home = [n for n in nets if n.device and n.zone == net.HOME]
        title, sub, warn = panel_words.sharing_banner(state, nets, ready, running, home)
        self.window.home.show_sharing(title)
        self.banner.title.set_label(title)
        self.banner.line.set_label(sub)
        self.banner.colour(*(("ek-warn",) if warn else ()))
        on = next((n for n in nets if n.device), None)
        away = on is not None and not home
        self.switch.set_sensitive(not away and (ready or state["on"]))   # off works where smb.conf was replaced
        self.switch.set_active(state["on"] and not away)
        self.tile.set_subtitle(
            # Translators: {place} is a phrase such as "a Work network" or "a Public place".
            _("Off here: {name} is {place}.").format(
                name=on.name, place=panel_words.place_words(on.zone or net.PUBLIC)) + " " +
            (_("It comes back on by itself on a Home network.") if state["on"] else
             _("Turn it on from a Home network.")) if away else _("Never on Work or a Public place"))
        self.password.set_subtitle(
            _("Other computers ask for your user name, {user}, and this password. It isn't your login "
              "password.").format(user=user) + ("" if has_password else " " + _("Not set yet.")))
        self.password_button.set_label(_("Change") if has_password else _("Set"))
        self.list.remove_all()
        self.rows = [self.folder_card(f) for f in state["folders"] if f["owner"] == user] or [tiles.Tile(
            "folder-symbolic", _("No folders shared yet"), _("Add a folder from your home folder."))]
        for card in self.rows:
            self.list.append(card)
            self.list.get_last_child().set_focusable(False)
        self.updating = False

    def folder_card(self, folder):
        """A shared folder: where it is, Read only or Read and write, and a button to stop sharing it."""
        where = short_home(folder["path"])
        stop = (_("Stop sharing it"), _("Stop sharing {name}").format(name=folder["name"]),
                lambda: self.window.admin_reply(["sharing", "remove", folder["path"]],
                                                _("{name} isn't shared now.").format(name=folder["name"])))
        if not os.path.isdir(folder["path"]):       # moved or deleted: only stopping sharing it is left to do
            card = tiles.Tile("dialog-warning-symbolic", folder["name"],
                              _("{path}. Folder not found: it was moved or deleted.").format(path=where),
                              style=("ek-missing",))
            card.button(stop[0], stop[2], ("pill",))
            return card
        card = tiles.Tile("folder-symbolic", folder["name"], where)
        card.corner(tiles.icon_button("user-trash-symbolic", *stop))
        row, _buttons = tiles.choices([_(m) for m in sharing.MODES.values()],
                                      list(sharing.MODES).index(folder["mode"]),
                                      lambda i: self.on_mode(i, folder))
        card.add_choices(row)
        return card

    def on_switch(self, switch, _param):
        if self.updating:
            return
        if switch.get_active() and GLib.get_user_name() not in self.state["passwords"]:
            self.updating = True
            switch.set_active(False)
            self.updating = False
            self.ask_password(True)
            return
        self.window.admin_reply(["sharing", "on" if switch.get_active() else "off"],
                                _("Sharing is on.") if switch.get_active() else _("Sharing is off."))

    def on_mode(self, picked, folder):
        if self.updating:
            return
        mode = list(sharing.MODES)[picked]
        self.window.admin_reply(["sharing", "mode", folder["path"], mode],
                                _("{name}: {mode}.").format(name=folder["name"], mode=_(sharing.MODES[mode])))

    def pick_folder(self):
        dialog = Gtk.FileDialog(title=_("Pick a folder to share"), initial_folder=Gio.File.new_for_path(
            GLib.get_home_dir()))

        def picked(d, result):
            try:
                path = d.select_folder_finish(result).get_path()
            except GLib.Error:
                return
            if path:
                self.window.admin_reply(["sharing", "add", path, "ro"],
                                        _("{name} is shared, read only. Change it in the list.").format(
                                            name=os.path.basename(path)))
        dialog.select_folder(self.window, None, picked)

    def ask_password(self, then_on):
        user = GLib.get_user_name()
        d = Adw.AlertDialog(heading=_("Sharing password"), body=ngettext(
            "Other computers ask for your user name, {user}, and this password. Use at least {n} character. Your "
            "login password doesn't change.",
            "Other computers ask for your user name, {user}, and this password. Use at least {n} characters. Your "
            "login password doesn't change.", sharing.MIN_PASSWORD).format(user=user, n=sharing.MIN_PASSWORD))
        rows = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        first, again = Adw.PasswordEntryRow(title=_("Password")), Adw.PasswordEntryRow(title=_("Type it again"))
        rows.append(first)
        rows.append(again)
        d.set_extra_child(rows)
        d.add_response("cancel", _("Cancel"))
        d.add_response("save", _("Save"))
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        d.set_response_enabled("save", False)

        def typed(*_args):
            pw = first.get_text()
            d.set_response_enabled("save", pw == again.get_text() and
                                   sharing.MIN_PASSWORD <= len(pw) <= sharing.MAX_PASSWORD and sharing.clean(pw))
        first.connect("changed", typed)
        again.connect("changed", typed)

        def answered(_dialog, response):
            if response != "save":
                return
            after = (lambda: self.window.admin_reply(["sharing", "on"], _("Sharing is on."))) if then_on else None
            self.window.admin_reply(["sharing", "password"], _("Sharing password saved."), first.get_text(), after)
        d.connect("response", answered)
        d.present(self.window)
