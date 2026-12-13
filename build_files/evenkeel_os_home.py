"""Wheelhouse's Home tab: the sea at dawn with how the computer is doing, setup, and a card for each part."""
import math
from typing import NamedTuple

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Graphene, Gsk, Gtk  # noqa: E402
import evenkeel_os_boot_page as boot_page  # noqa: E402
import evenkeel_os_network as net  # noqa: E402
import evenkeel_os_tiles as tiles  # noqa: E402
from evenkeel_os_paths import TOOLS_PROGRAM  # noqa: E402
from evenkeel_os_ui import N_, _, day_text, human  # noqa: E402

SETUP = "Setup checklist"        # the tool shown as Finish setting up until setup is done
SCENE_WIDTH, SCENE_HEIGHT = 944, 360      # the size the scene is drawn for; it fills the hero and is cropped
HERO_HEIGHT = 360
DIAL_SIZE = 104
DIAL_RADIUS = 62 / 75                      # of half the dial, as drawn in the design
DIAL_LINE = 12 / 75
DIAL_MS = 1100
RISE_MS = 450
RISE_STEP_MS = 50
RISE_FROM = 10
CARD_COLUMNS = 3
CARD_CHARS = 20                            # how wide a card's words may ask to be, so three cards fit a row
CHIPS_IN_A_ROW = 860                       # the window width the three chips and the button need side by side
DIAL_ROOM = 560                            # narrower than this, the title gets the dial's room
CHIPS = ("software-update-available-symbolic", "drive-harddisk-symbolic", "network-wireless-symbolic")
TEAL, AMBER, TRACK = "#2bb3a3", "#f0b44c", "rgba(255,255,255,0.18)"
# The scene in front of the sky, back to front: the sun, the sea, three waves, the sun on the water and a sailboat.
SCENE = [("#ffdca6", "M 666 292 A 46 46 0 0 0 574 292 A 46 46 0 0 0 666 292 Z"),
         ("#14395a", "M0 292 H944 V360 H0Z"),
         ("#103152", "M0 300 C120 294 220 306 340 300 S560 292 700 300 S880 306 944 300 V360 H0Z"),
         ("#0c2846", "M0 318 C140 310 260 324 400 316 S640 308 780 318 S900 324 944 318 V360 H0Z"),
         ("#09203a", "M0 338 C160 330 300 344 460 336 S700 330 820 338 S920 342 944 338 V360 H0Z"),
         ("rgba(255,220,166,0.6)", "M574 298 h92 v2 h-92Z M590 306 h60 v2 h-60Z M602 314 h36 v2 h-36Z "
                                   "M611 322 h18 v2 h-18Z"),
         ("#0a2140", "M430 290 h70 l-10 9 h-52z M462 290 v-44 l24 40 z M460 290 v-36 l-20 34 z")]
CSS = b"""
.ek-hero { border-radius: 24px; color: #ffffff;
  background-image: radial-gradient(ellipse 50% 50% at 66% 80%, alpha(#ffe3b3, 0.9), alpha(#ffe3b3, 0)),
                    linear-gradient(to bottom, #0a2140, #1b4a6b 42%, #d39466 70%, #f6c98f 82%); }
.ek-hero-words { padding: 34px 38px;
  background-image: linear-gradient(to right, alpha(#0a2140, 0.85), alpha(#0a2140, 0.25) 42%, alpha(#0a2140, 0) 62%); }
.ek-hero-label { color: #8fe0d4; font-weight: bold; font-size: 0.9em; letter-spacing: 2px; }
.ek-hero-title { font-size: 3.1em; font-weight: bold; }
.ek-hero-line { color: #e6edf5; }
.ek-dial { min-width: 132px; min-height: 132px; border-radius: 28px; background: alpha(#0a2140, 0.45);
  border: 1px solid alpha(#ffffff, 0.22); }
.ek-dial image { color: #ffffff; }
.ek-chip { background: alpha(#0a2140, 0.45); border: 1px solid alpha(#ffffff, 0.25); border-radius: 999px;
  padding: 8px 14px; font-weight: 600; }
.ek-chip image { color: #2bb3a3; }
.ek-hero button.ek-go { background: #ffffff; color: #0a2140; font-weight: bold; min-height: 48px; padding: 0 26px; }
.ek-hero.ek-warn .ek-hero-words { background-image: linear-gradient(to right, alpha(#4a2c00, 0.92),
  alpha(#4a2c00, 0.45) 50%, alpha(#4a2c00, 0.1)); }
.ek-hero.ek-warn .ek-dial image, .ek-hero.ek-warn .ek-chip image { color: #f0b44c; }
.ek-setup { border-radius: 18px; padding: 14px 18px; }
.ek-mark { min-width: 44px; min-height: 44px; border-radius: 14px; background: alpha(currentColor, 0.08); }
.ek-card { border-radius: 18px; padding: 18px; }
.ek-card button.ek-open { padding: 0; background: none; }
button.ek-act { background: #12355b; color: #f4f1ea; font-weight: 600; }
.ek-card-value { font-size: 1.4em; font-weight: bold; }
"""


class Hero(NamedTuple):
    """What the top of Home says: a short label, a title, a line, its button (action, name) and if it needs you."""

    label: str
    title: str
    line: str
    button: tuple
    warn: bool


def update_button(s):
    """The next step for updates, the same on Home and on Updates and disk: (action, name)."""
    if s["staged"]:
        return ("restart", N_("Restart now"))
    if s["paused"]:
        return ("updates", N_("Resume now"))
    if not s["on"]:
        return ("updates", N_("Turn on"))
    return ("update", N_("Update now"))


def hero_words(s):
    """The most important thing about the computer now, from the state read: one at a time."""
    if s["staged"]:
        return Hero("", _("A new version is ready"), _("It starts when you restart the computer."),
                    update_button(s), warn=False)
    if s["paused"]:
        return Hero("", _("Automatic updates are paused until {day}").format(day=day_text(s["paused"])),
                    _("After an undo, so the same update doesn't come straight back. They turn back on by "
                      "themselves."), update_button(s), warn=True)
    if not s["on"]:
        return Hero("", _("Automatic updates are off"), _("Nothing updates until you run System Update."),
                    update_button(s), warn=True)
    if s["boot_low"]:
        return Hero("", _("The startup partition is nearly full"), _("It has less room than one new version needs."),
                    ("boot-space", N_("Details")), warn=True)
    return Hero(_("All good"), _("Your computer is in good shape"), "", update_button(s), warn=False)


def run_action(w, action):
    """What a button named by update_button (or Home's Details) does; w is Wheelhouse's window."""
    if action == "restart":
        if not boot_page.restart_now():
            w.toast(_(boot_page.RESTART_FAILED))
    elif action == "updates":
        w.run_tool(N_("Automatic updates"), [TOOLS_PROGRAM, "updates"])
    elif action == "boot-space":
        w.run_tool(N_("Startup partition"), [TOOLS_PROGRAM, "boot-space"])
    else:
        w.activate_tool(next(t for t in w.tools if t.command == "evenkeel-os-update"))


def updates_words(s):
    """A few words on automatic updates, for the chip and the Updates card."""
    if s["staged"]:
        return _("A new version is ready")
    if s["paused"]:
        return _("Updates paused")
    return _("Automatic updates on") if s["on"] else _("Updates off")


def place_words(here):
    """Where this computer is, for the chip, and the Network safety card's title."""
    if here is None:
        return (_("Not connected"),) * 2
    return {net.HOME: (_("On a Home network"), _("Home network")),
            net.WORK: (_("On a Work network"), _("Work network")),
            net.PUBLIC: (_("In a Public place"), _("Public place"))}.get(here, (_("Another firewall setting"),) * 2)


def colour(text):
    c = Gdk.RGBA()
    c.parse(text)
    return c


def arc(cx, cy, r, value):
    """A ring's path, from the top and clockwise, around value of the way (1: all the way)."""
    if value >= 1:
        return Gsk.Path.parse(f"M {cx} {cy - r} A {r} {r} 0 1 1 {cx} {cy + r} A {r} {r} 0 1 1 {cx} {cy - r}")
    turn = 2 * math.pi * value
    x, y = cx + r * math.sin(turn), cy - r * math.cos(turn)
    return Gsk.Path.parse(f"M {cx} {cy - r} A {r} {r} 0 {int(turn > math.pi)} 1 {x:.2f} {y:.2f}")


class Sea(Gtk.Widget):
    """The scene in front of the sky (the sky is the hero's CSS), covering the hero and cropped, kept centred."""

    def do_snapshot(self, snapshot):
        width, height = self.get_width(), self.get_height()
        k = max(width / SCENE_WIDTH, height / SCENE_HEIGHT)
        snapshot.translate(Graphene.Point().init((width - SCENE_WIDTH * k) / 2, (height - SCENE_HEIGHT * k) / 2))
        snapshot.scale(k, k)
        for paint, shape in SCENE:
            snapshot.append_fill(Gsk.Path.parse(shape), Gsk.FillRule.WINDING, colour(paint))


class Dial(Gtk.Widget):
    """A ring that fills, teal when all is well and amber when something needs you."""

    def __init__(self):
        super().__init__(width_request=DIAL_SIZE, height_request=DIAL_SIZE, halign=Gtk.Align.CENTER,
                         valign=Gtk.Align.CENTER)
        self.value = 0.0
        self.warn = False

    def do_snapshot(self, snapshot):
        width, height = self.get_width(), self.get_height()
        half = min(width, height) / 2
        stroke = Gsk.Stroke.new(half * DIAL_LINE)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        snapshot.append_stroke(arc(width / 2, height / 2, half * DIAL_RADIUS, 1), stroke, colour(TRACK))
        if self.value > 0:
            snapshot.append_stroke(arc(width / 2, height / 2, half * DIAL_RADIUS, self.value), stroke,
                                   colour(AMBER if self.warn else TEAL))


def animations_on():
    """False when GNOME's Reduce Animation is on: then nothing on Home moves."""
    return Gtk.Settings.get_default().get_property("gtk-enable-animations")


class Home:
    """Home's parts; window is Wheelhouse's window (its tools, its tabs, and where the state comes from)."""

    def __init__(self, window):
        self.window = window
        self.action = ""
        self.cards = []
        self.moved = False

    def fill(self, page):
        """The hero, Finish setting up and the cards, at the top of Home."""
        page.add(self.hero())
        page.add(self.setup_tile())
        page.add(self.card_grid())

    def footer(self, page):
        row = Gtk.Box(spacing=8)
        row.append(Gtk.Image(icon_name="help-about-symbolic"))
        row.append(Gtk.Label(label=_("Stuck? Help has step-by-step guides and a way to send problem details to your "
                                     "helper."), wrap=True, xalign=0, hexpand=True, css_classes=["dim-label"]))
        page.add(row)

    def narrow(self, brand):
        """For the window: when narrow the chips go one under another; narrower still, the dial goes."""
        chips = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-width: {CHIPS_IN_A_ROW}sp"))
        least = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-width: {DIAL_ROOM}sp"))
        for bp in (chips, least):       # only one breakpoint applies at a time, so each hides the brand's name too
            bp.add_setter(brand, "visible", False)
            bp.add_setter(self.chips, "orientation", Gtk.Orientation.VERTICAL)
        for widget, name, value in ((self.dial_box, "visible", False),
                                    (self.bottom, "orientation", Gtk.Orientation.VERTICAL),
                                    (self.button, "halign", Gtk.Align.START),
                                    (self.tile, "orientation", Gtk.Orientation.VERTICAL),
                                    (self.go, "halign", Gtk.Align.START)):
            least.add_setter(widget, name, value)
        return chips, least

    def hero(self):
        frame = Gtk.Grid(css_classes=["ek-hero"], overflow=Gtk.Overflow.HIDDEN, height_request=HERO_HEIGHT)
        frame.attach(Sea(hexpand=True, vexpand=True), 0, 0, 1, 1)       # the words go in the same place, on top
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["ek-hero-words"])
        top = Gtk.Box(spacing=24, vexpand=True, valign=Gtk.Align.START)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, hexpand=True)
        self.label = Gtk.Label(xalign=0, css_classes=["ek-hero-label"])
        self.title = Gtk.Label(xalign=0, wrap=True, max_width_chars=22, css_classes=["ek-hero-title"])
        self.line = Gtk.Label(xalign=0, wrap=True, max_width_chars=48, css_classes=["ek-hero-line"])
        for w in (self.label, self.title, self.line):
            text.append(w)
        top.append(text)
        self.dial_box = self.dial()
        top.append(self.dial_box)
        words.append(top)
        bottom = self.bottom = Gtk.Box(spacing=10)
        self.chips = Gtk.Box(spacing=10, hexpand=True, valign=Gtk.Align.END)
        self.updates_chip, self.disk_chip, self.place_chip = (self.chip(self.chips, icon) for icon in CHIPS)
        bottom.append(self.chips)
        self.button = Gtk.Button(css_classes=["pill", "ek-go"], valign=Gtk.Align.END, visible=False)
        self.button.connect("clicked", self.on_button)
        bottom.append(self.button)
        words.append(bottom)
        frame.attach(words, 0, 0, 1, 1)
        self.frame = frame
        return frame

    def dial(self):
        box = Gtk.Overlay(css_classes=["ek-dial"], valign=Gtk.Align.START)
        self.ring = Dial()
        box.set_child(self.ring)
        self.mark = Gtk.Image(icon_name="object-select-symbolic", pixel_size=44)
        box.add_overlay(self.mark)
        return box

    @staticmethod
    def chip(box, icon):
        chip = Gtk.Box(spacing=8, css_classes=["ek-chip"], halign=Gtk.Align.START)
        chip.append(Gtk.Image(icon_name=icon))
        words = Gtk.Label()
        chip.append(words)
        box.append(chip)
        return words

    def setup_tile(self):
        tile = self.tile = Gtk.Box(spacing=14, css_classes=["card", "ek-setup"])
        tile.append(tiles.mark("checkbox-checked-symbolic"))
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        words.append(Gtk.Label(label=_("Finish setting up"), xalign=0, wrap=True, css_classes=["heading"]))
        words.append(Gtk.Label(label=_("Codecs, disk unlock, apps and Webcam Control"), xalign=0, wrap=True,
                               css_classes=["dim-label"]))
        tile.append(words)
        go = self.go = Gtk.Button(label=_("Continue"), valign=Gtk.Align.CENTER, css_classes=["pill", "ek-act"])
        go.connect("clicked", lambda *_args: self.start_tool(SETUP))
        tile.append(go)
        return tile

    def card_grid(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.append(Gtk.Label(label=_("Your computer"), xalign=0, css_classes=["title-4"]))
        grid = Gtk.FlowBox(max_children_per_line=CARD_COLUMNS, min_children_per_line=1, homogeneous=True,
                           column_spacing=14, row_spacing=14 - RISE_FROM, selection_mode=Gtk.SelectionMode.NONE)
        self.updates_card = self.card(grid, "updates", _("Updates"), "software-update-available-symbolic")
        self.disk_card = self.card(grid, "updates", _("Disk"), "drive-harddisk-symbolic",
                                   (_("Free up space"), "Free up disk space"))
        self.place_card = self.card(grid, "network", _("Network safety"), "network-wireless-symbolic")
        apps = self.card(grid, "apps", _("Apps"), "view-app-grid-symbolic", (_("Get apps"), "Get apps"))
        apps[0].set_label(_("Get or add apps"))
        apps[1].set_label(_("Or drop an .rpm, .deb, .exe or .msi on the Apps page"))
        self.share_card = self.card(grid, "sharing", _("Shared folders"), "folder-remote-symbolic")
        self.share_card[1].set_label(_("Share folders with computers at home"))
        self.look_card = self.card(grid, "look", _("Look and feel"), "applications-graphics-symbolic")
        self.look_card[1].set_label(_("Layout, dark style, wallpaper and text size"))
        box.append(grid)
        box.connect("map", lambda *_args: self.move())
        return box

    def card(self, grid, tab, name, icon, button=None):
        """One card: its name opens its tab; the value and line under it are filled in later."""
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card", "ek-card"],
                       opacity=0 if animations_on() else 1, margin_bottom=RISE_FROM)
        head = Gtk.Box(spacing=12)
        head.append(tiles.mark(icon))
        head.append(Gtk.Label(label=name, xalign=0, hexpand=True, wrap=True, max_width_chars=CARD_CHARS,
                              css_classes=["heading"]))
        head.append(Gtk.Image(icon_name="go-next-symbolic"))
        opens = Gtk.Button(child=head, tooltip_text=_("Open {name}").format(name=name), css_classes=["ek-open"])
        opens.connect("clicked", lambda *_args: self.window.open_tab(tab))
        card.append(opens)
        value = Gtk.Label(xalign=0, wrap=True, max_width_chars=CARD_CHARS, css_classes=["ek-card-value"])
        line = Gtk.Label(xalign=0, wrap=True, max_width_chars=CARD_CHARS, vexpand=True, valign=Gtk.Align.START,
                         css_classes=["dim-label"])
        card.append(value)
        card.append(line)
        if button:
            go = Gtk.Button(label=button[0], halign=Gtk.Align.START, css_classes=["pill", "ek-act"])
            go.connect("clicked", lambda *_args, title=button[1]: self.start_tool(title))
            card.append(go)
        grid.append(card)
        grid.get_child_at_index(len(self.cards)).set_focusable(False)       # the card's buttons take the focus
        self.cards.append(card)
        return value, line

    def start_tool(self, title):
        """Start the tool with this title, as its row would."""
        self.window.activate_tool(next(tool for tool in self.window.tools if tool.title == title))

    def on_button(self, _button):
        """The button on the top of Home: what it does depends on what Home is showing."""
        run_action(self.window, self.action)

    def show(self, s):
        """Fill in what the state read says: the hero, its chips, the Updates and Disk cards, and setup's row."""
        self.tile.set_visible(not s["setup_done"])
        hero = hero_words(s)
        self.label.set_label(hero.label.upper())
        self.label.set_visible(bool(hero.label))
        self.title.set_label(hero.title)
        self.line.set_label(hero.line)
        self.line.set_visible(bool(hero.line))
        self.action, name = hero.button
        self.button.set_label(_(name))
        self.button.set_visible(True)
        self.frame.remove_css_class("ek-warn")
        if hero.warn:
            self.frame.add_css_class("ek-warn")
        self.mark.set_from_icon_name("emblem-important-symbolic" if hero.warn else "object-select-symbolic")
        updates = updates_words(s)
        self.updates_chip.set_label(updates)
        self.updates_card[0].set_label(updates)
        self.updates_card[1].set_label(" ".join(
            ([_("This version is from {when}.").format(when=s["since"])] if s["since"] else []) +
            [_("Undo is below, under Quick fixes, if you need it.")]))
        d, mb = s["disk"], 1_000_000
        free = _("{size} free").format(size=human(d.free // mb))
        self.disk_chip.set_label(free)
        self.disk_card[0].set_label(free)
        self.disk_card[1].set_label(_("{used} of {total} used").format(used=human(d.used // mb),
                                                                      total=human(d.total // mb)))
        self.ring.warn = hero.warn
        self.ring.queue_draw()

    def show_network(self, here, name):
        """The network chip and card: the place the connected network is in, and its name."""
        chip, title = place_words(here)
        self.place_chip.set_label(chip)
        self.place_card[0].set_label(title)
        self.place_card[1].set_label(name or _("Connect to a network to see it here."))

    def show_sharing(self, title):
        """The Shared folders card says what its tab's banner says."""
        self.share_card[0].set_label(title)

    def show_layout(self, key):
        self.look_card[0].set_label(_("Windows-style layout") if key == "windows" else _("Standard layout"))

    def move(self):
        """When Home first shows: the dial fills and the cards rise in; with Reduce Animation on, nothing moves."""
        if self.moved:
            return
        self.moved = True
        if not animations_on():
            self.set_dial(1.0)
            for card in self.cards:
                card.set_opacity(1)
            return
        self.animate(self.ring, DIAL_MS, self.set_dial)
        for n, card in enumerate(self.cards):
            GLib.timeout_add(n * RISE_STEP_MS, self.rise, card)

    def set_dial(self, value):
        self.ring.value = value
        self.ring.queue_draw()

    def rise(self, card):
        def step(value):
            card.set_opacity(value)
            below = round(RISE_FROM * (1 - value))
            card.set_margin_top(below)            # the card moves down, keeping its size, so nothing else moves
            card.set_margin_bottom(RISE_FROM - below)
        self.animate(card, RISE_MS, step)
        return False

    @staticmethod
    def animate(widget, ms, step):
        target = Adw.CallbackAnimationTarget.new(step)
        Adw.TimedAnimation(widget=widget, value_from=0, value_to=1, duration=ms, target=target,
                           easing=Adw.Easing.EASE_OUT_CUBIC).play()
