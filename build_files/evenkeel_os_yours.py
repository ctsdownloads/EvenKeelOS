"""Look and feel, in Wheelhouse: light and dark on a schedule, a wallpaper slideshow, and fonts and text size."""
import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango  # noqa: E402
import evenkeel_os_appearance as appearance  # noqa: E402
import evenkeel_os_tiles as tiles  # noqa: E402
from evenkeel_os_ui import _, N_, ngettext, short_home, time_format  # noqa: E402

TIMES = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
SIZE_STEP = 0.05
SIZES = (0.8, 2.0)              # the smallest and biggest text size
BOTH_WAYS = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
FONTS = tuple(zip(appearance.FONT_NAMES, (N_("Menus and windows"), N_("Documents"), N_("Code and terminal")),
                  strict=True))


def combo(title, names, selected):
    """A drop-down row; the list is set before the choice, which GTK needs in that order."""
    row = Adw.ComboRow(title=title)
    row.set_model(Gtk.StringList.new(names))
    row.set_selected(selected)
    return row


class Yours:
    """The three sections; window is Wheelhouse's window (its toasts, and the parent of the folder picker)."""

    def __init__(self, window):
        self.window = window
        self.state = appearance.load()
        self.ui = Gio.Settings(schema_id="org.gnome.desktop.interface")
        self.time_format = time_format()
        self.pages = self.groups()

    def groups(self):
        """Each section for its own page, with the line for the top of its page: none for fonts, its tool's says it."""
        return [(self.schedule_group(), _("Switches the dark style for you. Night Light in Settings only warms the "
                                          "colors. You can still switch it yourself any time.")),
                (self.slideshow_group(), _("The wallpaper changes to the next picture in a folder of yours.")),
                (self.fonts_group(), "")]

    def dark_tile(self, opened):
        """Dark style on Look and feel: Off, Sunset to sunrise or Custom times, set here or on its own page."""
        card = tiles.Tile("weather-clear-night-symbolic", _("Dark style"),
                          _("Switches the whole look, not just warmer colors"), opened)
        row, self.dark_buttons = tiles.choices([_(v) for v in appearance.SCHEDULES.values()],
                                               list(appearance.SCHEDULES).index(self.state["schedule"]),
                                               self.mode.set_selected)
        for name in ("margin_start", "margin_end", "margin_bottom"):
            row.set_property(name, 18)
        card.append(row)
        return card

    def slides_tile(self, opened):
        """The slideshow on Look and feel, with its switch: the same as the one on its own page."""
        card = tiles.Tile("image-x-generic-symbolic", _("Wallpaper slideshow"),
                          _("A folder of your pictures, changed every hour, day or login"), opened)
        switch = card.corner(Gtk.Switch())
        switch.update_property([Gtk.AccessibleProperty.LABEL], [_("Wallpaper slideshow")])
        self.slides.bind_property("active", switch, "active", BOTH_WAYS)
        return card

    def fonts_tile(self, opened):
        """Fonts and text on Look and feel: smaller and bigger text, Change fonts and Back to the original."""
        card = tiles.Tile("font-x-generic-symbolic", _("Fonts and text"),
                          _("Bigger text also makes the start menu and Wheelhouse bigger"), opened)
        card.set_orientation(Gtk.Orientation.HORIZONTAL)       # one under the other in a narrow window
        card.top.set_hexpand(True)
        card.row = Gtk.Box(spacing=8, margin_start=18, margin_end=18, margin_top=18, margin_bottom=18,
                           valign=Gtk.Align.CENTER)       # its size buttons, then its font buttons
        sizes, fonts = Gtk.Box(spacing=8), Gtk.Box(spacing=8)
        card.buttons = fonts
        card.row.append(sizes)
        card.row.append(fonts)
        size = Gtk.Label(width_chars=4, label=f"{self.ui.get_double('text-scaling-factor'):.2f}")
        self.ui.connect("changed::text-scaling-factor",
                        lambda ui, key: size.set_label(f"{ui.get_double(key):.2f}"))
        for text, step, name in (("A-", -SIZE_STEP, _("Smaller text")), (None, 0, ""), ("A+", SIZE_STEP,
                                                                                       _("Bigger text"))):
            if not step:
                sizes.append(size)
                continue
            b = Gtk.Button(label=text, tooltip_text=name, valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda *_args, s=step: self.ui.set_double("text-scaling-factor", round(
                min(max(self.ui.get_double("text-scaling-factor") + s, SIZES[0]), SIZES[1]), 2)))
            sizes.append(b)
        for text, pressed in ((_("Change fonts"), opened), (_("Back to the original"), lambda: self.on_back(None))):
            b = Gtk.Button(label=text, valign=Gtk.Align.CENTER, css_classes=["pill", "ek-outline"])
            b.connect("clicked", lambda *_args, p=pressed: p())
            fonts.append(b)
        card.append(card.row)
        return card

    def clock(self, t):
        return t.strftime(self.time_format)

    def fresh(self):
        """The settings as saved now: the timer may have moved on since this page opened."""
        self.state = appearance.load()
        return self.state

    def save_and_apply(self):
        appearance.apply(self.state)
        appearance.save(self.state)

    def schedule_group(self):
        g = Adw.PreferencesGroup()
        keys = list(appearance.SCHEDULES)
        self.mode = combo(_("Dark style"), [_(v) for v in appearance.SCHEDULES.values()],
                          keys.index(self.state["schedule"]))
        self.mode.connect("notify::selected", self.on_mode)
        g.add(self.mode)
        labels = [self.clock(datetime.time.fromisoformat(t)) for t in TIMES]
        self.dark_from = self.time_row(_("Dark from"), "dark_from", labels)
        self.light_from = self.time_row(_("Light from"), "light_from", labels)
        g.add(self.dark_from)
        g.add(self.light_from)
        self.show_schedule()
        return g

    def time_row(self, title, key, labels):
        at = self.state[key] if self.state[key] in TIMES else TIMES[0]
        row = combo(title, labels, TIMES.index(at))
        row.connect("notify::selected", self.on_time, key)
        return row

    def show_schedule(self):
        custom = self.state["schedule"] == "custom"
        self.dark_from.set_visible(custom)
        self.light_from.set_visible(custom)
        now = datetime.datetime.now().astimezone()
        hours = appearance.dark_hours(self.state, now)
        if self.state["schedule"] == "off":
            text = _("Switch between light and dark yourself, in Settings or the quick settings menu.")
        elif hours is None and appearance.place(appearance.time_zone()):
            up = appearance.sun_up(*appearance.place(appearance.time_zone()), now)
            text = (_("The sun doesn't set or rise here today, so it's light until it sets.") if up else
                    _("The sun doesn't set or rise here today, so it's dark until it rises."))
        elif hours is None:
            text = _("Sunset and sunrise can't be worked out for this time zone. Use Custom times.")
        elif self.state["schedule"] == "sun":
            city = (appearance.listed_zone(appearance.time_zone()) or "").rsplit("/", 1)[-1].replace("_", " ")
            # Translators: {city} is the city of the person's time zone.
            text = _("Dark from {start} to {end} today, worked out for {city} (your time zone's city).").format(
                start=self.clock(hours[0]), end=self.clock(hours[1]), city=city)
        else:
            text = _("Dark from {start} to {end}.").format(start=self.clock(hours[0]), end=self.clock(hours[1]))
        self.mode.set_subtitle(text)

    def on_mode(self, row, _param):
        self.fresh()["schedule"] = list(appearance.SCHEDULES)[row.get_selected()]
        self.state.pop("period", None)              # applies at once, not at the next sunset
        self.save_and_apply()
        self.show_schedule()
        self.dark_buttons[row.get_selected()].set_active(True)

    def on_time(self, row, _param, key):
        self.fresh()[key] = TIMES[row.get_selected()]
        self.state.pop("period", None)
        self.save_and_apply()
        self.show_schedule()

    def slideshow_group(self):
        g = Adw.PreferencesGroup()
        self.slides = Adw.SwitchRow(title=_("Slideshow"), active=bool(self.state["slideshow"]))
        self.slides.connect("notify::active", self.on_slides)
        g.add(self.slides)
        self.folder = Adw.ActionRow(title=_("Folder"))
        pick = Gtk.Button(label=_("Choose"), valign=Gtk.Align.CENTER)
        pick.connect("clicked", lambda *_args: self.pick_folder())
        self.folder.add_suffix(pick)
        g.add(self.folder)
        keys = list(appearance.EVERY)
        every = combo(_("Change it"), [_(v) for v in appearance.EVERY.values()], keys.index(self.state["every"]))
        every.connect("notify::selected", self.on_every)
        g.add(every)
        self.show_folder()
        return g

    def show_folder(self):
        folder = self.state.get("folder", "")
        count = len(appearance.pictures(folder)) if folder else 0
        self.folder.set_subtitle(ngettext("{where}, {count} picture", "{where}, {count} pictures", count).format(
            where=short_home(folder), count=count) if folder else _("None picked yet."))

    def on_slides(self, row, _param):
        if row.get_active() and not self.fresh().get("folder"):
            self.pick_folder()
            return
        self.fresh()["slideshow"] = self.state.get("folder", "") if row.get_active() else ""
        self.state.pop("slot", None)
        self.save_and_apply()

    def pick_folder(self):
        Gtk.FileDialog(title=_("Pick a folder of pictures")).select_folder(self.window, None, self.on_folder)

    def on_folder(self, dialog, result):
        try:
            path = dialog.select_folder_finish(result).get_path()
        except GLib.Error:
            path = None
        if path and not appearance.pictures(path):
            self.window.toast(_("That folder has no pictures in it (JPEG, PNG or WebP)."))
            path = None
        if path:
            self.fresh()["folder"] = path
            if self.slides.get_active():
                self.state["slideshow"] = path
                self.state.pop("slot", None)
            self.save_and_apply()
            self.show_folder()
        if not self.state.get("folder"):
            self.slides.set_active(False)
        elif path and not self.slides.get_active():
            self.slides.set_active(True)

    def on_every(self, row, _param):
        self.fresh()["every"] = list(appearance.EVERY)[row.get_selected()]
        self.state.pop("slot", None)
        self.save_and_apply()

    def fonts_group(self):
        g = Adw.PreferencesGroup()
        back = Gtk.Button(label=_("Back to the original"), halign=Gtk.Align.END, margin_top=12)
        back.connect("clicked", self.on_back)
        self.font_buttons = {}
        for key, title in FONTS:
            row = Adw.ActionRow(title=_(title))
            b = Gtk.FontDialogButton(dialog=Gtk.FontDialog(title=_(title)), valign=Gtk.Align.CENTER)
            b.set_font_desc(Pango.FontDescription.from_string(self.ui.get_string(key)))
            b.connect("notify::font-desc", self.on_font, key)
            row.add_suffix(b)
            g.add(row)
            self.font_buttons[key] = b
        size = Adw.SpinRow.new_with_range(*SIZES, SIZE_STEP)
        size.set_title(_("Text size"))
        size.set_subtitle(_("1.00 is the normal size. Large text in Settings, Accessibility sets 1.25."))
        size.set_digits(2)
        self.ui.bind("text-scaling-factor", size, "value", Gio.SettingsBindFlags.DEFAULT)
        g.add(size)
        g.add(back)
        return g

    def on_font(self, button, _param, key):
        desc = button.get_font_desc()
        if desc and desc.to_string() != self.ui.get_string(key):
            self.ui.set_string(key, desc.to_string())

    def on_back(self, _button):
        for key in appearance.FONT_KEYS:
            self.ui.reset(key)
        for key, b in self.font_buttons.items():
            b.set_font_desc(Pango.FontDescription.from_string(self.ui.get_string(key)))
        self.window.toast(_("Fonts and text size are back to EvenKeelOS's own."))
