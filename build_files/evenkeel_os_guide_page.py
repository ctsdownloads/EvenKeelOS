"""New to EvenKeelOS in Wheelhouse: the guide's topics, their numbered steps, and Show me buttons."""
from evenkeel_os_gtk import Adw, Gtk
import evenkeel_os_guide as guide
import evenkeel_os_jobs as jobs
import evenkeel_os_panel_words as panel_words
import evenkeel_os_tiles as tiles
from evenkeel_os_ui import _


def banner(title, text):
    g = Adw.PreferencesGroup()
    g.add(tiles.Banner("help-about-symbolic", tiles.WHEELHOUSE, title, text).root)
    return g


class GuidePages:
    """The guide's pages in Wheelhouse's stack; window goes to pages, toasts, and starts Settings (start)."""

    def __init__(self, window, tab_names, start):
        self.window, self.tab_names, self.start = window, tab_names, start
        self.hide = Gtk.CheckButton(label=_("Don't show this again at login"), visible=False, margin_top=12)
        self.hide.connect("toggled", self.on_hide)

    def add_to(self, stack):
        """The guide: a list of topics, and a page of numbered steps for each. Show me opens what a step names."""
        home = Adw.PreferencesPage()
        home.add(banner(_(guide.TITLE), _(guide.INTRO)))
        g = Adw.PreferencesGroup()
        for key, title, icon, about, _articles in guide.TOPICS:
            row = Adw.ActionRow(title=_(title), subtitle=_(about), activatable=True)
            row.add_prefix(Gtk.Image.new_from_icon_name(icon))
            row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
            row.connect("activated", lambda *_, k=key: self.window.go(f"guide-{k}"))
            g.add(row)
        home.add(g)
        stack.add_named(home, "guide")
        for key, title, _icon, about, articles in guide.TOPICS:
            page = Adw.PreferencesPage()
            # Translators: adds the final full stop to a short description of a guide topic.
            page.add(banner(_(title), _("{summary}.").format(summary=_(about))))
            for heading, steps in articles:
                g = Adw.PreferencesGroup(title=_(heading))
                for n, (text, show) in enumerate(steps, 1):
                    row = Adw.ActionRow(title=_(text), title_lines=0)
                    row.add_prefix(Gtk.Label(label=f"{n}", width_chars=2, css_classes=["heading", "dim-label"]))
                    if show:
                        b = Gtk.Button(label=_("Show me"), valign=Gtk.Align.CENTER)
                        b.update_property([Gtk.AccessibleProperty.LABEL],
                                          [_("Show me: {target}").format(target=self.target(show))])
                        b.connect("clicked", lambda *_, s=show: self.on_show_me(s))
                        row.add_suffix(b)
                    g.add(row)
                page.add(g)
            if key == guide.WELCOME:
                g = Adw.PreferencesGroup()
                more = Adw.ActionRow(title=_("The full guide"), subtitle=_("How to do things, step by step"),
                                     activatable=True)
                more.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
                more.connect("activated", lambda *_args: self.window.go("guide"))
                g.add(more)
                g.add(self.hide)
                page.add(g)
            stack.add_named(page, f"guide-{key}")

    def target(self, show):
        """What a Show me button opens, in words: a tab, a guide topic, or Settings."""
        kind, _sep, key = show.partition(":")
        if kind == "page":
            return self.tab_names[panel_words.DETAIL_TAB.get(key, key)]
        if kind == "topic":
            return _(guide.topic(key)[1])
        return _("Settings")

    def on_show_me(self, show):
        kind, _sep, key = show.partition(":")
        if kind == "settings":
            if not self.start(["gnome-control-center", key]):
                self.window.toast(_("Settings didn't open."))
        else:
            self.window.go(key if kind == "page" else f"guide-{key}")

    def on_hide(self, button):
        try:
            if button.get_active():
                jobs.remember(jobs.GUIDE_HIDDEN)
            else:
                jobs.GUIDE_HIDDEN.unlink(missing_ok=True)
        except OSError:
            self.window.toast(_("That couldn't be saved."))
