"""The EvenKeelOS Wheelhouse window: every EvenKeelOS tool, on pages in one window."""
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402
import evenkeel_os_boot_page as boot_page  # noqa: E402
import evenkeel_os_bootopts as bootopts  # noqa: E402
import evenkeel_os_bootspace as bootspace  # noqa: E402
import evenkeel_os_guide as guide  # noqa: E402
import evenkeel_os_health as health  # noqa: E402
import evenkeel_os_home as home_page  # noqa: E402
import evenkeel_os_jobs as jobs  # noqa: E402
import evenkeel_os_letin as letin  # noqa: E402
import evenkeel_os_letin_page as letin_page  # noqa: E402
import evenkeel_os_network as net  # noqa: E402
import evenkeel_os_panel_words as panel_words  # noqa: E402
import evenkeel_os_sharing as sharing  # noqa: E402
import evenkeel_os_tiles as tiles  # noqa: E402
import evenkeel_os_webcam as webcam  # noqa: E402
import evenkeel_os_yours as yours  # noqa: E402
from evenkeel_os_dialogs import Dialogs, open_file  # noqa: E402
from evenkeel_os_ui import N_, NC_, _, grown, human, icon_button, ngettext, pgettext, short_home  # noqa: E402
from evenkeel_os_packages import zoom  # noqa: E402

APP_ID = "io.github.ctsdownloads.evenkeel-os.Tools"
TOOLS = "/usr/bin/evenkeel-os-tools"
ADMIN = ["pkexec", "/usr/libexec/evenkeel-os-tools-admin"]
PACKAGES = "/usr/bin/evenkeel-os-packages"
LAYOUT = "/usr/bin/evenkeel-os-layout"
OURS = (TOOLS, PACKAGES, "/usr/bin/evenkeel-os-update", "/usr/bin/evenkeel-os-codecs")   # their windows show here
PACKAGE_TYPES = (".rpm", ".deb")
WINDOW_WIDTH = 1040
WINDOW_HEIGHT = 760
SMALLEST = 360                      # the narrowest and shortest the window goes
DISK_SIDE_WIDTH = 300               # Unlock disk automatically, beside the wider disk card
BOTH_WAYS = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
CARD_LOOKS = ("small", "navy")      # the looks with a style of their own
WIDE_COLUMNS = 4                    # cards in a row on Apps, and of small cards anywhere
SCREEN_HEIGHT, BAR_HEIGHT = 120, 12             # the little desktops of the layout picker
SCREEN_WINDOW = (170, 48)
START_BUTTON, START_MARGIN = 8, 10
WINDOWS_TYPES = (".exe", ".msi")
CSS = b"""
.ek-layout { border-radius: 18px; padding: 16px; }
.ek-layout:checked { box-shadow: inset 0 0 0 2px #12355b; background: none; }
.ek-in-use { color: @accent_color; font-weight: bold; font-size: 0.9em; }
.ek-screen { background: #a3b8cf; border-radius: 12px; }
.ek-screen-bar { background: #1e1e1e; border-radius: 12px 12px 0 0; }
.ek-screen > .ek-screen-bar:last-child { background: #12355b; border-radius: 0 0 12px 12px; }
.ek-screen-start { background: #2bb3a3; border-radius: 2px; }
.ek-screen-window { background: #f4f1ea; border-radius: 6px; }
.ek-top { background: #12355b; color: #f4f1ea; box-shadow: none; }
.ek-top .ek-brand image { color: #2bb3a3; }
.ek-top entry { background: #ffffff; color: #1e1e1e; border-radius: 12px; min-height: 40px; }
.ek-top button.ek-tab { background: none; color: #c9d4e2; border-radius: 999px; min-height: 40px; padding: 0 14px; }
.ek-top button.ek-tab:hover { background: alpha(#f4f1ea, 0.12); }
.ek-top button.ek-tab:checked { background: #f4f1ea; color: #12355b; font-weight: bold; }
.ek-tabs { padding: 0 12px 10px; }
"""

TAB = "Wheelhouse tab"        # the translators' context for the tab names (NC_ needs it written out to find it)
# The tabs: name, icon, and the parts of the window shown on each, in order (the tools' page names).
TABS = [("home", NC_("Wheelhouse tab", "Home"), "go-home-symbolic", ("home",)),
        ("apps", NC_("Wheelhouse tab", "Apps"), "view-app-grid-symbolic", ("apps",)),
        ("updates", NC_("Wheelhouse tab", "Updates and disk"), "software-update-available-symbolic",
         ("updates", "disk", "safety")),
        ("network", NC_("Wheelhouse tab", "Network safety"), "network-wireless-symbolic", ("network",)),
        ("sharing", NC_("Wheelhouse tab", "Shared folders"), "folder-remote-symbolic", ("sharing",)),
        ("look", NC_("Wheelhouse tab", "Look and feel"), "applications-graphics-symbolic", ("look",)),
        ("help", NC_("Wheelhouse tab", "Help"), "help-about-symbolic", ("help",))]
TAB_OF = {part: key for key, _name, _icon, parts in TABS for part in parts}


def tr(text):
    """Text written with N_() in its own language, for the screen; nothing stays nothing."""
    return _(text) if text else ""


def page_names():
    return {k: pgettext(TAB, n) for k, n, _icon, _parts in TABS}


def spawn(argv, done=None, panel=None):
    """Start a program; done(exit code) runs in the window once it has ended. panel: the socket for its windows."""
    launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
    if panel:
        launcher.setenv("EVENKEEL_OS_PANEL", panel, True)
    try:
        proc = launcher.spawnv(argv)
    except GLib.Error:
        return False
    if done:
        proc.wait_async(None, lambda p, r: done(p.get_exit_status() if p.wait_finish(r) else 1))
    return True


def current_layout():
    return subprocess.run([LAYOUT], capture_output=True, text=True, check=False).stdout.strip()


@dataclass(eq=False)
class Tool:
    """One row: where it lives, what it says, and what it runs (a command line, or a function of the window)."""

    page: str
    group: str
    title: str
    about: str
    icon: str
    action: str | list
    command: str = ""
    keywords: str = ""
    key: str = ""         # for a row whose text shows the current state
    look: str = ""        # its card: small, navy, or own (its tab shows it its own way)

    def matches(self, words):
        text = " ".join([tr(self.title), self.title, tr(self.about), self.about, self.command,
                         tr(self.keywords), self.keywords]).lower()
        return all(w in text for w in words)


def tool_list():
    t = [TOOLS]
    p = [PACKAGES]
    return [
        Tool("home", N_("Quick fixes"), *jobs.JOBS["undo-update"], "edit-undo-symbolic", t + ["undo-update"],
             "evenkeel-os-tools undo-update", N_("rollback revert")),
        Tool("home", N_("Quick fixes"), *jobs.JOBS["free-space"], "user-trash-symbolic", t + ["free-space"],
             "evenkeel-os-tools free-space", N_("clean storage")),
        Tool("home", N_("Quick fixes"), *jobs.JOBS["problem-details"], "document-save-symbolic",
             t + ["problem-details"], "evenkeel-os-tools problem-details", N_("logs report error")),
        Tool("home", N_("Quick fixes"), *jobs.JOBS["setup"], "checkbox-checked-symbolic", t + ["setup"],
             "evenkeel-os-tools setup", N_("first start")),
        Tool("updates", N_("Updates"), N_("System Update"), N_("Update the system, apps, app boxes and Homebrew now"),
             "software-update-available-symbolic", ["/usr/bin/evenkeel-os-update"], "evenkeel-os-update",
             N_("upgrade uupd"), look="own"),
        Tool("updates", N_("Updates"), *jobs.JOBS["updates"], "alarm-symbolic", t + ["updates"],
             "evenkeel-os-tools updates", N_("pause resume"), key="updates"),
        Tool("updates", N_("Updates"), *jobs.JOBS["firmware"], "preferences-system-symbolic", t + ["firmware"],
             "evenkeel-os-tools firmware", N_("fwupd uefi")),
        Tool("updates", N_("Updates"), N_("Undo the last update"),
             N_("Go back to the version from before the last update. Automatic updates then pause for 3 days."),
             "edit-undo-symbolic", t + ["undo-update"], "evenkeel-os-tools undo-update", N_("rollback revert")),
        Tool("apps", N_("Add apps"), N_("Get apps"), N_("Browse and install apps in Bazaar. They update on their own."),
             "system-software-install-symbolic", ["gtk-launch", "io.github.kolunmi.Bazaar"], "",
             N_("bazaar store flathub"), look="navy"),
        Tool("apps", N_("Add apps"), N_("Install a package file"),
             N_("Pick an .rpm or .deb file from Downloads"),
             "package-x-generic-symbolic", p + ["install"], "evenkeel-os-packages install", N_("rpm deb")),
        Tool("apps", N_("Apps you added"), N_("Remove apps"),
             N_("Apps you added from files, Get a VPN or Windows programs"),
             "user-trash-symbolic", p + ["remove"], "evenkeel-os-packages remove", N_("uninstall delete")),
        Tool("apps", N_("Apps you added"), N_("Start apps at login"),
             N_("Pick which ones open when you log in"),
             "media-playback-start-symbolic", p + ["login"], "evenkeel-os-packages login", N_("autostart")),
        Tool("apps", N_("Apps you added"), N_("Repair app boxes"),
             N_("Set a broken box up again. Your files aren't touched."),
             "applications-engineering-symbolic", p + ["repair"], "evenkeel-os-packages repair", N_("distrobox fix")),
        Tool("apps", N_("Extras"), N_("Media codecs"), N_("Optional formats left out for legal reasons"),
             "applications-multimedia-symbolic", ["/usr/bin/evenkeel-os-codecs", "gui"], "evenkeel-os-codecs gui",
             N_("h264 video audio")),
        Tool("apps", N_("Extras"), N_("Remove media codecs"), N_("Take the extra formats out again"),
             "edit-delete-symbolic", "codecs-remove", "evenkeel-os-codecs remove", N_("uninstall h264")),
        Tool("apps", N_("Extras"), *jobs.JOBS["vpn"], "network-vpn-symbolic", p + ["vpn"],
             "evenkeel-os-packages vpn", N_("mullvad proton ivpn nordvpn")),
        Tool("apps", N_("Add apps"), N_("Windows programs"),
             N_("Pick an .exe or .msi to get its Linux version"),
             "application-x-executable-symbolic", "windows", "evenkeel-os-packages windows FILE", N_("exe msi")),
        Tool("apps", N_("Extras"), N_("Zoom meetings"), "", "camera-video-symbolic", "zoom", "",
             N_("chrome"), key="zoom"),
        Tool("apps", N_("Extras"), N_("Webcam Control"),
             N_("Your camera's size, frame rate, light, color and framing, in Brave and Chrome"),
             "camera-video-symbolic", "webcam",
             "pkexec /usr/libexec/evenkeel-os-tools-admin webcam-control on (or off)",
             N_("camera webcam brave chrome resolution frame rate fps meet teams extension")),
        Tool("network", N_("This network"), N_("Network safety"),
             N_("Home, Work or Public place, and what each lets in"),
             "security-high-symbolic", "network",
             "nmcli connection modify NETWORK connection.zone evenkeel-home (or evenkeel-work, evenkeel-public)",
             N_("firewall wifi wi-fi wired zone home work public ssh printer ports")),
        Tool("network", N_("This network"), N_("Let an app in"),
             N_("Pick an app or game so other computers can reach it"),
             "network-transmit-receive-symbolic", "ports",
             "pkexec /usr/libexec/evenkeel-os-tools-admin let-in home app SERVICE (or work, public)",
             N_("allow open firewall game server steam minecraft jellyfin plex syncthing localsend")),
        Tool("network", N_("This network"), N_("Open a port"), N_("Let in a port by its number, with a name for it"),
             "list-add-symbolic", "ports",
             "pkexec /usr/libexec/evenkeel-os-tools-admin let-in home ports NAME 8080/tcp (or work, public)",
             N_("port number tcp udp allow open firewall forward")),
        Tool("sharing", N_("Shared folders"), N_("Shared folders"),
             N_("Let computers on your Home network open folders you pick, with a password"),
             "folder-remote-symbolic", "sharing",
             "pkexec /usr/libexec/evenkeel-os-tools-admin sharing add FOLDER ro (or rw)",
             N_("samba smb share sharing windows mac network folder files nas")),
        Tool("disk", N_("Disk space"), N_("Free up disk space"), N_("Remove old system versions and unused app parts"),
             "user-trash-symbolic", t + ["free-space"], "evenkeel-os-tools free-space", N_("clean storage")),
        Tool("disk", N_("Starting the computer"), *jobs.JOBS["disk-unlock"], "channel-secure-symbolic",
             t + ["disk-unlock"], "evenkeel-os-tools disk-unlock", N_("tpm luks encryption"), key="disk-unlock"),
        Tool("safety", N_("Advanced"), N_("Boot options"),
             N_("Fixes for screen flicker and drive freezes, or your own kernel settings"),
             "preferences-other-symbolic",
             "bootopts", "pkexec /usr/libexec/evenkeel-os-boot-options set SETTING... (the full list)",
             N_("kernel arguments karg kargs grub flicker psr panel replay amdgpu i915 xe nvme freeze"), look="small"),
        Tool("safety", N_("Advanced"), *jobs.JOBS["bios"], "system-reboot-symbolic", t + ["bios"],
             "evenkeel-os-tools bios", N_("uefi firmware setup"), look="small"),
        Tool("look", N_("Desktop layout"), *jobs.JOBS["layout"], "view-grid-symbolic", "layout",
             "evenkeel-os-layout windows (or current)", N_("taskbar start menu windows-style dock top bar")),
        Tool("look", N_("Colors and wallpaper"), N_("Accent color and wallpaper"),
             N_("Teal to start. Folder icons follow whatever color you pick."), "applications-graphics-symbolic",
             ["gnome-control-center", "background"], "", N_("theme folder appearance background"), look="own"),
        Tool("look", N_("Light and dark"), N_("Light and dark"),
             N_("Switch to the dark style at sunset, or at times you pick"),
             "weather-clear-night-symbolic", "dark", "",
             N_("dark mode light mode schedule night sunset sunrise theme")),
        Tool("look", N_("Wallpaper slideshow"), N_("Wallpaper slideshow"),
             N_("Change the wallpaper to the next picture in a folder"),
             "image-x-generic-symbolic", "slides", "", N_("background pictures photos rotate change")),
        Tool("look", N_("Fonts and text"), N_("Fonts and text size"),
             N_("Pick the fonts for menus, documents and code"),
             "font-x-generic-symbolic", "fonts", "", N_("font typeface bigger smaller text scaling large text")),
        Tool("help", N_("EvenKeelOS guide"), N_("EvenKeelOS guide"),
             N_("How to do things, step by step: the desktop, files, apps and more"), "help-about-symbolic",
             "guide", "evenkeel-os-tools --page=guide", N_("guide manual help how to tutorial windows beginner"),
             look="small"),
        *[Tool("help", N_("EvenKeelOS guide"), title, about, icon, f"guide-{key}", "",
               "guide how to " + " ".join(f"{h} {_(h)}" for h, _steps in articles), look="small")
          for key, title, icon, about, articles in guide.TOPICS],
        Tool("help", N_("When something goes wrong"), N_("Save problem details"),
             N_("Makes one file of recent errors. Email it to your helper."), "document-save-symbolic",
             t + ["problem-details"], "evenkeel-os-tools problem-details", N_("logs report error")),
        Tool("help", N_("When something goes wrong"), N_("Undo the last update"),
             N_("If it started after an update, go back to the version from before it"), "edit-undo-symbolic",
             t + ["undo-update"], "evenkeel-os-tools undo-update", N_("rollback revert")),
        Tool("safety", N_("Advanced"), *jobs.JOBS["test-rollback"], "view-refresh-symbolic",
             t + ["test-rollback"], "evenkeel-os-tools test-rollback", N_("greenboot repair settings"), look="small"),
        Tool("safety", N_("Advanced"), *jobs.JOBS["test-messages"], "dialog-warning-symbolic",
             t + ["test-messages"], "evenkeel-os-tools test-messages",
             N_("firmware efivarfs nvram secure boot boot partition tpm"), look="small"),
    ]


class Window(Adw.ApplicationWindow):
    def __init__(self, app, tools_module):
        width, height = grown(WINDOW_WIDTH, WINDOW_HEIGHT, Gdk)
        super().__init__(application=app, title=_("EvenKeelOS Wheelhouse"), default_width=width, default_height=height,
                         width_request=SMALLEST, height_request=SMALLEST)
        self.t = tools_module
        self.text_size = Gio.Settings.new("org.gnome.desktop.interface")      # kept, or its signal stops
        self.text_size.connect("changed::text-scaling-factor", lambda *_args: self.fit_to_text())
        self.tools = tool_list()
        self.toasts = Adw.ToastOverlay()
        self.subtitles = {}          # a Tool's key -> its rows, for rows whose text shows the current state
        self.current = None          # the tool running now: one at a time, its windows on the "tool" page
        self.current_argv = None
        self.before = "home"         # the page to go back to from the tool page
        self.dialogs = Dialogs(self, self.on_dialogs)
        self.home = home_page.Home(self)
        self.yours = yours.Yours(self)
        self.setup_row = None        # Setup checklist under Quick fixes, shown once setup is done
        self.first_cards, self.last_cards = {}, {}     # a part's cards before and after its tools' own
        self.narrow_rows = []        # cards side by side that go one under another in a narrow window
        self.narrowest_rows = []     # banners with a button, which put it under their words only when narrower
        self.usual = False           # Zoom meetings open in the usual browser; read with the rest of the state
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        for key, _name, _icon, _parts in TABS:
            self.stack.add_named(self.page(key), key)
        self.results = Adw.PreferencesGroup()
        search_page = Adw.PreferencesPage()
        search_page.add(self.results)
        self.stack.add_named(search_page, "search")
        self.stack.add_named(self.dialogs.widget, "tool")
        self.trail = []              # pages the back arrow returns to, newest last
        self.last_tab = "home"       # the page an emptied search box goes back to
        self.guide_pages()
        self.detail_pages()
        self.toasts.set_child(self.build_content())
        self.set_content(self.toasts)
        self.connect("close-request", self.on_close)
        self.refresh()

    def build_content(self):
        """The navy top bar and its tabs, the pages under them, and the bar for a tool left open."""
        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text=_("Back"), visible=False)
        self.back.connect("clicked", lambda *_args: self.go_back())
        brand = Gtk.Box(spacing=8, css_classes=["ek-brand"])
        brand.append(Gtk.Image(icon_name="evenkeel-os-ships-wheel-symbolic", pixel_size=22))
        self.brand_name = Gtk.Label(label=_("Wheelhouse"), css_classes=["heading"])
        brand.append(self.brand_name)
        self.search = Gtk.SearchEntry(placeholder_text=_("Search tools"), hexpand=True)
        self.search.connect("search-changed", self.on_search)
        top = Adw.HeaderBar(title_widget=Adw.Clamp(child=self.search, maximum_size=560, hexpand=True),
                            css_classes=["ek-top"])
        top.pack_start(self.back)
        top.pack_start(brand)
        content = Adw.ToolbarView(content=self.stack)
        content.add_top_bar(top)
        content.add_top_bar(self.build_tabs())
        self.waiting = Adw.Banner(button_label=_("Show"))     # a tool is open while another page is shown
        self.waiting.connect("button-clicked", lambda *_args: self.show_tool())
        content.add_top_bar(self.waiting)
        # A narrow window: the name leaves room for the search box.
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 900sp"))
        narrow.add_setter(self.brand_name, "visible", False)
        self.add_breakpoint(narrow)
        chips, least = self.home.narrow(self.brand_name)
        for bp, rows in ((chips, self.narrow_rows), (least, self.narrow_rows + self.narrowest_rows)):
            for row in rows:
                bp.add_setter(row, "orientation", Gtk.Orientation.VERTICAL)
            self.add_breakpoint(bp)
        return content

    def build_tabs(self):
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

    def fit_to_text(self):
        """Resize at once when the text size changes, to the size the window would open at now."""
        if not (self.is_maximized() or self.is_fullscreen()):
            self.set_default_size(*grown(WINDOW_WIDTH, WINDOW_HEIGHT, Gdk))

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
        starts = {"home": self.home_start, "apps": self.apps_start, "updates": self.updates_start,
                  "disk": self.disk_start, "network": self.network_page, "sharing": self.sharing_page,
                  "look": self.look_start, "help": self.help_start}
        if key in starts:
            starts[key](page)

    def tool_groups(self, key, page):
        """The page's tools, a heading for each group: rows on Home, cards on the other tabs."""
        groups = {}
        for tool in self.tools:
            if tool.page == key and self.has_card(tool):
                groups.setdefault(tool.group, []).append(tool)
        for n, (group, tools) in enumerate(groups.items(), 1):
            if key == "home":
                g = Adw.PreferencesGroup(title=_(group))
                for tool in tools:
                    g.add(self.row(tool))
                page.add(g)
                continue
            cards = (self.first_cards.get(key, []) if n == 1 else []) + [self.tile(t) for t in tools] + (
                self.last_cards.get(key, []) if n == len(groups) else [])
            wide = key == "apps" or any(t.look == "small" for t in tools)
            page.add(tiles.section(_(group), tiles.grid(cards, WIDE_COLUMNS if wide else tiles.COLUMNS)))

    def has_card(self, tool):
        """Whether a tool gets a card or row of its own: not the ones a page shows its own way."""
        return tool.page != "disk" and tool.look != "own" and (
            not panel_words.section_page(tool.action) or tool.action in panel_words.DETAIL_CARDS)

    def page_end(self, key, page):
        """The sections a page has below its cards."""
        if key == "home":
            self.home.footer(page)

    def row(self, tool, where=""):
        r = Adw.ActionRow(title=tr(tool.title), subtitle=where or tr(tool.about), activatable=True)
        r.add_prefix(Gtk.Image.new_from_icon_name(tool.icon))
        r.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        r.connect("activated", lambda *_args: self.activate_tool(tool))
        if tool.key and not where:
            self.subtitles.setdefault(tool.key, []).append(r)
        if tool.title == home_page.SETUP and not where:
            self.setup_row = r
            r.set_visible(False)        # until setup is done: Home's Finish setting up has it till then
        return r

    def tile(self, tool):
        """A tool's card: its icon, name and line; pressing it starts the tool."""
        topic = isinstance(tool.action, str) and tool.action.startswith("guide")     # the guide's: names only
        card = tiles.Tile(tool.icon, tr(tool.title), "" if topic else tr(tool.about), lambda: self.activate_tool(tool),
                          (f"ek-{tool.look}",) if tool.look in CARD_LOOKS else ())
        if tool.key:
            self.subtitles.setdefault(tool.key, []).append(card)
        if tool.action == "webcam":
            self.webcam_card = card
            switch = card.corner(Gtk.Switch(sensitive=False))
            switch.update_property([Gtk.AccessibleProperty.LABEL], [tr(tool.title)])
            for name in ("active", "sensitive"):
                self.webcam_switch.bind_property(name, switch, name, BOTH_WAYS)
        return card

    def tool(self, title):
        return next(t for t in self.tools if t.title == title)

    def detail_page(self, name, banner, parts):
        """A page inside a tab: back to the tab at the top, its banner, then its parts."""
        page = tiles.Page()
        tab = panel_words.DETAIL_TAB[name]
        page.add(tiles.back(page_names()[tab], lambda: self.open_tab(tab)))
        page.add(banner.root)
        for part in parts:
            page.add(part)
        self.stack.add_named(page, name)

    def detail_pages(self):
        boot = boot_page.BootOptions(self)
        self.show_boot = boot.show_boot
        self.detail_page("boot", tiles.Banner("preferences-other-symbolic", tiles.ENGINE_ROOM, _("Boot options"),
                                              _(boot_page.LINE)), boot.groups)
        self.detail_page("ports", tiles.Banner("security-high-symbolic", tiles.CROWS_NEST, _("Apps and ports let in"),
                                               _(letin_page.LINE)), [self.let_in.group])
        self.detail_page("webcam", tiles.Banner(
            "camera-video-symbolic", tiles.WHEELHOUSE, _("Webcam Control"),
            _("Your camera's size, frame rate, light, color and framing, in Brave and Chrome")), [self.webcam_group])
        for name, (group, line) in zip(("dark", "slides", "fonts"), self.yours.pages, strict=True):
            t = next(t for t in self.tools if t.action == name)
            self.detail_page(name, tiles.Banner(t.icon, tiles.WHEELHOUSE, tr(t.title), line or tr(t.about)), [group])
        self.detail_page("terminal", tiles.Banner(
            "utilities-terminal-symbolic", tiles.WHEELHOUSE, _("Prefer the terminal?"),
            _("Every tool here has a command. The copy button puts it on the clipboard, to paste in a terminal.")),
            [self.terminal_list()])

    def home_start(self, page):
        self.home.fill(page)
        self.home.show_layout(current_layout())

    def apps_start(self, page):
        page.add(tiles.Banner("view-app-grid-symbolic", tiles.WHEELHOUSE, _("Apps"),
                              _("Get new apps, manage the ones you have, and add extras.")).root)
        self.first_cards["apps"] = [self.drop_zone()]
        self.webcam_section()

    def drop_zone(self):
        card = tiles.Tile("document-send-symbolic", _("Drop a file here"),
                          _("An .rpm or .deb installs the app. An .exe or .msi gets its Linux version."),
                          style=("ek-dashed",))
        target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        target.connect("enter", lambda *_args: card.add_css_class("ek-over") or Gdk.DragAction.COPY)
        target.connect("leave", lambda *_args: card.remove_css_class("ek-over"))
        target.connect("drop", self.on_drop, card)
        card.add_controller(target)
        return card

    def updates_start(self, page):
        """The Updates and disk banner: what automatic updates are doing, and Update now."""
        self.updates_banner = tiles.Banner("software-update-available-symbolic", tiles.ENGINE_ROOM,
                                           _("Reading the updates"), _("While automatic updates are on, VPNs, codecs "
                                                                       "and added apps are checked every day too."))
        go = Gtk.Button(label=_("Update now"), halign=Gtk.Align.START, valign=Gtk.Align.CENTER, css_classes=["pill"])
        go.connect("clicked", lambda *_args: self.activate_tool(self.tool(N_("System Update"))))
        self.updates_banner.words.append(go)
        self.narrowest_rows.append(self.updates_banner.words)
        page.add(self.updates_banner.root)

    def disk_start(self, page):
        """Disk and startup: how full the disk is with Free up space, and Unlock disk automatically."""
        self.disk_row = tiles.Tile("drive-harddisk-symbolic", _("Reading the disk"))
        self.disk_bar = Gtk.LevelBar(min_value=0, max_value=1, margin_start=18, margin_end=18)
        self.disk_row.insert_child_after(self.disk_bar, self.disk_row.top)
        self.disk_row.button(_("Free up space"), lambda: self.activate_tool(self.tool(N_("Free up disk space"))))
        self.disk_row.set_hexpand(True)
        unlock = self.tile(self.tool(jobs.JOBS["disk-unlock"][0]))
        row = Gtk.Box(spacing=14, homogeneous=False)
        row.append(self.disk_row)
        unlock.set_size_request(DISK_SIDE_WIDTH, -1)
        row.append(unlock)
        self.narrow_rows.append(row)
        page.add(tiles.section(_("Disk and startup"), row))

    def look_start(self, page):
        page.add(tiles.Banner("applications-graphics-symbolic", tiles.WHEELHOUSE, _("Look and feel"),
                              _("Make it look the way you like. Nothing here touches your files.")).root)
        page.add(self.layout_picker())
        accent = self.tile(self.tool(N_("Accent color and wallpaper")))
        page.add(tiles.grid([self.yours.dark_tile(lambda: self.go("dark")), accent,
                             self.yours.slides_tile(lambda: self.go("slides"))]))
        fonts = self.yours.fonts_tile(lambda: self.go("fonts"))
        self.narrow_rows += [fonts, fonts.row, fonts.buttons]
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
            inner.append(self.layout_picture(key))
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

    @staticmethod
    def layout_picture(key):
        """A little desktop: the top bar along the top, or a bar with a start button along the bottom."""
        screen = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["ek-screen"],
                         height_request=SCREEN_HEIGHT)
        bar = Gtk.Box(css_classes=["ek-screen-bar"], height_request=BAR_HEIGHT)
        window = Gtk.Box(css_classes=["ek-screen-window"], width_request=SCREEN_WINDOW[0],
                         height_request=SCREEN_WINDOW[1], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                         vexpand=True)
        if key == "windows":
            bar.append(Gtk.Box(css_classes=["ek-screen-start"], width_request=START_BUTTON, margin_start=START_MARGIN,
                               valign=Gtk.Align.CENTER, height_request=START_BUTTON))
            screen.append(window)
            screen.append(bar)
        else:
            screen.append(bar)
            screen.append(window)
        return screen

    def help_start(self, page):
        page.add(tiles.Banner("help-about-symbolic", tiles.WHEELHOUSE, _("Help"),
                              _("Step-by-step guides. Show me buttons open the right page for you.")).root)
        self.last_cards["help"] = [tiles.Tile(
            "utilities-terminal-symbolic", _("Prefer the terminal?"), _("Every tool's command, with a copy button"),
            lambda: self.go("terminal"))]

    def guide_pages(self):
        """The guide: a list of topics, and a page of numbered steps for each. Show me opens what a step names."""
        home = Adw.PreferencesPage()
        home.add(self.guide_banner(_(guide.TITLE), _(guide.INTRO)))
        g = Adw.PreferencesGroup()
        for key, title, icon, about, _articles in guide.TOPICS:
            row = Adw.ActionRow(title=_(title), subtitle=_(about), activatable=True)
            row.add_prefix(Gtk.Image.new_from_icon_name(icon))
            row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
            row.connect("activated", lambda *_, k=key: self.go(f"guide-{k}"))
            g.add(row)
        home.add(g)
        self.stack.add_named(home, "guide")
        for key, title, _icon, about, articles in guide.TOPICS:
            page = Adw.PreferencesPage()
            # Translators: adds the final full stop to a short description of a guide topic.
            page.add(self.guide_banner(_(title), _("{summary}.").format(summary=_(about))))
            for heading, steps in articles:
                g = Adw.PreferencesGroup(title=_(heading))
                for n, (text, show) in enumerate(steps, 1):
                    row = Adw.ActionRow(title=_(text), title_lines=0)
                    row.add_prefix(Gtk.Label(label=f"{n}", width_chars=2, css_classes=["heading", "dim-label"]))
                    if show:
                        b = Gtk.Button(label=_("Show me"), valign=Gtk.Align.CENTER)
                        b.update_property([Gtk.AccessibleProperty.LABEL],
                                          [_("Show me: {target}").format(target=self.guide_target(show))])
                        b.connect("clicked", lambda *_, s=show: self.on_show_me(s))
                        row.add_suffix(b)
                    g.add(row)
                page.add(g)
            if key == guide.WELCOME:
                g = Adw.PreferencesGroup()
                more = Adw.ActionRow(title=_("The full guide"), subtitle=_("How to do things, step by step"),
                                     activatable=True)
                more.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
                more.connect("activated", lambda *_args: self.go("guide"))
                g.add(more)
                self.guide_hide = Gtk.CheckButton(label=_("Don't show this again at login"), visible=False,
                                                  margin_top=12)
                self.guide_hide.connect("toggled", self.on_guide_hide)
                g.add(self.guide_hide)
                page.add(g)
            self.stack.add_named(page, f"guide-{key}")

    @staticmethod
    def guide_banner(title, text):
        g = Adw.PreferencesGroup()
        g.add(tiles.Banner("help-about-symbolic", tiles.WHEELHOUSE, title, text).root)
        return g

    @staticmethod
    def guide_target(show):
        kind, _sep, key = show.partition(":")
        if kind == "page":
            return page_names()[panel_words.DETAIL_TAB.get(key, key)]
        if kind == "topic":
            return _(guide.topic(key)[1])
        return _("Settings")

    def on_show_me(self, show):
        kind, _sep, key = show.partition(":")
        if kind == "settings":
            if not spawn(["gnome-control-center", key]):
                self.toast(_("Settings didn't open."))
        else:
            self.go(key if kind == "page" else f"guide-{key}")

    def go(self, name):
        """Open a page from inside another; the back arrow returns, one page at a time."""
        here = self.stack.get_visible_child_name()
        if here != name:
            self.trail.append(self.before if here == "tool" else here)
        self.show_page(name)
        self.back.set_visible(True)
        self.show_waiting()

    def show_page(self, name):
        """Show a page and light its tab: the guide's pages are under Help, search results under none."""
        self.stack.set_visible_child_name(name)
        if name in self.tabs:
            self.last_tab = name
        self.mark_tab(name if name in self.tabs else panel_words.DETAIL_TAB.get(name) or
                      ("help" if name.startswith("guide") else None))

    def open_guide(self, at_login=False):
        if at_login:
            self.guide_hide.set_visible(True)
        self.go(f"guide-{guide.WELCOME}" if at_login else "guide")
        self.present()

    def on_guide_hide(self, button):
        try:
            if button.get_active():
                jobs.STATE.mkdir(parents=True, exist_ok=True)
                self.t.GUIDE_HIDDEN.touch()
            else:
                self.t.GUIDE_HIDDEN.unlink(missing_ok=True)
        except OSError:
            self.toast(_("That couldn't be saved."))

    def network_page(self, page):
        """Which place the network you're on is, every saved network's place, and what Home also lets in."""
        self.net_banner = tiles.Banner("security-high-symbolic", tiles.CROWS_NEST, _("Checking the network…"))
        self.net_title, self.net_sub = self.net_banner.title, self.net_banner.line
        self.net_fix = Gtk.Button(label=_("Fix"), halign=Gtk.Align.START, valign=Gtk.Align.CENTER, css_classes=["pill"],
                                  visible=False)
        self.net_fix.connect("clicked", lambda *_args: self.admin_reply(["firewall", "default"],
                                                                        _("New networks are a Public place now.")))
        self.net_banner.words.append(self.net_fix)
        self.narrowest_rows.append(self.net_banner.words)
        page.add(self.net_banner.root)
        self.net_list = tiles.grid([])
        page.add(tiles.section(_("Your networks"), self.net_list,
                               line=_("Home lets in phones, file sharing and apps you run. Work and a Public place "
                                      "let nothing in.")))
        self.net_rows = []
        self.net_switches = {}
        cards = []
        for service, icon, title, about in (
                ("ssh", "utilities-terminal-symbolic", _("Log in from another computer (SSH)"),
                 _("Off unless you need it")),
                ("ipp", "printer-symbolic", _("Share my printer"),
                 _("Other computers print to a printer plugged into this one"))):
            card = tiles.Tile(icon, title, about)
            switch = card.corner(Gtk.Switch(sensitive=False))
            switch.update_property([Gtk.AccessibleProperty.LABEL], [title])
            switch.connect("notify::active", self.on_net_switch, service, title)
            self.net_switches[service] = switch
            cards.append(card)
        cards.append(tiles.Tile("security-high-symbolic", _("Apps and ports let in"),
                                _("Let an app in, or open a port"), lambda: self.go("ports")))
        page.add(tiles.section(_("Also let in, on Home"), tiles.grid(cards),
                               line=_("Not on Work or a Public place. Each change asks for your password.")))
        self.let_in = letin_page.LetIn(self)
        self.net_updating = False

    def show_network(self, nets, default, services, let_in):
        self.net_updating = True
        shown = panel_words.network_banner(nets, default)
        self.net_title.set_label(shown.title)
        self.net_sub.set_label(shown.line)
        self.net_banner.colour(*shown.colours)
        self.net_fix.set_visible(shown.can_fix)
        self.fill_network_list(nets, default)
        for service, switch in self.net_switches.items():
            switch.set_sensitive(services is not None)
            switch.set_active(bool(services) and service in services)
        self.let_in.show(let_in, shown.here)
        self.home.show_network(shown.here, next((n.name for n in nets if n.device), ""))
        self.net_updating = False

    def fill_network_list(self, nets, default):
        """A card for each saved network, or one saying there are none."""
        self.net_list.remove_all()
        self.net_rows = [self.network_row(n, default) for n in nets] or [tiles.Tile(
            "network-wireless-symbolic", _("No saved networks yet"))]
        for card in self.net_rows:
            self.net_list.append(card)
            self.net_list.get_last_child().set_focusable(False)

    def network_row(self, network, default):
        """A saved network's card: Home, Work and Public place to pick from, or a fixed Public place for open Wi-Fi."""
        zone = network.zone or default or net.PUBLIC
        icon = "network-wired-symbolic" if network.kind == net.WIRED else "network-wireless-symbolic"
        card = tiles.Tile(icon, network.name, panel_words.place_line(network), style=(
            "ek-picked",) if network.device else ())
        if network.fixed_public:
            card.set_subtitle(panel_words.open_wifi_line(network, zone))
            if zone != net.PUBLIC:      # set another way (a terminal); open Wi-Fi shouldn't let anything in
                card.button(_("Make it a Public place"), lambda: self.save_place(network, net.PUBLIC), ())
            return card
        names, picked = panel_words.place_choices(zone)
        if picked >= len(net.PLACES):       # a zone that is no place, set another way: none of the three is picked
            card.set_subtitle(f"{panel_words.place_line(network)}. {names[picked]}")
        row, buttons = tiles.choices(names[:len(net.PLACES)], picked, lambda i: self.on_place(i, network),
                                     ("ek-places",))
        for b, place in zip(buttons, net.PLACES, strict=True):
            b.add_css_class(f"ek-{place}")
        row.set_margin_start(18)
        row.set_margin_end(18)
        row.set_margin_bottom(18)
        card.append(row)
        return card

    def on_place(self, picked, network):
        if not self.net_updating:
            self.save_place(network, list(net.PLACES)[picked])

    def save_place(self, network, zone):
        def save():
            done = net.set_place(network, zone)
            place = _(net.PLACES[zone])
            GLib.idle_add(self.toast, {
                # Translators: {place} is Home, Work or Public place.
                "now": _("{name} is {place} now.").format(name=network.name, place=place),
                # Translators: {place} is Home, Work or Public place.
                "later": _("{name} is {place} from the next time it connects.").format(name=network.name,
                                                                                       place=place),
            }.get(done, _("{name} didn't change. Try again.").format(name=network.name)))
            GLib.idle_add(self.refresh)
        threading.Thread(target=save, daemon=True).start()

    def on_net_switch(self, switch, _param, service, title):
        if not self.net_updating:
            self.admin_reply(["firewall", service, "on" if switch.get_active() else "off"],
                             (_("{name}: on.") if switch.get_active() else _("{name}: off.")).format(name=title))

    def sharing_page(self, page):
        """Whether sharing is on and working here, the sharing password, and the folders shared."""
        self.share_banner = tiles.Banner("folder-remote-symbolic", tiles.CROWS_NEST, _("Checking sharing…"))
        self.share_title, self.share_sub = self.share_banner.title, self.share_banner.line
        page.add(self.share_banner.root)
        self.share_tile = tiles.Tile("folder-symbolic", _("Share folders on Home networks"))
        self.share_switch = self.share_tile.corner(Gtk.Switch(sensitive=False))
        self.share_switch.update_property([Gtk.AccessibleProperty.LABEL], [_("Share folders on Home networks")])
        self.share_switch.connect("notify::active", self.on_share_switch)
        self.share_pw = tiles.Tile("dialog-password-symbolic", _("Sharing password"))
        self.share_pw_button = self.share_pw.button(_("Set"), lambda: self.ask_share_password(False),
                                                    ("pill", "ek-outline"))
        add = tiles.Tile("list-add-symbolic", _("Add a folder"), _("From your home folder"),
                         self.pick_share_folder, ("ek-dashed",))
        page.add(tiles.section(_("Sharing"), tiles.grid([self.share_tile, self.share_pw, add]), line=_(
            "For everyone on this computer, on Home networks only, never on Work or a Public place. Changes ask for "
            "an administrator password.")))
        self.share_list = tiles.grid([])
        page.add(tiles.section(_("Folders"), self.share_list,
                               line=_("Other computers open these as you, so whatever they save belongs to you.")))
        self.share_rows = []
        self.share_state = sharing.load()
        self.share_updating = False

    def show_sharing(self, state, nets, ready, running):
        self.share_updating = True
        self.share_state = state
        user = GLib.get_user_name()
        has_pw = user in state["passwords"]
        home = [n for n in nets if n.device and n.zone == net.HOME]
        title, sub, warn = panel_words.sharing_banner(state, nets, ready, running, home)
        self.home.show_sharing(title)
        self.share_title.set_label(title)
        self.share_sub.set_label(sub)
        self.share_banner.colour(*(("ek-warn",) if warn else ()))
        on = next((n for n in nets if n.device), None)
        away = on is not None and not home
        self.share_switch.set_sensitive(not away and (ready or state["on"]))   # off works where smb.conf was replaced
        self.share_switch.set_active(state["on"] and not away)
        self.share_tile.set_subtitle(
            # Translators: {place} is a phrase such as "a Work network" or "a Public place".
            _("Off here: {name} is {place}.").format(
                name=on.name, place=panel_words.place_words(on.zone or net.PUBLIC)) + " " +
            (_("It comes back on by itself on a Home network.") if state["on"] else
             _("Turn it on from a Home network.")) if away else _("Never on Work or a Public place"))
        self.share_pw.set_subtitle(
            _("Other computers ask for your user name, {user}, and this password. It isn't your login "
              "password.").format(user=user) + ("" if has_pw else " " + _("Not set yet.")))
        self.share_pw_button.set_label(_("Change") if has_pw else _("Set"))
        self.share_list.remove_all()
        self.share_rows = [self.folder_card(f) for f in state["folders"] if f["owner"] == user] or [tiles.Tile(
            "folder-symbolic", _("No folders shared yet"), _("Add a folder from your home folder."))]
        for card in self.share_rows:
            self.share_list.append(card)
            self.share_list.get_last_child().set_focusable(False)
        self.share_updating = False

    def folder_card(self, folder):
        """A shared folder: where it is, Read only or Read and write, and a button to stop sharing it."""
        where = short_home(folder["path"])
        stop = (_("Stop sharing it"), _("Stop sharing {name}").format(name=folder["name"]),
                lambda: self.admin_reply(["sharing", "remove", folder["path"]],
                                         _("{name} isn't shared now.").format(name=folder["name"])))
        if not os.path.isdir(folder["path"]):       # moved or deleted: only stopping sharing it is left to do
            card = tiles.Tile("dialog-warning-symbolic", folder["name"],
                              _("{path}. Folder not found: it was moved or deleted.").format(path=where),
                              style=("ek-missing",))
            card.button(stop[0], stop[2], ("pill",))
            return card
        card = tiles.Tile("folder-symbolic", folder["name"], where)
        card.corner(icon_button("user-trash-symbolic", *stop))
        row, _buttons = tiles.choices([_(m) for m in sharing.MODES.values()],
                                      list(sharing.MODES).index(folder["mode"]),
                                      lambda i: self.on_share_mode(i, folder))
        row.set_margin_start(18)
        row.set_margin_end(18)
        row.set_margin_bottom(18)
        card.append(row)
        return card

    def on_share_switch(self, switch, _param):
        if self.share_updating:
            return
        if switch.get_active() and GLib.get_user_name() not in self.share_state["passwords"]:
            self.share_updating = True
            switch.set_active(False)
            self.share_updating = False
            self.ask_share_password(True)
            return
        self.admin_reply(["sharing", "on" if switch.get_active() else "off"],
                         _("Sharing is on.") if switch.get_active() else _("Sharing is off."))

    def on_share_mode(self, picked, folder):
        if self.share_updating:
            return
        mode = list(sharing.MODES)[picked]
        self.admin_reply(["sharing", "mode", folder["path"], mode],
                         _("{name}: {mode}.").format(name=folder["name"], mode=_(sharing.MODES[mode])))

    def pick_share_folder(self):
        dialog = Gtk.FileDialog(title=_("Pick a folder to share"), initial_folder=Gio.File.new_for_path(
            GLib.get_home_dir()))

        def picked(d, result):
            try:
                path = d.select_folder_finish(result).get_path()
            except GLib.Error:
                return
            if path:
                self.admin_reply(["sharing", "add", path, "ro"],
                                 _("{name} is shared, read only. Change it in the list.").format(
                                     name=os.path.basename(path)))
        dialog.select_folder(self, None, picked)

    def ask_share_password(self, then_on):
        user = GLib.get_user_name()
        d = Adw.AlertDialog(heading=_("Sharing password"), body=ngettext(
            "Other computers ask for your user name, {user}, and this password. Use at least {n} character. Your "
            "login password doesn't change.",
            "Other computers ask for your user name, {user}, and this password. Use at least {n} characters. Your "
            "login password doesn't change.", sharing.MIN_PASSWORD).format(user=user, n=sharing.MIN_PASSWORD))
        rows = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        first, again = Adw.PasswordEntryRow(title=_("Password")), Adw.PasswordEntryRow(title=_("Type it again"))
        rows.append(first)
        rows.append(again)
        d.set_extra_child(rows)
        d.add_response("cancel", _("Cancel"))
        d.add_response("save", _("Save"))
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        d.set_response_enabled("save", False)

        def typed(*_args):
            pw = first.get_text()
            d.set_response_enabled("save", pw == again.get_text() and
                                   sharing.MIN_PASSWORD <= len(pw) <= sharing.MAX_PASSWORD and sharing.clean(pw))
        first.connect("changed", typed)
        again.connect("changed", typed)

        def answered(_dialog, response):
            if response != "save":
                return
            after = (lambda: self.admin_reply(["sharing", "on"], _("Sharing is on."))) if then_on else None
            self.admin_reply(["sharing", "password"], _("Sharing password saved."), first.get_text(), after)
        d.connect("response", answered)
        d.present(self)

    def admin_reply(self, args, done_text, text=None, after=None):
        """A change as administrator (Shared folders, Let an app in); the helper's own words when it refuses."""
        self.helper_reply(ADMIN + args, done_text, text, after)

    def helper_reply(self, argv, done_text, text=None, after=None, after_any=None):
        """A program started for a change (it asks for the password); after_any runs however it ended."""
        flags = Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
        if text is not None:
            flags |= Gio.SubprocessFlags.STDIN_PIPE
        try:
            proc = Gio.Subprocess.new(argv, flags)
        except GLib.Error:
            self.last_reply = (1, _("Nothing changed."))
            self.toast(self.last_reply[1])
            if after_any:
                after_any()
            return

        def finished(p, result):
            try:
                _ok, out, _err = p.communicate_utf8_finish(result)
            except GLib.Error:
                out = ""
            rc = p.get_exit_status() if p.get_if_exited() else 1
            lines = (out or "").strip().splitlines()
            # The helper's own reason when it gave one; kept for after_any, which may show it too.
            said = lines[-1] if lines else ""
            # done_text None: the helper says itself how it went (Boot options: done, or nothing to change).
            self.last_reply = (rc, (done_text or said) if rc == 0 else said if rc in (1, 3, 4) and said else
                               _("Nothing changed."))
            if self.last_reply[1]:
                self.toast(self.last_reply[1])
            if rc == 0 and after:
                after()
            if after_any:
                after_any()
            self.refresh()
            GLib.timeout_add_seconds(4, self.refresh)        # Samba starts in the background: look again
        proc.communicate_utf8_async(text, None, finished)

    def webcam_section(self):
        """Webcam Control's switch, off until turned on, with Install Brave and Install Chrome when neither is there."""
        g = Adw.PreferencesGroup()
        self.webcam_switch = Adw.SwitchRow(title=_("Webcam Control"), sensitive=False, use_markup=False)
        self.webcam_switch.add_prefix(Gtk.Image.new_from_icon_name("camera-video-symbolic"))
        self.webcam_switch.connect("notify::active", self.on_webcam_switch)
        self.webcam_installs = []
        for which, label in (("brave", _("Install Brave")), ("chrome", _("Install Chrome"))):
            b = Gtk.Button(label=label, valign=Gtk.Align.CENTER, visible=False)
            b.connect("clicked", lambda *_args, w=which: self.run_tool(N_("Webcam Control"), [TOOLS, f"install-{w}"]))
            self.webcam_switch.add_suffix(b)
            self.webcam_installs.append(b)
        g.add(self.webcam_switch)
        self.webcam_group = g
        self.webcam_updating = self.webcam_busy = False

    def show_webcam(self, state, browsers):
        """What was read; nothing while a change is waiting for its password, so the switch doesn't jump back."""
        if self.webcam_busy:
            return False
        self.webcam_updating = True         # set_active below calls on_webcam_switch at once
        self.webcam_switch.set_sensitive(True)
        self.webcam_switch.set_active(state == "on")
        self.webcam_switch.set_subtitle(panel_words.webcam_line(state, browsers))
        self.webcam_card.set_subtitle(panel_words.webcam_line(state, browsers))
        for b in self.webcam_installs:
            b.set_visible(not browsers)
        self.webcam_updating = False
        return False

    def on_webcam_switch(self, row, _param):
        if self.webcam_updating:
            return
        on = row.get_active()
        self.webcam_busy = True         # one change at a time
        row.set_sensitive(False)

        def done():
            self.webcam_busy = False
        self.helper_reply(ADMIN + ["webcam-control", "on" if on else "off"],
                          _("Webcam Control is on. If Brave or Chrome is open, close it and open it again.") if on
                          else _("Webcam Control is off. Brave and Chrome take it out by themselves."),
                          after_any=done)

    def terminal_list(self):
        g = Adw.PreferencesGroup(title=_("Prefer the terminal?"), description=_(
            "Every tool here has a command. The copy button puts it on the clipboard, to paste in a terminal."))
        seen = set()
        for tool in self.tools:
            if tool.command and tool.command not in seen:
                seen.add(tool.command)
                r = Adw.ActionRow(title=tool.command, subtitle=tr(tool.title), css_classes=["property"])
                r.set_subtitle_selectable(True)
                r.add_suffix(icon_button("edit-copy-symbolic", _("Copy the command"),
                                         _("Copy {command}").format(command=tool.command),
                                         lambda c=tool.command: self.copy_command(c)))
                g.add(r)
        return g

    def copy_command(self, command):
        self.get_clipboard().set(command)
        self.toast(_("Copied: {command}").format(command=command))

    def refresh(self, *_args):
        threading.Thread(target=self.read_state, daemon=True).start()
        threading.Thread(target=self.read_webcam, daemon=True).start()
        threading.Thread(target=self.read_network, daemon=True).start()
        threading.Thread(target=self.read_boot, daemon=True).start()
        return False

    def read_network(self):
        services = net.let_in(net.HOME)
        if services is not None:      # a switch is on only when the service runs and the firewall lets it in
            services = {s for s in self.net_switches if s in services and net.running(s)}
        nets = net.networks()
        GLib.idle_add(self.show_network, nets, net.default_zone(), services, letin.load())
        GLib.idle_add(self.show_sharing, sharing.load(), nets, sharing.set_up(), sharing.running())

    def read_webcam(self):
        GLib.idle_add(self.show_webcam, webcam.state(), webcam.browsers_installed())

    def read_boot(self):
        GLib.idle_add(self.show_boot, bootopts.next_start(), bootopts.running())

    def read_state(self):
        on = self.t.updates_on()
        state = {"on": on, "paused": on and self.t.paused_until(), "unlock": self.t.DISK_UNLOCK_ON.exists(),
                 "disk": shutil.disk_usage("/var/home" if os.path.isdir("/var/home") else str(Path.home())),
                 "chrome": bool(zoom.chrome_command()), "usual": zoom.uses_usual_browser()}
        ds = health.deployments() or []
        state["staged"] = next((d for d in ds if d.get("staged")), None)
        booted = next((d for d in ds if d.get("booted")), None)
        state["since"] = self.t.when(booted) if booted else ""
        state["boot_low"] = bool(bootspace.boot_low())
        state["setup_done"] = jobs.SETUP_DONE.exists()
        GLib.idle_add(self.show_state, state)

    def show_state(self, s):
        self.home.show(s)
        d, mb = s["disk"], 1_000_000
        self.disk_row.name.set_label(_("{size} free").format(size=human(d.free // mb)))
        self.disk_row.set_subtitle(_("{used} of {total} used").format(used=human(d.used // mb),
                                                                      total=human(d.total // mb)))
        self.disk_bar.set_value(d.used / d.total if d.total else 0)
        self.updates_banner.title.set_label(home_page.updates_words(s))
        self.updates_banner.colour(*(("ek-warn",) if s["paused"] or not s["on"] else ()))
        self.setup_row.set_visible(s["setup_done"])
        self.show_status("updates", _("On. Turn them on or off.") if s["on"] and not s["paused"] else
                         _("Paused. Turn them on or off.") if s["paused"] else _("Off. Turn them on or off."))
        self.show_status("disk-unlock", _("On. Skip the disk password at startup.") if s["unlock"]
                         else _("Off. Skip the disk password at startup."))
        self.usual = s["usual"]
        self.show_status("zoom", _("They open in Chrome.") if s["chrome"] else
                         _("They open in your usual browser. Choose to be asked about Chrome again.") if s["usual"]
                         else _("The first meeting asks whether to install Chrome or use your usual browser."))
        return False

    def show_status(self, key, text):
        for r in self.subtitles.get(key, []):
            r.set_subtitle(text)

    def activate_tool(self, tool):
        if tool.action == "windows":
            self.pick_windows_file()
        elif tool.action == "zoom":
            self.zoom_choice()
        elif where := panel_words.section_page(tool.action):
            self.show(where) if where in self.tabs else self.go(where)
        elif tool.action == "guide":
            self.open_guide()
        elif isinstance(tool.action, str) and tool.action.startswith("guide-"):
            self.go(tool.action)
        elif tool.action == "codecs-remove":
            self.remove_codecs()
        elif tool.action[0] in OURS:
            self.run_tool(tool.title, tool.action)
        elif not spawn(tool.action):
            self.toast(_("{name} didn't start.").format(name=tr(tool.title)))

    def busy(self):
        """The tool that is open: the one started here, or one it started that is still asking something."""
        if self.current:
            return _(self.current)
        return (self.dialogs.open[-1].req.get("title") or _("A tool")) if self.dialogs.open else None

    def run_tool(self, title, argv, after=None):
        """Run one of our tools with its windows on the tool page; after(exit code) once it has ended."""
        busy = self.busy()
        if busy:
            if argv != self.current_argv:
                self.toast(_("{name} is still open. Finish it first.").format(name=busy))
            self.show_tool()
            return
        if not spawn(argv, lambda rc: self.tool_done(rc, after), self.dialogs.path):
            self.toast(_("{name} didn't start.").format(name=_(title)))
            return
        self.current, self.current_argv = title, argv
        self.show_tool()

    def tool_done(self, rc, after):
        self.current = self.current_argv = None
        self.on_dialogs()
        if after:
            after(rc)
        self.refresh()

    def show_tool(self):
        if self.stack.get_visible_child_name() != "tool":
            self.before = self.stack.get_visible_child_name()
        self.dialogs.show(self.busy())
        self.stack.set_visible_child_name("tool")
        self.back.set_visible(True)
        self.waiting.set_revealed(False)

    def on_dialogs(self):
        """A tool asked something: show it. Nothing left open and no tool running: back to the page."""
        if self.dialogs.open:
            self.show_tool()
        elif not self.current and self.stack.get_visible_child_name() == "tool":
            self.go_back()
        elif self.stack.get_visible_child_name() != "tool":
            self.show_waiting()

    def show_waiting(self):
        """On another page while a tool is open: a bar at the top says so, with a button back to it."""
        busy = self.busy()
        if busy:
            self.waiting.set_title(_("{name} is waiting for an answer.").format(name=busy) if self.dialogs.open
                                   else _("{name} is still working.").format(name=busy))
        self.waiting.set_revealed(bool(busy))

    def go_back(self):
        """Back one page. From the tool page, a tool that is open stays open, behind the bar at the top."""
        name = self.before if self.stack.get_visible_child_name() == "tool" else \
            self.trail.pop() if self.trail else self.before
        self.show_page(name)
        self.back.set_visible(bool(self.trail))
        self.show_waiting()

    def on_close(self, _window):
        busy = self.busy()
        if busy:
            self.toast(_("{name} is still open. Close Wheelhouse once it's done.").format(name=busy))
            self.show_tool()
            return True
        self.dialogs.close()
        return False

    def remove_codecs(self):
        d = Adw.AlertDialog(heading=_("Remove the media codecs?"),
                            body=_("Video and audio that need them stop playing. Needs your password and a "
                                   "restart."))
        d.add_response("cancel", _("Cancel"))
        d.add_response("remove", _("Remove"))
        d.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(dialog, response):
            if response == "remove":
                self.run_tool(N_("Remove media codecs"), ["/usr/bin/evenkeel-os-codecs", "remove"],
                              lambda rc: self.toast(_("The codecs are removed. Restart to finish.") if rc == 0 else
                                                    _("The codecs weren't removed.")))
        d.connect("response", answered)
        d.present(self)

    def on_home_button(self, action):
        """The button on the top of Home: what it does depends on what Home is showing."""
        if action == "restart":
            if not boot_page.restart_now():
                self.toast(_(boot_page.RESTART_FAILED))
        elif action == "updates":
            self.run_tool(N_("Automatic updates"), [TOOLS, "updates"])
        elif action == "boot-space":
            self.run_tool(N_("Startup partition"), [TOOLS, "boot-space"])
        else:
            self.activate_tool(next(t for t in self.tools if t.command == "evenkeel-os-update"))

    def on_tab(self, _button, key):
        self.open_tab(key)

    def open_tab(self, key):
        """A tab's page, fresh: no search words, nothing to go back to."""
        self.search.set_text("")
        self.trail.clear()
        self.back.set_visible(False)
        self.show_page(key)
        self.show_waiting()

    def on_search(self, entry):
        words = entry.get_text().lower().split()
        if not words:
            if self.stack.get_visible_child_name() == "search":
                self.open_tab(self.last_tab)
            return
        page = self.stack.get_child_by_name("search")
        page.remove(self.results)
        self.results = Adw.PreferencesGroup(title=_("Matching tools"))
        names = page_names()
        shown = set()
        for tool in self.tools:
            if tool.matches(words) and tool.title not in shown:
                shown.add(tool.title)
                self.results.add(self.row(tool, where=f"{names[TAB_OF[tool.page]]}: {tr(tool.about)}".rstrip(": ")))
        if not shown:
            self.results.set_description(_("No tool matches. Try another word."))
        page.add(self.results)
        self.back.set_visible(False)
        self.show_page("search")
        self.show_waiting()

    def on_drop(self, _target, value, _x, _y, box):
        box.remove_css_class("ek-over")
        files = [f.get_path() for f in value.get_files() if f.get_path()]
        if not files:
            self.toast(_("Save the file to your computer first, then drop it here."))
            return False
        if len(files) > 1:
            self.toast(_("One file at a time: the first one is opening."))
        for f in files[:1]:
            low = f.lower()
            if low.endswith(PACKAGE_TYPES):
                self.run_tool(N_("Install a package file"), [PACKAGES, "install", f])
            elif low.endswith(WINDOWS_TYPES):
                self.run_tool(N_("Windows programs"), [PACKAGES, "windows", f])
            else:
                self.toast(_("Drop an .rpm, .deb, .exe or .msi file."))
                return False
        return bool(files)

    def pick_windows_file(self):
        def picked(path):
            if path is not None:
                self.run_tool(N_("Windows programs"), [PACKAGES, "windows", path])
        open_file(self, _("Pick a Windows program"),
                  (_("Windows programs (.exe, .msi)"), ["*.exe", "*.msi", "*.EXE", "*.MSI"]), picked)

    def zoom_choice(self):
        if not self.usual:
            self.toast(_("Nothing to change: Zoom meetings open in Chrome, or the first one asks."))
            return
        zoom.CHOICE.unlink(missing_ok=True)
        self.toast(_("Done. The next Zoom meeting asks about Chrome again."))
        self.refresh()

    def on_layout(self, button, key):
        if not button.get_active():
            return
        if current_layout() == key:
            return
        if subprocess.run([LAYOUT, key], capture_output=True, check=False).returncode == 0:
            self.home.show_layout(key)
            self.toast(_("Log out and back in to see the new layout."))
            return
        self.toast(_("The layout didn't change."))
        for b in self.layout_buttons:
            if b is not button:
                b.set_active(True)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=6, use_markup=False))

    def show(self, page, at_login=False):
        if page == "guide":
            self.open_guide(at_login)
            return
        key = page if page in self.tabs else "home"
        self.open_tab(key)
        self.present()
        self.tabs[key].grab_focus()      # not the search box, so its hint stays readable


def open_window(tools_module, page="home", first_login=False):
    """Open the window, or bring it to the front on the page asked for; first_login shows the guide."""
    app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS + home_page.CSS + tiles.CSS)

    def command_line(a, cl):
        args = cl.get_arguments()[1:]
        want = next((x.split("=", 1)[1] for x in args if x.startswith("--page=")), page)
        at_login = "--first-login" in args
        win = a.get_active_window()
        if win is None:
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = Window(a, tools_module)
        win.show(want, at_login)
        return 0
    app.connect("command-line", command_line)
    return app.run([TOOLS, f"--page={page}"] + (["--first-login"] if first_login else []))
