"""Wheelhouse's tabs built from the tools list: each tab's own sections, then its tools as cards or rows."""
from evenkeel_os_gtk import Adw, GObject, Gtk
import evenkeel_os_boot_page as boot_page
import evenkeel_os_help_page as help_page
import evenkeel_os_history_page as history_page
import evenkeel_os_home as home_page
import evenkeel_os_letin_page as letin_page
import evenkeel_os_look_page as look_page
import evenkeel_os_panel_words as panel_words
import evenkeel_os_tiles as tiles
from evenkeel_os_window_tools import TABS, page_names, tr
from evenkeel_os_ui import _

BOTH_WAYS = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
CARD_LOOKS = ("small", "navy")      # the looks with a style of their own
WIDE_COLUMNS = 4                    # cards in a row on Apps, and of small cards anywhere


class ToolCards:
    def __init__(self, window):
        self.window = window
        self.subtitles = {}          # a Tool's key -> its rows, for rows whose text shows the current state
        self.setup_row = None        # Setup checklist under Quick fixes, shown once setup is done

    def page(self, key):
        """A tab's page: each of its parts in turn, with its sections and cards."""
        page = tiles.Page()
        for part in next(parts for k, _name, _icon, parts in TABS if k == key):
            self.page_start(part, page)
            self.tool_groups(part, page)
            self.page_end(part, page)
        return page

    def page_start(self, key, page):
        """The sections a page has above its cards."""
        w = self.window
        starts = {"home": self.home_start, "apps": w.apps.fill, "updates": w.updates.fill_updates,
                  "disk": w.updates.fill_disk, "network": w.network.fill, "sharing": w.sharing.fill,
                  "look": w.look.fill, "help": w.help.fill}
        if key in starts:
            starts[key](page)

    def home_start(self, page):
        self.window.home.fill(page)
        self.window.home.show_layout(look_page.current_layout())

    def tool_groups(self, key, page):
        """The page's tools, a heading for each group: rows on Home, cards on the other tabs."""
        groups = {}
        for tool in self.window.tools:
            if tool.page == key and self.has_card(tool):
                groups.setdefault(tool.group, []).append(tool)
        for n, (group, tools) in enumerate(groups.items(), 1):
            if key == "home":
                g = Adw.PreferencesGroup(title=_(group))
                for tool in tools:
                    g.add(self.row(tool))
                page.add(g)
                continue
            cards = (self.window.first_cards.get(key, []) if n == 1 else []) + [self.tile(t) for t in tools] + (
                self.window.last_cards.get(key, []) if n == len(groups) else [])
            wide = key == "apps" or any(t.look == "small" for t in tools)
            page.add(tiles.section(_(group), tiles.grid(cards, WIDE_COLUMNS if wide else tiles.COLUMNS)))

    def has_card(self, tool):
        """Whether a tool gets a card or row of its own: not the ones a page shows its own way."""
        return tool.page != "disk" and tool.look != "own" and (
            not panel_words.section_page(tool.action) or tool.action in panel_words.DETAIL_CARDS)

    def page_end(self, key, page):
        """The sections a page has below its cards."""
        if key == "home":
            self.window.home.footer(page)

    def row(self, tool):
        r = Adw.ActionRow(title=tr(tool.title), subtitle=tr(tool.about), activatable=True)
        r.add_prefix(Gtk.Image.new_from_icon_name(tool.icon))
        r.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        r.connect("activated", lambda *_args: self.window.activate_tool(tool))
        if tool.key:
            self.subtitles.setdefault(tool.key, []).append(r)
        if tool.title == home_page.SETUP:
            self.setup_row = r
            r.set_visible(False)        # until setup is done: Home's Finish setting up has it till then
        return r

    def tile(self, tool):
        """A tool's card: its icon, name and line; pressing it starts the tool."""
        topic = isinstance(tool.action, str) and tool.action.startswith("guide")     # the guide's: names only
        card = tiles.Tile(tool.icon, tr(tool.title), "" if topic else tr(tool.about),
                          lambda: self.window.activate_tool(tool),
                          (f"ek-{tool.look}",) if tool.look in CARD_LOOKS else ())
        if tool.key:
            self.subtitles.setdefault(tool.key, []).append(card)
        if tool.action == "webcam":
            webcam = self.window.webcam
            webcam.card = card
            switch = card.corner(Gtk.Switch(sensitive=False))
            switch.update_property([Gtk.AccessibleProperty.LABEL], [tr(tool.title)])
            for name in ("active", "sensitive"):
                webcam.switch.bind_property(name, switch, name, BOTH_WAYS)
        return card

    def find(self, title):
        return next(t for t in self.window.tools if t.title == title)

    def show_status(self, key, text):
        for r in self.subtitles.get(key, []):
            r.set_subtitle(text)

    def detail_page(self, name, banner, parts):
        """A page inside a tab: back to the tab at the top, its banner, then its parts."""
        page = tiles.Page()
        tab = panel_words.DETAIL_TAB[name]
        page.add(tiles.back(page_names()[tab], lambda: self.window.open_tab(tab)))
        page.add(banner.root)
        for part in parts:
            page.add(part)
        self.window.stack.add_named(page, name)

    def detail_pages(self):
        w = self.window
        boot = boot_page.BootOptions(w)
        w.show_boot = boot.show_boot
        self.detail_page("boot", tiles.Banner("preferences-other-symbolic", tiles.ENGINE_ROOM, _("Boot options"),
                                              _(boot_page.LINE)), boot.groups)
        self.detail_page("ports", tiles.Banner("security-high-symbolic", tiles.CROWS_NEST, _("Apps and ports let in"),
                                               _(letin_page.LINE)), [w.network.let_in.group])
        self.history = history_page.HistoryPage()
        self.detail_page("history", tiles.Banner("view-list-symbolic", tiles.ENGINE_ROOM, _("What updated"),
                                                 _(history_page.LINE)), [self.history.box])
        camera = next(t for t in w.tools if t.action == "webcam")
        self.detail_page("webcam", tiles.Banner(camera.icon, tiles.WHEELHOUSE, tr(camera.title), tr(camera.about)),
                         [w.webcam.group])
        for name, (group, line) in zip(("dark", "slides", "fonts"), w.yours.pages, strict=True):
            t = next(t for t in w.tools if t.action == name)
            self.detail_page(name, tiles.Banner(t.icon, tiles.WHEELHOUSE, tr(t.title), line or tr(t.about)), [group])
        self.detail_page("terminal", tiles.Banner("utilities-terminal-symbolic", tiles.WHEELHOUSE,
                                                  _("Prefer the terminal?"), _(help_page.TERMINAL_LINE)),
                         [w.help.terminal_list()])
