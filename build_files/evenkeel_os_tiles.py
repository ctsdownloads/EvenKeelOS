"""Wheelhouse's look on every tab: a banner at the top, cards in a grid, and the way back from a page inside a tab."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402
from evenkeel_os_ui import N_, _  # noqa: E402

PAGE_WIDTH = 960
COLUMNS = 3
CARD_CHARS = 16                    # how wide a card's words may ask to be, so a row of cards fits
CHOICE_CHARS = 8                   # a choice button wraps its words past this, like Public place on two lines
WHEEL = "evenkeel-os-ships-wheel-symbolic"
# The word over a banner's title: which part of the ship the page is.
WHEELHOUSE = "Wheelhouse"
# Translators: a part of a ship, shown in capitals over the title of Updates and disk and Boot options.
ENGINE_ROOM = N_("Engine room")
# Translators: the lookout post at the top of a ship's mast, shown in capitals over Network safety and Shared folders.
CROWS_NEST = N_("Crow's nest")
CSS = b"""
.ek-screen { border-radius: 12px; }
.ek-banner { background: #12355b; color: #f4f1ea; border-radius: 20px; }
.ek-banner > box { padding: 24px 28px; }
.ek-banner .ek-banner-mark { min-width: 64px; min-height: 64px; border-radius: 18px;
  background: alpha(#f4f1ea, 0.16); color: #f4f1ea; }
.ek-banner .ek-kicker { font-size: 0.85em; font-weight: bold; letter-spacing: 2px; }
.ek-banner .ek-banner-title { font-size: 1.75em; font-weight: bold; }
.ek-banner .ek-sub { color: alpha(#f4f1ea, 0.9); }
.ek-banner .ek-wheel { color: #f4f1ea; opacity: 0.1; }
.ek-banner button { background: #f4f1ea; color: #12355b; font-weight: bold; min-height: 44px; padding: 0 22px; }
.ek-banner.ek-home { background: #1f6f68; }
.ek-banner.ek-public { background: #6b3f00; }
.ek-banner.ek-warn { background: #7a5600; }
.ek-tile { border-radius: 18px; }
.ek-tile > overlay > button, .ek-tile > overlay > .ek-body { padding: 18px; border-radius: 18px; background: none; }
.ek-tile .ek-mark { min-width: 48px; min-height: 48px; border-radius: 14px; background: alpha(currentColor, 0.08); }
.ek-tile.ek-small > overlay > button { padding: 14px 16px; }
.ek-tile.ek-small { background: alpha(currentColor, 0.06); box-shadow: none; }
.ek-tile.ek-navy { background: #12355b; color: #f4f1ea; }
.ek-tile.ek-navy .ek-mark { background: none; color: #2bb3a3; }
.ek-tile.ek-navy .dim-label { color: alpha(#f4f1ea, 0.85); opacity: 1; }
.ek-tile.ek-dashed { background: alpha(currentColor, 0.04); box-shadow: none;
  border: 2px dashed alpha(currentColor, 0.35); }
.ek-tile.ek-dashed.ek-over { border-color: @accent_color; background: alpha(@accent_color, 0.08); }
.ek-tile.ek-picked { box-shadow: inset 0 0 0 2px #12355b; }
.ek-tile.ek-missing { box-shadow: inset 0 0 0 2px #b7791f; }
.ek-tile.ek-missing .ek-mark { color: #b7791f; }
.ek-seg { background: alpha(currentColor, 0.08); border-radius: 12px; padding: 3px; }
.ek-seg button { background: none; border-radius: 10px; min-height: 40px; padding: 4px 6px; font-weight: 500; }
.ek-seg button:checked { background: #12355b; color: #f4f1ea; font-weight: bold; }
.ek-seg.ek-places button.ek-evenkeel-home:checked { background: #1f6f68; }
.ek-seg.ek-places button.ek-evenkeel-public:checked { background: #6b3f00; }
button.ek-outline { background: none; box-shadow: inset 0 0 0 2px alpha(currentColor, 0.4); }
button.ek-back { background: alpha(currentColor, 0.07); border-radius: 12px; min-height: 40px; padding: 0 14px;
  font-weight: 600; }
"""


class Page(Gtk.ScrolledWindow):
    """A tab's page: wider than a settings page, for a row of cards; parts are added to it in order."""

    def __init__(self):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22, margin_top=22, margin_bottom=28,
                           margin_start=24, margin_end=24)
        self.set_child(Adw.Clamp(child=self.box, maximum_size=PAGE_WIDTH, tightening_threshold=PAGE_WIDTH))
        self.add = self.box.append        # filled the way the other tabs' pages are


class Banner:
    """A page's coloured banner: an icon, the part of the ship, a title and a line; root is it, words takes a button."""

    def __init__(self, icon, kicker=WHEELHOUSE, title="", line=""):
        self.root = Gtk.Overlay(css_classes=["ek-banner"], overflow=Gtk.Overflow.HIDDEN)
        self.root.add_overlay(Gtk.Image(icon_name=WHEEL, pixel_size=140, halign=Gtk.Align.END, margin_end=28,
                                        valign=Gtk.Align.CENTER, can_target=False, css_classes=["ek-wheel"]))
        self.words = Gtk.Box(spacing=20)
        self.mark = Gtk.Image(icon_name=icon, pixel_size=34, halign=Gtk.Align.START, valign=Gtk.Align.CENTER,
                              css_classes=["ek-banner-mark"])
        self.words.append(self.mark)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True, valign=Gtk.Align.CENTER)
        text.append(Gtk.Label(label=(_(kicker) if kicker != WHEELHOUSE else kicker).upper(), xalign=0,
                              css_classes=["ek-kicker"]))
        self.title = Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["ek-banner-title"])
        self.line = Gtk.Label(label=line, xalign=0, wrap=True, css_classes=["ek-sub"])
        text.append(self.title)
        text.append(self.line)
        self.words.append(text)
        self.root.set_child(self.words)

    def colour(self, *names):
        """The banner's colour: none is navy, or ek-home, ek-public or ek-warn."""
        for name in ("ek-home", "ek-public", "ek-warn"):
            self.root.remove_css_class(name)
        for name in names:
            self.root.add_css_class(name)


class Screenshot(Gtk.Picture):
    """A screenshot shown whole with rounded corners, as wide as its card and as tall as that width needs."""

    def __init__(self, path):
        super().__init__(file=Gio.File.new_for_path(path), can_shrink=True, overflow=Gtk.Overflow.HIDDEN,
                         css_classes=["ek-screen"])

    def do_measure(self, orientation, for_size):
        art = self.get_paintable()
        wide, high = (art.get_intrinsic_width(), art.get_intrinsic_height()) if art else (0, 0)
        if orientation == Gtk.Orientation.HORIZONTAL:
            return 0, 0, -1, -1                 # takes the card's width, so it never pushes cards apart
        size = round(for_size * high / wide) if for_size >= 0 and wide else high
        return size, size, -1, -1


def icon_button(icon, tooltip, label, clicked, sensitive=True):
    """A small flat button showing only an icon; label says what it does to a screen reader."""
    b = Gtk.Button(icon_name=icon, tooltip_text=tooltip, valign=Gtk.Align.CENTER, css_classes=["flat"],
                   sensitive=sensitive)
    b.update_property([Gtk.AccessibleProperty.LABEL], [label])
    b.connect("clicked", lambda *_args: clicked())
    return b


def mark(icon):
    return Gtk.Image(icon_name=icon, pixel_size=24, halign=Gtk.Align.START, valign=Gtk.Align.CENTER,
                     css_classes=["ek-mark"])


class Tile(Gtk.Box):
    """A card: its icon, its name and a line under it; pressing it runs pressed. A switch or buttons are optional."""

    def __init__(self, icon, title, line="", pressed=None, style=()):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "ek-tile", *style])
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        if icon:
            self.body.append(mark(icon))
        self.name = Gtk.Label(label=title, xalign=0, wrap=True, max_width_chars=CARD_CHARS, css_classes=["heading"])
        self.line = Gtk.Label(label=line, xalign=0, wrap=True, max_width_chars=CARD_CHARS, visible=bool(line),
                              css_classes=["dim-label"])
        self.body.append(self.name)
        self.body.append(self.line)
        if pressed:
            self.press = Gtk.Button(child=self.body)
            self.press.connect("clicked", lambda *_args: pressed())
        else:       # nothing to press: only its words, and any switch or buttons it has
            self.body.add_css_class("ek-body")
        self.top = Gtk.Overlay(child=self.press if pressed else self.body)
        self.append(self.top)
        self.extra = None

    def set_subtitle(self, text):
        """The line under the name; the same call as a row's, so a tool's state shows on either."""
        self.line.set_label(text)
        self.line.set_visible(bool(text))

    def add_choices(self, row):
        """A row of choices along the bottom of the card, inside its edges."""
        row.set_margin_start(18)
        row.set_margin_end(18)
        row.set_margin_bottom(18)
        self.append(row)

    def corner(self, widget):
        """A switch or a button in the top right corner, on its own: pressing it doesn't press the card."""
        widget.set_halign(Gtk.Align.END)
        widget.set_valign(Gtk.Align.START)
        widget.set_margin_top(18)
        widget.set_margin_end(18)
        self.top.add_overlay(widget)
        return widget

    def button(self, label, clicked, style=("pill", "ek-act")):
        """A button under the words, on its own: pressing it doesn't press the card."""
        if self.extra is None:
            self.extra = Gtk.Box(spacing=8, margin_start=18, margin_end=18, margin_bottom=18)
            self.append(self.extra)
        b = Gtk.Button(label=label, css_classes=list(style), valign=Gtk.Align.CENTER)
        b.connect("clicked", lambda *_args: clicked())
        self.extra.append(b)
        return b


def grid(tiles, columns=COLUMNS):
    """Cards side by side, as many as fit up to columns, the rest under them; one under another when narrow."""
    g = Gtk.FlowBox(max_children_per_line=columns, min_children_per_line=1, homogeneous=True, column_spacing=14,
                    row_spacing=14, selection_mode=Gtk.SelectionMode.NONE)
    for t in tiles:
        g.append(t)
        g.get_last_child().set_focusable(False)       # the card's own buttons take the focus
    return g


def section(title, *parts, line=""):
    """A heading, a line under it if any, and its parts."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    if title:
        box.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["title-4"]))
    if line:
        box.append(Gtk.Label(label=line, xalign=0, wrap=True, css_classes=["dim-label"]))
    for part in parts:
        box.append(part)
    return box


def choices(names, picked, chose, style=()):
    """A row of buttons, one picked, like Home, Work or Public place; chose(index) on a press; row and buttons."""
    row = Gtk.Box(homogeneous=True, css_classes=["ek-seg", *style], valign=Gtk.Align.CENTER)
    buttons = []
    for n, name in enumerate(names):
        b = Gtk.ToggleButton(label=name, active=n == picked, group=buttons[0] if buttons else None)
        b.get_child().set_wrap(True)
        b.get_child().set_max_width_chars(CHOICE_CHARS)
        b.connect("toggled", lambda btn, i=n: btn.get_active() and chose(i))
        row.append(b)
        buttons.append(b)
    return row, buttons


def back(name, went_back):
    """The button at the top of a page inside a tab, back to the tab."""
    b = Gtk.Button(halign=Gtk.Align.START, css_classes=["ek-back"])
    inner = Gtk.Box(spacing=8)
    inner.append(Gtk.Image(icon_name="go-previous-symbolic"))
    inner.append(Gtk.Label(label=name))
    b.set_child(inner)
    b.connect("clicked", lambda *_args: went_back())
    return b
