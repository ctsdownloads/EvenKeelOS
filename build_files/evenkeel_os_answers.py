"""The answer screen: the tools and guide pages that best match what was typed in the search box, best first."""
import re
import string

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402
import evenkeel_os_tiles as tiles  # noqa: E402
from evenkeel_os_ui import N_, _  # noqa: E402

# Translators: your language's own small words for the search box to skip, with spaces between them; not word for word.
FILLER = N_("a an and are after at be but can cant can't do does doesnt doesn't dont don't for from get got how i im "
            "i'm in is isnt isn't it its it's me my not of on or please so some something the there this to too "
            "want was wont won't what when where why with")
MOST = 6        # answers shown at most
STEM = 4        # words this long match words they start, so update finds updates and broke finds broken
ICON = 28       # an answer's icon, in its 52-pixel square
# Chinese, Japanese, Thai and Khmer: written without spaces, so typed words are matched two letters at a time
NO_SPACES = re.compile("[\u0e00-\u0e7f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")
CSS = b"""
.ek-answer { padding: 16px 18px; }
.ek-answer .ek-mark { min-width: 52px; min-height: 52px; }
.ek-answer .ek-best { font-size: 0.85em; font-weight: bold; letter-spacing: 1px; color: @accent_color; }
"""


def words_of(text):
    return [w.strip(string.punctuation + "“”‘’«»¿¡") for w in text.lower().split()]


def typed_words(text):
    """The words typed that can match something: without punctuation, and without small words in either language."""
    filler = set(words_of(FILLER)) | set(words_of(_(FILLER)))
    return [piece for w in words_of(text) if w and w not in filler for piece in pieces(w)]


def pieces(word):
    """A word written without spaces, two letters at a time; any other word whole."""
    return [word[i:i + 2] for i in range(len(word) - 1)] or [word] if NO_SPACES.search(word) else [word]


def alike(typed, word):
    if NO_SPACES.search(typed):
        return typed in word
    return typed == word or (min(len(typed), len(word)) >= STEM and (word.startswith(typed) or typed.startswith(word)))


def score(words, title, rest):
    """Two for each typed word found in the title, one for each found only in the rest; 0 when none are found."""
    title, rest = words_of(title), words_of(rest)
    return sum(2 if any(alike(w, t) for t in title) else int(any(alike(w, r) for r in rest)) for w in words)


def best(found, name=str):
    """found: (score, answer) pairs; the best first, one per name, a third of the best score or more, MOST at most."""
    kept = {}
    for points, answer in sorted((f for f in found if f[0]), key=lambda f: -f[0]):
        kept.setdefault(name(answer), (points, answer))
    ranked = list(kept.values())
    return [answer for points, answer in ranked if points * 3 >= ranked[0][0]][:MOST]


class Answers:
    """The answer page: a heading, the best match marked, the other matches, and a line under them."""

    def __init__(self):
        self.page = tiles.Page()
        self.heading = Gtk.Label(xalign=0, wrap=True, css_classes=["title-2"])
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.footer = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        for part in (self.heading, self.list, self.footer):
            self.page.add(part)
        self.cards = []
        self.first = None       # what pressing Enter in the search box opens

    def show(self, answers):
        """answers: (icon, title, line, opened) for each, best first; none says so."""
        for old in self.cards:
            self.list.remove(old)
        self.heading.set_label(_("Here's what can help") if answers else _("Nothing matches those words"))
        self.footer.set_label(_("Not it? Try other words, or pick a tab above.") if answers else
                              _("Try other words, or pick a tab above."))
        # Translators: in capitals, a small label over the answer that best matches what was typed.
        best = _("BEST MATCH")
        self.cards = [card(*answer, kicker=best if n == 0 else "") for n, answer in enumerate(answers)]
        for c in self.cards:
            self.list.append(c)
        self.first = answers[0][3] if answers else None

    def open_first(self):
        if self.first:
            self.first()


def card(icon, title, line, opened, kicker=""):
    """One answer: its icon, its name and line, and an Open button; the best match has a kicker and a filled button."""
    box = Gtk.Box(spacing=14, css_classes=["card", "ek-tile", "ek-answer", *(["ek-picked"] if kicker else [])])
    mark = tiles.mark(icon)
    mark.set_pixel_size(ICON)
    box.append(mark)
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True, valign=Gtk.Align.CENTER)
    if kicker:
        words.append(Gtk.Label(label=kicker, xalign=0, wrap=True, css_classes=["ek-best"]))
    words.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["heading"]))
    words.append(Gtk.Label(label=line, xalign=0, wrap=True, visible=bool(line), css_classes=["dim-label"]))
    box.append(words)
    button = Gtk.Button(label=_("Open"), valign=Gtk.Align.CENTER,
                        css_classes=["pill", "ek-act" if kicker else "ek-outline"])
    button.update_property([Gtk.AccessibleProperty.LABEL], [_("Open {name}").format(name=title)])
    button.connect("clicked", lambda *_args: opened())
    box.append(button)
    return box
