"""Wheelhouse's navy top bar: the back arrow, the name, the search box, the tabs, and the bar for a tool left open."""
from dataclasses import dataclass

from evenkeel_os_gtk import Adw, Gtk
import evenkeel_os_answers as answers
from evenkeel_os_window_tools import TABS, answer_title, page_names, tr
from evenkeel_os_ui import _


@dataclass(eq=False)
class TopBar:
    window: Adw.ApplicationWindow

    def build(self, stack):
        """The navy top bar and its tabs, the pages under them, and the bar for a tool left open."""
        w = self.window
        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text=_("Back"), visible=False)
        self.back.connect("clicked", lambda *_args: w.go_back())
        brand = Gtk.Box(spacing=8, css_classes=["ek-brand"])
        brand.append(Gtk.Image(icon_name="evenkeel-os-ships-wheel-symbolic", pixel_size=22))
        self.brand_name = Gtk.Label(label=_("Wheelhouse"), css_classes=["heading"])
        brand.append(self.brand_name)
        self.search = Gtk.SearchEntry(placeholder_text=_("Search or ask, like “my disk is full”"), hexpand=True)
        self.search.connect("search-changed", self.on_search)
        self.search.connect("activate", lambda *_args: w.answers.open_first())
        top = Adw.HeaderBar(title_widget=Adw.Clamp(child=self.search, maximum_size=560, hexpand=True),
                            css_classes=["ek-top", "ek-search"])
        top.pack_start(self.back)
        top.pack_start(brand)
        content = Adw.ToolbarView(content=stack)
        content.add_top_bar(top)
        content.add_top_bar(self.tab_bar())
        self.waiting = Adw.Banner(button_label=_("Show"))     # a tool is open while another page is shown
        self.waiting.connect("button-clicked", lambda *_args: w.show_tool())
        content.add_top_bar(self.waiting)
        # A narrow window: the name leaves room for the search box.
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 900sp"))
        narrow.add_setter(self.brand_name, "visible", False)
        w.add_breakpoint(narrow)
        chips, least = w.home.narrow(self.brand_name)
        for bp, rows in ((chips, w.narrow_rows), (least, w.narrow_rows + w.narrowest_rows)):
            for row in rows:
                bp.add_setter(row, "orientation", Gtk.Orientation.VERTICAL)
            w.add_breakpoint(bp)
        return content

    def tab_bar(self):
        """A tab for each page, in a row that scrolls sideways when the window is too narrow for all of them."""
        row = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER)
        self.tabs = {}
        for key, _name, icon, _parts in TABS:
            tab = Gtk.ToggleButton(child=Adw.ButtonContent(icon_name=icon, label=page_names()[key]),
                                   css_classes=["ek-tab"])
            tab.connect("clicked", self.on_tab, key)
            self.tabs[key] = tab
            row.append(tab)
        self.tab_scroll = Gtk.ScrolledWindow(child=row, hexpand=True, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                             propagate_natural_height=True)
        self.more = Gtk.Button(icon_name="go-next-symbolic", tooltip_text=_("More pages"), visible=False,
                               valign=Gtk.Align.CENTER, css_classes=["circular"])
        self.more.connect("clicked", self.on_more)
        self.tab_scroll.get_hadjustment().connect("changed", self.on_tabs_resized)
        bar = Gtk.Box(spacing=6, css_classes=["ek-top", "ek-tabs"])
        bar.append(self.tab_scroll)
        bar.append(self.more)
        return bar

    def on_more(self, _button):
        """Scroll the tabs one width along, and back to the start from the end."""
        adj = self.tab_scroll.get_hadjustment()
        end = adj.get_upper() - adj.get_page_size()
        adj.set_value(0 if adj.get_value() >= end else min(end, adj.get_value() + adj.get_page_size()))

    def on_tabs_resized(self, adj):
        """The arrow shows only while some tabs don't fit."""
        self.more.set_visible(adj.get_upper() > adj.get_page_size() + 1)

    def mark_tab(self, key):
        """Light the tab of the page shown (none for the search results); the others go dark."""
        for k, tab in self.tabs.items():
            tab.set_active(k == key)

    def on_tab(self, _button, key):
        self.window.open_tab(key)

    def on_search(self, entry):
        w = self.window
        if not entry.get_text().strip():
            w.answers.first = None       # Enter in an empty box opens nothing
            if w.stack.get_visible_child_name() == "search":
                w.open_tab(w.last_tab)
            return
        words = answers.typed_words(entry.get_text())
        found = answers.best([(t.score(words), t) for t in w.tools], lambda t: t.title)    # a tool on two tabs once
        w.answers.show([(t.icon, answer_title(t), tr(t.about), lambda t=t: w.activate_tool(t)) for t in found])
        self.back.set_visible(False)
        w.show_page("search")
        w.show_waiting()
