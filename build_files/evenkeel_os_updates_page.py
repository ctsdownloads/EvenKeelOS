"""Wheelhouse's Updates and disk tab: what automatic updates are doing, and how full the disk is."""
from dataclasses import dataclass

from evenkeel_os_gtk import Adw, Gtk
import evenkeel_os_home as home_page
import evenkeel_os_jobs as jobs
import evenkeel_os_tiles as tiles
from evenkeel_os_ui import N_, _, human

DISK_SIDE_WIDTH = 300               # Unlock disk automatically, beside the wider disk card
MB = 1_000_000


@dataclass(eq=False)
class UpdatesPage:
    window: Adw.ApplicationWindow

    def fill_updates(self, page):
        """The Updates and disk banner: what automatic updates are doing, and the same next step as Home's."""
        self.banner = tiles.Banner("software-update-available-symbolic", tiles.ENGINE_ROOM,
                                   _("Reading the updates"), _("While automatic updates are on, VPNs, codecs "
                                                               "and added apps are checked every day too."))
        self.action = "update"
        self.go = Gtk.Button(label=_("Update now"), halign=Gtk.Align.START, valign=Gtk.Align.CENTER,
                             css_classes=["pill"])
        self.go.connect("clicked", lambda *_args: home_page.run_action(self.window, self.action))
        self.banner.words.append(self.go)
        self.window.narrowest_rows.append(self.banner.words)
        page.add(self.banner.root)

    def fill_disk(self, page):
        """Disk and startup: how full the disk is with Free up space, and Unlock disk automatically."""
        cards = self.window.cards
        self.disk_row = tiles.Tile("drive-harddisk-symbolic", _("Reading the disk"))
        self.disk_bar = Gtk.LevelBar(min_value=0, max_value=1, margin_start=18, margin_end=18)
        self.disk_row.insert_child_after(self.disk_bar, self.disk_row.top)
        self.disk_row.button(_("Free up space"),
                             lambda: self.window.activate_tool(cards.find(N_("Free up disk space"))))
        self.disk_row.set_hexpand(True)
        unlock = cards.tile(cards.find(jobs.JOBS["disk-unlock"][0]))
        row = Gtk.Box(spacing=14, homogeneous=False)
        row.append(self.disk_row)
        unlock.set_size_request(DISK_SIDE_WIDTH, -1)
        row.append(unlock)
        self.window.narrow_rows.append(row)
        page.add(tiles.section(_("Disk and startup"), row))

    def show(self, s):
        """The disk's room and the updates banner, from the state read."""
        d = s["disk"]
        self.disk_row.name.set_label(_("{size} free").format(size=human(d.free // MB)))
        self.disk_row.set_subtitle(_("{used} of {total} used").format(used=human(d.used // MB),
                                                                      total=human(d.total // MB)))
        self.disk_bar.set_value(d.used / d.total if d.total else 0)
        self.banner.title.set_label(home_page.updates_words(s))
        self.action, name = home_page.update_button(s)
        self.go.set_label(_(name))
        self.banner.colour(*(("ek-warn",) if s["paused"] or not s["on"] else ()))
