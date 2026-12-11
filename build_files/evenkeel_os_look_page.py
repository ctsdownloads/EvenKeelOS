"""Wheelhouse's Look and feel tab: the desktop layout, light and dark, the wallpaper and the fonts."""
import subprocess
from dataclasses import dataclass

from evenkeel_os_gtk import Adw, Gtk
import evenkeel_os_tiles as tiles
from evenkeel_os_paths import LAYOUT_PROGRAM
from evenkeel_os_ui import N_, _

LAYOUT_PICTURE = "/usr/share/evenkeel-os/layout-{}.png"      # a screenshot of each desktop layout


def current_layout():
    return subprocess.run([LAYOUT_PROGRAM], capture_output=True, text=True, check=False).stdout.strip()


@dataclass(eq=False)
class LookPage:
    window: Adw.ApplicationWindow

    def fill(self, page):
        w = self.window
        page.add(tiles.Banner("applications-graphics-symbolic", tiles.WHEELHOUSE, _("Look and feel"),
                              _("Make it look the way you like. Nothing here touches your files.")).root)
        page.add(self.layout_picker())
        accent = w.cards.tile(w.cards.find(N_("Accent color and wallpaper")))
        page.add(tiles.grid([w.yours.dark_tile(lambda: w.go("dark")), accent,
                             w.yours.slides_tile(lambda: w.go("slides"))]))
        fonts = w.yours.fonts_tile(lambda: w.go("fonts"))
        w.narrow_rows += [fonts, fonts.row, fonts.buttons]
        page.add(fonts)

    def layout_picker(self):
        """The two desktop layouts as cards, with a little picture of each; the one in use is marked."""
        now = current_layout() or "current"
        self.layout_buttons = []
        cards = []
        for key, name, about in (("current", _("Standard"), _("The top bar. Changes after you log out and back in")),
                                 ("windows", _("Windows-style"),
                                  _("Bottom bar and start menu. Changes after you log out and back in"))):
            b = Gtk.ToggleButton(css_classes=["card", "ek-layout"], active=key == now,
                                 group=self.layout_buttons[0] if self.layout_buttons else None)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            inner.append(tiles.Screenshot(LAYOUT_PICTURE.format(key)))
            head = Gtk.Box(spacing=8)
            head.append(Gtk.Label(label=name, xalign=0, hexpand=True, css_classes=["heading"]))
            in_use = Gtk.Label(label=_("In use"), visible=key == now, css_classes=["ek-in-use"])
            # Picked now, it's in use only from the next login.
            b.connect("toggled", lambda btn, i=in_use, k=key: (i.set_visible(btn.get_active()), i.set_label(
                _("In use") if k == now else _("From your next login"))))
            head.append(in_use)
            inner.append(head)
            inner.append(Gtk.Label(label=about, xalign=0, wrap=True, max_width_chars=tiles.CARD_CHARS,
                                   css_classes=["dim-label"]))
            b.set_child(inner)
            b.connect("toggled", self.on_layout, key)
            self.layout_buttons.append(b)
            cards.append(b)
        return tiles.section(_("Desktop layout"), tiles.grid(cards, len(cards)))

    def on_layout(self, button, key):
        if not button.get_active():
            return
        if current_layout() == key:
            return
        if subprocess.run([LAYOUT_PROGRAM, key], capture_output=True, check=False).returncode == 0:
            self.window.home.show_layout(key)
            self.window.toast(_("Log out and back in to see the new layout."))
            return
        self.window.toast(_("The layout didn't change."))
        for b in self.layout_buttons:
            if b is not button:
                b.set_active(True)
