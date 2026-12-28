"""What updated, inside Updates and disk: each update by date, opened up to show what it changed."""
import threading
import time

from evenkeel_os_gtk import Adw, Gio, GLib, Gtk
import evenkeel_os_health as health
import evenkeel_os_history as history
from evenkeel_os_ui import N_, _, date_time_text, day_text, time_format

LINE = N_("Each update of the last year, with what it changed. Click one to see the list.")


def change_translations():
    """How the EvenKeelOS changes read in this language; a version waiting for a restart brings its own words."""
    for d in health.deployments() or []:
        if d.get("staged"):
            return history.change_words(d)
    return _


class HistoryPage:
    """The page's list; it is read when the page opens, and again when an update adds to it."""

    def __init__(self):
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
        self.box.connect("map", self.read)
        self.shown, self.groups = None, []
        self.reading = self.again = False
        folder = Gio.File.new_for_path(history.FOLDER)
        self.watch = folder.monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)      # kept, or it stops
        self.watch.connect("changed", self.on_change)
        self.empty = Adw.ActionRow(title=_("Reading the updates"))
        self.show_groups([self.group("", [self.empty])])

    def on_change(self, *_args):
        if self.box.get_mapped():
            self.read()

    def read(self, *_args):
        """One reading at a time; a change meanwhile is read after it, so the page ends on the newest list."""
        if self.reading:
            self.again = True
            return
        self.reading, self.again = True, False
        threading.Thread(target=lambda: GLib.idle_add(self.done, history.updates(), change_translations()),
                         daemon=True).start()

    def done(self, updates_read, translate):
        self.reading = False
        self.show(updates_read, translate)
        if self.again:
            self.read()
        return False

    def show(self, updates_read, translate=_):
        """The updates by date, newest first; left alone when nothing is new, so what's open stays open."""
        if updates_read == self.shown:
            return
        self.shown = updates_read
        if not updates_read:
            self.empty.set_title(_("Nothing to show yet"))
            self.empty.set_subtitle(_("The next update is listed here."))
            return
        days, clock = {}, time_format()
        for update in updates_read:
            row = self.row(update, clock, translate)
            row.set_expanded(update is updates_read[0])
            days.setdefault(day_text(update["time"]), []).append(row)
        self.show_groups([self.group(day, rows) for day, rows in days.items()])

    def show_groups(self, groups):
        for group in self.groups:
            self.box.remove(group)
        self.groups = groups
        for group in groups:
            self.box.append(group)

    def group(self, title, rows):
        g = Adw.PreferencesGroup(title=title)
        for row in rows:
            g.add(row)
        return g

    def row(self, update, clock, translate):
        """One update; its lists are made when it is first opened, as a year of them is long."""
        lines = [history.counts(update), history.state_line(update, lambda t: date_time_text(time.localtime(t)))]
        row = Adw.ExpanderRow(title=history.heading(update, clock), subtitle="\n".join(x for x in lines if x),
                              use_markup=False)
        to_add = history.parts(update, translate)
        row.connect("notify::expanded", self.on_opened, to_add)
        return row

    def on_opened(self, row, _param, to_add):
        while to_add:
            name, lines = to_add.pop(0)
            row.add_row(Adw.ActionRow(title=name, subtitle="\n".join(lines), use_markup=False,
                                      subtitle_selectable=True, css_classes=["property"]))
