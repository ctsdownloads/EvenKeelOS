"""Wheelhouse's Apps tab: its banner, the drop zone for app files, Windows programs, Zoom and the codecs."""
from evenkeel_os_gtk import Adw, Gdk, Gtk
import evenkeel_os_tiles as tiles
from evenkeel_os_dialogs import open_file
from evenkeel_os_packages import zoom
from evenkeel_os_paths import CODECS_PROGRAM, PACKAGES_PROGRAM
from evenkeel_os_ui import N_, _

PACKAGE_TYPES = (".rpm", ".deb")
WINDOWS_TYPES = (".exe", ".msi")


class AppsPage:
    def __init__(self, window):
        self.window = window
        self.usual = False           # Zoom meetings open in the usual browser; read with the rest of the state

    def fill(self, page):
        page.add(tiles.Banner("view-app-grid-symbolic", tiles.WHEELHOUSE, _("Apps"),
                              _("Get new apps, manage the ones you have, and add extras.")).root)
        self.window.first_cards["apps"] = [self.drop_zone()]

    def drop_zone(self):
        card = tiles.Tile("document-send-symbolic", _("Drop a file here"),
                          _("An .rpm or .deb installs the app. An .exe or .msi gets its Linux version."),
                          style=("ek-dashed",))
        target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        target.connect("enter", lambda *_args: card.add_css_class("ek-over") or Gdk.DragAction.COPY)
        target.connect("leave", lambda *_args: card.remove_css_class("ek-over"))
        target.connect("drop", self.on_drop, card)
        card.add_controller(target)
        return card

    def on_drop(self, _target, value, _x, _y, box):
        box.remove_css_class("ek-over")
        files = [f.get_path() for f in value.get_files() if f.get_path()]
        if not files:
            self.window.toast(_("Save the file to your computer first, then drop it here."))
            return False
        if len(files) > 1:
            self.window.toast(_("One file at a time: the first one is opening."))
        for f in files[:1]:
            low = f.lower()
            if low.endswith(PACKAGE_TYPES):
                self.window.run_tool(N_("Install a package file"), [PACKAGES_PROGRAM, "install", f])
            elif low.endswith(WINDOWS_TYPES):
                self.window.run_tool(N_("Windows programs"), [PACKAGES_PROGRAM, "windows", f])
            else:
                self.window.toast(_("Drop an .rpm, .deb, .exe or .msi file."))
                return False
        return bool(files)

    def pick_windows_file(self):
        def picked(path):
            if path is not None:
                self.window.run_tool(N_("Windows programs"), [PACKAGES_PROGRAM, "windows", path])
        open_file(self.window, _("Pick a Windows program"),
                  (_("Windows programs (.exe, .msi)"), ["*.exe", "*.msi", "*.EXE", "*.MSI"]), picked)

    def zoom_choice(self):
        if not self.usual:
            self.window.toast(_("Nothing to change: Zoom meetings open in Chrome, or the first one asks."))
            return
        zoom.CHOICE.unlink(missing_ok=True)
        self.window.toast(_("Done. The next Zoom meeting asks about Chrome again."))
        self.window.refresh()

    def remove_codecs(self):
        d = Adw.AlertDialog(heading=_("Remove the media codecs?"),
                            body=_("Video and audio that need them stop playing. Needs your password and a "
                                   "restart."))
        d.add_response("cancel", _("Cancel"))
        d.add_response("remove", _("Remove"))
        d.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_dialog, response):
            if response == "remove":
                self.window.run_tool(N_("Remove media codecs"), [CODECS_PROGRAM, "remove"],
                                     lambda rc: self.window.toast(_("The codecs are removed. Restart to finish.")
                                                                  if rc == 0 else _("The codecs weren't removed.")))
        d.connect("response", answered)
        d.present(self.window)
