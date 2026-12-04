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
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402
import evenkeel_os_bootopts as bootopts  # noqa: E402
import evenkeel_os_bootspace as bootspace  # noqa: E402
import evenkeel_os_guide as guide  # noqa: E402
import evenkeel_os_health as health  # noqa: E402
import evenkeel_os_letin as letin  # noqa: E402
import evenkeel_os_letin_page as letin_page  # noqa: E402
import evenkeel_os_network as net  # noqa: E402
import evenkeel_os_panel_words as panel_words  # noqa: E402
import evenkeel_os_sharing as sharing  # noqa: E402
import evenkeel_os_webcam as webcam  # noqa: E402
import evenkeel_os_yours as yours  # noqa: E402
from evenkeel_os_dialogs import Dialogs  # noqa: E402
from evenkeel_os_ui import N_, _, day_text, grown, human, icon_button, ngettext, short_home, user_folder  # noqa: E402
from evenkeel_os_packages import zoom  # noqa: E402

APP_ID = "io.github.ctsdownloads.evenkeel-os.Tools"
TOOLS = "/usr/bin/evenkeel-os-tools"
ADMIN = ["pkexec", "/usr/libexec/evenkeel-os-tools-admin"]
BOOT_OPTIONS = ["pkexec", "/usr/libexec/evenkeel-os-boot-options"]
PASSWORD_NOT_GIVEN = (126, 127)     # pkexec: the password window was closed, or the password wasn't accepted
PACKAGES = "/usr/bin/evenkeel-os-packages"
LAYOUT = "/usr/bin/evenkeel-os-layout"
OURS = (TOOLS, PACKAGES, "/usr/bin/evenkeel-os-update", "/usr/bin/evenkeel-os-codecs")   # their windows show here
PACKAGE_TYPES = (".rpm", ".deb")
WINDOW_WIDTH = 1040
WINDOW_HEIGHT = 760
DISK_BAR_WIDTH = 180
WINDOWS_TYPES = (".exe", ".msi")
CSS = b"""
.ek-banner { background: #12355b; color: #f4f1ea; border-radius: 18px; padding: 24px; }
.ek-banner .ek-sub { color: #c9d4e2; }
.ek-banner image { color: #2bb3a3; }
.ek-banner button { background: #f4f1ea; color: #12355b; font-weight: bold; }
.ek-banner.ek-home { background: #1f6f68; }
.ek-banner.ek-public { background: #6b3f00; }
.ek-banner.ek-home image, .ek-banner.ek-public image { color: #f4f1ea; }
.ek-banner.ek-warn { background: #7a5600; }
.ek-drop { border: 2px dashed alpha(currentColor, 0.3); border-radius: 18px; padding: 22px; }
.ek-drop.ek-over { border-color: @accent_color; background: alpha(@accent_color, 0.08); }
.ek-layout { border-radius: 16px; padding: 14px; border: 2px solid transparent; }
.ek-layout:checked { border-color: @accent_bg_color; background: alpha(@accent_bg_color, 0.15); }
"""

PAGES = [("overview", N_("Overview"), "go-home-symbolic"),
         ("apps", N_("Apps"), "view-app-grid-symbolic"),
         ("yours", N_("Make it yours"), "applications-graphics-symbolic"),
         ("help", N_("Get help"), "help-about-symbolic"),
         ("updates", N_("Updates"), "software-update-available-symbolic"),
         ("disk", N_("Disk and startup"), "drive-harddisk-symbolic"),
         ("network", N_("Network safety"), "security-high-symbolic"),
         ("sharing", N_("Shared folders"), "folder-remote-symbolic"),
         ("safety", N_("Safety nets"), "edit-undo-symbolic")]
# The sidebar's sections: name, what is in them, icon, and their pages in PAGES order.
SECTIONS = [(N_("Wheelhouse"), N_("Start here: overview, apps, your look and help"),
             "evenkeel-os-ships-wheel-symbolic", ("overview", "apps", "yours", "help")),
            (N_("Engine room"), N_("Updates, disk and startup"), "evenkeel-os-engine-room-symbolic",
             ("updates", "disk")),
            (N_("Crow's nest"), N_("Network safety and shared folders"), "evenkeel-os-crows-nest-symbolic",
             ("network", "sharing")),
            (N_("Anchor"), N_("Undo an update and test the safety nets"), "evenkeel-os-anchor-symbolic", ("safety",))]


def tr(text):
    """Text written with N_() in its own language, for the screen; nothing stays nothing."""
    return _(text) if text else ""


def page_names():
    return {k: _(n) for k, n, _icon in PAGES}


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


def banner(icon, title="", text=""):
    """A coloured banner: an icon, a title and a line under it; returns the box and the two labels."""
    box = Gtk.Box(spacing=20, css_classes=["ek-banner"])
    box.append(Gtk.Image(icon_name=icon, pixel_size=40))
    words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True, valign=Gtk.Align.CENTER)
    head = Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["title-2"])
    sub = Gtk.Label(label=text, xalign=0, wrap=True, css_classes=["ek-sub"])
    words.append(head)
    words.append(sub)
    box.append(words)
    return box, head, sub


def current_layout():
    return subprocess.run([LAYOUT], capture_output=True, text=True, check=False).stdout.strip()


def restart_now():
    """Restart the way the top bar's menu does: open apps are asked to close first."""
    spawn(["gnome-session-quit", "--reboot"])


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

    def matches(self, words):
        text = " ".join([tr(self.title), self.title, tr(self.about), self.about, self.command,
                         tr(self.keywords), self.keywords]).lower()
        return all(w in text for w in words)


def tool_list():
    t = [TOOLS]
    p = [PACKAGES]
    return [
        Tool("overview", N_("Quick fixes"), N_("Undo the last update"),
             N_("Go back to the version from before the last update"),
             "edit-undo-symbolic", t + ["undo-update"], "evenkeel-os-tools undo-update", N_("rollback revert")),
        Tool("overview", N_("Quick fixes"), N_("Free up disk space"), N_("Remove things the computer no longer needs"),
             "user-trash-symbolic", t + ["free-space"], "evenkeel-os-tools free-space", N_("clean storage")),
        Tool("overview", N_("Quick fixes"), N_("Save problem details"),
             N_("A file of recent errors to email to your helper"),
             "document-save-symbolic", t + ["problem-details"], "evenkeel-os-tools problem-details",
             N_("logs report error")),
        Tool("overview", N_("Quick fixes"), N_("Certificate alerts"),
             N_("Security certificates that expired, expire within 30 days or were removed"), "security-high-symbolic",
             t + ["certificates"], "evenkeel-os-tools certificates", N_("certificate ssl tls https trust expire")),
        Tool("overview", N_("Getting started"), N_("Setup checklist"),
             N_("Media codecs, disk unlock, getting apps and Webcam Control, one at a time"),
             "checkbox-checked-symbolic", t + ["setup"], "evenkeel-os-tools setup", N_("first start")),
        Tool("updates", N_("Updating"), N_("System Update"), N_("Update the system, apps, app boxes and Homebrew now"),
             "software-update-available-symbolic", ["/usr/bin/evenkeel-os-update"], "evenkeel-os-update",
             N_("upgrade uupd")),
        Tool("updates", N_("Updating"), N_("Automatic updates"), N_("Turn them on or off"), "alarm-symbolic",
             t + ["updates"], "evenkeel-os-tools updates", N_("pause resume")),
        Tool("updates", N_("Updating"), N_("Update firmware"),
             N_("Updates for the computer's own parts, like the BIOS"),
             "preferences-system-symbolic", t + ["firmware"], "evenkeel-os-tools firmware", N_("fwupd uefi")),
        Tool("safety", N_("If something went wrong"), N_("Undo the last update"),
             N_("Go back to the version from before the last update. Automatic updates then pause for 3 days."),
             "edit-undo-symbolic", t + ["undo-update"], "evenkeel-os-tools undo-update", N_("rollback revert")),
        Tool("apps", N_("Get apps"), N_("Get apps"), N_("Browse and install apps in Bazaar. They update on their own."),
             "system-software-install-symbolic", ["gtk-launch", "io.github.kolunmi.Bazaar"], "",
             N_("bazaar store flathub")),
        Tool("apps", N_("Apps from package files"), N_("Install a package file"),
             N_("Pick an .rpm or .deb file from Downloads"),
             "package-x-generic-symbolic", p + ["install"], "evenkeel-os-packages install", N_("rpm deb")),
        Tool("apps", N_("Apps from package files"), N_("Remove apps"),
             N_("Apps you added from files, Get a VPN or Windows programs"),
             "user-trash-symbolic", p + ["remove"], "evenkeel-os-packages remove", N_("uninstall delete")),
        Tool("apps", N_("Apps from package files"), N_("Start apps at login"),
             N_("Pick which ones open when you log in"),
             "media-playback-start-symbolic", p + ["login"], "evenkeel-os-packages login", N_("autostart")),
        Tool("apps", N_("Fixes and extras"), N_("Repair app boxes"),
             N_("Set a broken box up again. Your files aren't touched."),
             "applications-engineering-symbolic", p + ["repair"], "evenkeel-os-packages repair", N_("distrobox fix")),
        Tool("apps", N_("Fixes and extras"), N_("Media codecs"), N_("Optional formats left out for legal reasons"),
             "applications-multimedia-symbolic", ["/usr/bin/evenkeel-os-codecs", "gui"], "evenkeel-os-codecs gui",
             N_("h264 video audio")),
        Tool("apps", N_("Fixes and extras"), N_("Remove media codecs"), N_("Take the extra formats out again"),
             "edit-delete-symbolic", "codecs-remove", "evenkeel-os-codecs remove", N_("uninstall h264")),
        Tool("apps", N_("More ways to get apps"), N_("Get a VPN"),
             N_("Mullvad, Proton, IVPN or NordVPN, kept up to date"),
             "network-vpn-symbolic", p + ["vpn"], "evenkeel-os-packages vpn", N_("mullvad proton ivpn nordvpn")),
        Tool("apps", N_("More ways to get apps"), N_("Windows programs"),
             N_("Pick an .exe or .msi to get its Linux version"),
             "application-x-executable-symbolic", "windows", "evenkeel-os-packages windows FILE", N_("exe msi")),
        Tool("apps", N_("More ways to get apps"), N_("Zoom meetings"), "", "camera-video-symbolic", "zoom", "",
             N_("chrome")),
        Tool("apps", N_("Meetings in the browser"), N_("Webcam Control"),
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
             "network-transmit-receive-symbolic", "network",
             "pkexec /usr/libexec/evenkeel-os-tools-admin let-in home app SERVICE (or work, public)",
             N_("allow open firewall game server steam minecraft jellyfin plex syncthing localsend")),
        Tool("network", N_("This network"), N_("Open a port"), N_("Let in a port by its number, with a name for it"),
             "list-add-symbolic", "network",
             "pkexec /usr/libexec/evenkeel-os-tools-admin let-in home ports NAME 8080/tcp (or work, public)",
             N_("port number tcp udp allow open firewall forward")),
        Tool("sharing", N_("Shared folders"), N_("Shared folders"),
             N_("Let computers on your Home network open folders you pick, with a password"),
             "folder-remote-symbolic", "sharing",
             "pkexec /usr/libexec/evenkeel-os-tools-admin sharing add FOLDER ro (or rw)",
             N_("samba smb share sharing windows mac network folder files nas")),
        Tool("disk", N_("Disk space"), N_("Free up disk space"), N_("Remove old system versions and unused app parts"),
             "user-trash-symbolic", t + ["free-space"], "evenkeel-os-tools free-space", N_("clean storage")),
        Tool("disk", N_("Starting the computer"), N_("Unlock disk automatically"),
             N_("Skip the disk password at startup. Uses the computer's security chip."), "channel-secure-symbolic",
             t + ["disk-unlock"], "evenkeel-os-tools disk-unlock", N_("tpm luks encryption")),
        Tool("disk", N_("Boot options"), N_("Boot options"),
             N_("Fixes for screen flicker and drive freezes, or your own kernel settings"),
             "preferences-other-symbolic",
             "bootopts", "pkexec /usr/libexec/evenkeel-os-boot-options set SETTING... (the full list)",
             N_("kernel arguments karg kargs grub flicker psr panel replay amdgpu i915 xe nvme freeze")),
        Tool("disk", N_("Starting the computer"), N_("Restart into BIOS settings"),
             N_("Open the computer's own settings screen"),
             "system-reboot-symbolic", t + ["bios"], "evenkeel-os-tools bios", N_("uefi firmware setup")),
        Tool("yours", N_("Desktop layout"), N_("Desktop layout"),
             N_("Standard top bar, or Windows-style bottom bar and start menu"),
             "view-grid-symbolic", "layout", "evenkeel-os-layout windows (or current)",
             N_("taskbar start menu windows-style dock top bar")),
        Tool("yours", N_("Colors and wallpaper"), N_("Accent color and wallpaper"),
             N_("Teal to start. Folder icons follow whatever color you pick."), "applications-graphics-symbolic",
             ["gnome-control-center", "background"], "", N_("theme folder appearance background")),
        Tool("yours", N_("Light and dark"), N_("Light and dark"),
             N_("Switch to the dark style at sunset, or at times you pick"),
             "weather-clear-night-symbolic", "yours", "",
             N_("dark mode light mode schedule night sunset sunrise theme")),
        Tool("yours", N_("Wallpaper slideshow"), N_("Wallpaper slideshow"),
             N_("Change the wallpaper to the next picture in a folder"),
             "image-x-generic-symbolic", "yours", "", N_("background pictures photos rotate change")),
        Tool("yours", N_("Fonts and text"), N_("Fonts and text size"),
             N_("Pick the fonts for menus, documents and code"),
             "font-x-generic-symbolic", "yours", "", N_("font typeface bigger smaller text scaling large text")),
        Tool("help", N_("How to do things"), N_("EvenKeelOS guide"),
             N_("How to do things, step by step: the desktop, files, apps and more"), "help-about-symbolic",
             "guide", "evenkeel-os-tools --page=guide", N_("guide manual help how to tutorial windows beginner")),
        *[Tool("help", N_("How to do things"), title, about, icon, f"guide-{key}", "",
               "guide how to " + " ".join(f"{h} {_(h)}" for h, _steps in articles))
          for key, title, icon, about, articles in guide.TOPICS],
        Tool("help", N_("Something not right?"), N_("Undo the last update"),
             N_("If it started after an update, go back to the version from before it"), "edit-undo-symbolic",
             t + ["undo-update"], "evenkeel-os-tools undo-update", N_("rollback revert")),
        Tool("help", N_("Something not right?"), N_("Save problem details"),
             N_("Makes one file of recent errors. Email it to your helper."), "document-save-symbolic",
             t + ["problem-details"], "evenkeel-os-tools problem-details", N_("logs report error")),
        Tool("safety", N_("Check that it can't break"), N_("Test automatic rollback"),
             N_("Check that the computer goes back by itself when a new version won't start, and puts back deleted "
                "settings"), "view-refresh-symbolic", t + ["test-rollback"], "evenkeel-os-tools test-rollback",
             N_("greenboot repair settings")),
        Tool("safety", N_("Check that it can't break"), N_("Test warning messages"),
             N_("See the warnings for full firmware storage, a full startup partition and disk unlock"),
             "dialog-warning-symbolic", t + ["test-messages"], "evenkeel-os-tools test-messages",
             N_("firmware efivarfs nvram secure boot boot partition tpm")),
    ]


class Window(Adw.ApplicationWindow):
    def __init__(self, app, tools_module):
        width, height = grown(WINDOW_WIDTH, WINDOW_HEIGHT, Gdk)
        super().__init__(application=app, title=_("EvenKeelOS Wheelhouse"), default_width=width, default_height=height)
        self.t = tools_module
        self.text_size = Gio.Settings.new("org.gnome.desktop.interface")      # kept, or its signal stops
        self.text_size.connect("changed::text-scaling-factor", lambda *_args: self.fit_to_text())
        self.tools = tool_list()
        self.toasts = Adw.ToastOverlay()
        self.subtitles = {}          # Tool -> its row, for rows whose text shows the current state
        self.current = None          # the tool running now: one at a time, its windows on the "tool" page
        self.current_argv = None
        self.before = "overview"     # the page to go back to from the tool page
        self.dialogs = Dialogs(self, self.on_dialogs)
        self.banner = None
        self.usual = False           # Zoom meetings open in the usual browser; read with the rest of the state
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        for key, _name, _icon in PAGES:
            self.stack.add_named(self.page(key), key)
        self.set_shown(N_("Certificate alerts"), False)         # on Overview only while a certificate needs attention
        self.results = Adw.PreferencesGroup()
        search_page = Adw.PreferencesPage()
        search_page.add(self.results)
        self.stack.add_named(search_page, "search")
        self.stack.add_named(self.dialogs.widget, "tool")
        self.trail = []              # pages the back arrow returns to, newest last
        self.guide_pages()
        content = self.build_content()
        side_view = self.build_sidebar()
        self.build_split(side_view, content)
        self.connect("close-request", self.on_close)
        self.refresh()

    def build_content(self):
        """The right side: the pages under a header with the back arrow, and the bar for a tool left open."""
        self.content_title = Adw.WindowTitle(title=_("Overview"))
        content_bar = Adw.HeaderBar(title_widget=self.content_title)
        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text=_("Back"), visible=False)
        self.back.connect("clicked", lambda *_args: self.go_back())
        content_bar.pack_start(self.back)
        content = Adw.ToolbarView(content=self.stack)
        content.add_top_bar(content_bar)
        self.waiting = Adw.Banner(button_label=_("Show"))     # a tool is open while another page is shown
        self.waiting.connect("button-clicked", lambda *_args: self.show_tool())
        content.add_top_bar(self.waiting)
        return content

    def build_sidebar(self):
        """The left side: the search box and the list of pages."""
        self.search = Gtk.SearchEntry(placeholder_text=_("Search tools"), margin_start=10, margin_end=10,
                                      margin_bottom=6)
        self.search.connect("search-changed", self.on_search)
        self.search.connect("activate", lambda *_args: self.split.set_show_content(True))
        self.sidebar = Gtk.ListBox(css_classes=["navigation-sidebar"])
        icons = {k: i for k, _name, i in PAGES}
        self.page_rows = {}
        for name, about, icon, keys in SECTIONS:
            self.sidebar.append(self.section_heading(name, about, icon))
            for key in keys:
                box = Gtk.Box(spacing=12, margin_top=6, margin_bottom=6, margin_start=18)
                box.append(Gtk.Image.new_from_icon_name(icons[key]))
                box.append(Gtk.Label(label=page_names()[key], xalign=0, wrap=True, hexpand=True))
                r = Gtk.ListBoxRow(child=box)
                r.key = key
                self.page_rows[key] = r
                self.sidebar.append(r)
        self.sidebar.connect("row-selected", self.on_page)
        self.sidebar.connect("row-activated", self.on_page)       # the page already shown, picked again after a search
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        side.append(self.search)
        side.append(Gtk.ScrolledWindow(child=self.sidebar, vexpand=True))
        side_view = Adw.ToolbarView(content=side)
        side_view.add_top_bar(Adw.HeaderBar(title_widget=Adw.WindowTitle(title=_("EvenKeelOS Wheelhouse"))))
        return side_view

    def fit_to_text(self):
        """Resize at once when the text size changes, to the size the window would open at now."""
        if not (self.is_maximized() or self.is_fullscreen()):
            self.set_default_size(*grown(WINDOW_WIDTH, WINDOW_HEIGHT, Gdk))

    @staticmethod
    def section_heading(name, about, icon):
        """A sidebar heading over its pages: not a page itself, so it can't be picked."""
        top = Gtk.Box(spacing=12)
        top.append(Gtk.Image.new_from_icon_name(icon))
        top.append(Gtk.Label(label=_(name), xalign=0, wrap=True, hexpand=True, css_classes=["heading"]))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=12, margin_start=6)
        box.append(top)
        box.append(Gtk.Label(label=_(about), xalign=0, wrap=True, margin_start=28,
                             css_classes=["caption", "dim-label"]))
        return Gtk.ListBoxRow(child=box, selectable=False, activatable=False, focusable=False)

    def build_split(self, side_view, content):
        """Put the two sides together, folding into one at a narrow width."""
        split = Adw.NavigationSplitView(sidebar=Adw.NavigationPage(child=side_view, title=_("Wheelhouse")),
                                        content=Adw.NavigationPage(child=content, title=_("Overview")),
                                        min_sidebar_width=230, max_sidebar_width=260)
        self.split = split
        self.toasts.set_child(split)
        self.set_content(self.toasts)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        bp.add_setter(split, "collapsed", True)
        self.add_breakpoint(bp)

    def page(self, key):
        page = Adw.PreferencesPage()
        self.page_start(key, page)
        self.tool_groups(key, page)
        self.page_end(key, page)
        return page

    def page_start(self, key, page):
        """The sections a page has above its tool rows."""
        banners = {"overview": self.overview_banner, "apps": self.drop_zone, "disk": self.disk_space,
                   "yours": self.layout_picker}
        sections = {"network": self.network_page, "sharing": self.sharing_page}
        if key in banners:
            page.add(banners[key]())
        if key in sections:
            sections[key](page)

    def tool_groups(self, key, page):
        """The page's tool rows, in a group for each heading."""
        groups = {}
        for tool in self.tools:
            if tool.page != key or panel_words.section_page(tool.action):      # a section
                continue
            if tool.group not in groups:
                groups[tool.group] = Adw.PreferencesGroup(title=_(tool.group))
                page.add(groups[tool.group])
            groups[tool.group].add(self.row(tool))

    def page_end(self, key, page):
        """The sections a page has below its tool rows."""
        if key == "updates":
            g = Adw.PreferencesGroup(title=_("Apps from their own download sources"))
            g.add(Adw.ActionRow(title=_("Checked every day too"),
                                subtitle=_("VPNs, codecs and apps added to the system, while automatic updates are "
                                           "on. New versions start at the next restart."),
                                icon_name="view-refresh-symbolic"))
            page.add(g)
        if key == "apps":
            self.webcam_section(page)
        if key == "disk":
            self.boot_section(page)
        if key == "yours":
            for g in yours.Yours(self).groups():
                page.add(g)
        if key == "help":
            page.add(self.terminal_list())

    def row(self, tool, where=""):
        r = Adw.ActionRow(title=tr(tool.title), subtitle=where or tr(tool.about), activatable=True)
        r.add_prefix(Gtk.Image.new_from_icon_name(tool.icon))
        r.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        r.connect("activated", lambda *_args: self.activate_tool(tool))
        if not where:
            self.subtitles.setdefault(tool.title, []).append(r)
        return r

    def overview_banner(self):
        g = Adw.PreferencesGroup()
        box, self.banner_title, self.banner_sub = banner("object-select-symbolic")
        self.banner_icon = box.get_first_child()
        self.banner_action = ""
        self.banner_button = Gtk.Button(valign=Gtk.Align.CENTER, css_classes=["pill"], visible=False)
        self.banner_button.connect("clicked", self.on_banner_button)
        box.append(self.banner_button)
        self.banner = box
        g.add(box)
        return g

    def drop_zone(self):
        g = Adw.PreferencesGroup()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["ek-drop"])
        box.append(Gtk.Image(icon_name="document-send-symbolic", pixel_size=32))
        box.append(Gtk.Label(label=_("Drop a file here"), css_classes=["title-4"]))
        box.append(Gtk.Label(label=_("An .rpm or .deb installs the app. An .exe or .msi gets its Linux version."),
                             wrap=True, justify=Gtk.Justification.CENTER, css_classes=["dim-label"]))
        target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        target.connect("enter", lambda *_args: box.add_css_class("ek-over") or Gdk.DragAction.COPY)
        target.connect("leave", lambda *_args: box.remove_css_class("ek-over"))
        target.connect("drop", self.on_drop, box)
        box.add_controller(target)
        g.add(box)
        return g

    def disk_space(self):
        g = Adw.PreferencesGroup(title=_("Disk space"))
        self.disk_row = Adw.ActionRow(title=_("Reading the disk"))
        self.disk_bar = Gtk.LevelBar(min_value=0, max_value=1, valign=Gtk.Align.CENTER, width_request=DISK_BAR_WIDTH)
        self.disk_row.add_suffix(self.disk_bar)
        g.add(self.disk_row)
        return g

    def layout_picker(self):
        g = Adw.PreferencesGroup(title=_("Desktop layout"),
                                 description=_("A new layout shows after you log out and back in. It changes only "
                                               "your own desktop."))
        box = Gtk.Box(spacing=16, homogeneous=True)
        now = current_layout() or "current"
        first = None
        self.layout_buttons = []
        for key, name, about in (("current", _("Standard"), _("Top bar, apps from the bottom dock")),
                                 ("windows", _("Windows-style"), _("Bottom bar and a start menu"))):
            b = Gtk.ToggleButton(css_classes=["ek-layout"], active=key == now, group=first)
            first = first or b
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            head = Gtk.Box(spacing=8)
            head.append(Gtk.Label(label=name, xalign=0, hexpand=True, css_classes=["heading"]))
            tick = Gtk.Image(icon_name="object-select-symbolic", visible=key == now)
            b.connect("toggled", lambda btn, i=tick: i.set_visible(btn.get_active()))
            head.append(tick)
            inner.append(head)
            inner.append(Gtk.Label(label=about, xalign=0, css_classes=["dim-label"]))
            b.set_child(inner)
            b.connect("toggled", self.on_layout, key)
            self.layout_buttons.append(b)
            box.append(b)
        g.add(box)
        return g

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
        g.add(banner("help-about-symbolic", title, text)[0])
        return g

    @staticmethod
    def guide_target(show):
        kind, _sep, key = show.partition(":")
        if kind == "page":
            return page_names()[key]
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

    def page_title(self, name):
        if name == "guide":
            return _(guide.TITLE)
        if name.startswith("guide-"):
            return _(guide.topic(name[len("guide-"):])[1])
        return page_names().get(name, _("Search"))

    def go(self, name):
        """Open a page from inside another; the back arrow returns, one page at a time."""
        here = self.stack.get_visible_child_name()
        if here != name:
            self.trail.append(self.before if here == "tool" else here)
        self.show_page(name)
        self.back.set_visible(True)
        self.show_waiting()
        self.split.set_show_content(True)

    def show_page(self, name):
        self.stack.set_visible_child_name(name)
        self.content_title.set_title(self.page_title(name))

    def open_guide(self, at_login=False):
        if at_login:
            self.guide_hide.set_visible(True)
        self.go(f"guide-{guide.WELCOME}" if at_login else "guide")
        self.present()

    def on_guide_hide(self, button):
        try:
            if button.get_active():
                self.t.STATE.mkdir(parents=True, exist_ok=True)
                self.t.GUIDE_HIDDEN.touch()
            else:
                self.t.GUIDE_HIDDEN.unlink(missing_ok=True)
        except OSError:
            self.toast(_("That couldn't be saved."))

    def network_page(self, page):
        """Which place the network you're on is, every saved network's place, and what each place lets in."""
        box, self.net_title, self.net_sub = banner("security-high-symbolic", _("Checking the network…"))
        self.net_fix = Gtk.Button(label=_("Fix"), valign=Gtk.Align.CENTER, css_classes=["pill"], visible=False)
        self.net_fix.connect("clicked", lambda *_args: self.admin(["firewall", "default"],
                                                                  _("New networks are a Public place now.")))
        box.append(self.net_fix)
        self.net_banner = box
        g = Adw.PreferencesGroup()
        g.add(box)
        page.add(g)
        self.net_list = Adw.PreferencesGroup(title=_("Your networks"),
                                             description=_("Home lets in phones, file sharing and apps you run. Work "
                                                           "and a Public place let nothing in."))
        page.add(self.net_list)
        self.net_rows = []
        g = Adw.PreferencesGroup(title=_("Also let in, on Home"),
                                 description=_("Not on Work or a Public place. Each change asks for your password."))
        self.net_switches = {}
        for service, title, about in (("ssh", _("Log in from another computer (SSH)"), _("Off unless you need it")),
                                      ("ipp", _("Share my printer"), _("Other computers print to a printer plugged "
                                                                       "into this one"))):
            row = Adw.SwitchRow(title=title, subtitle=about, sensitive=False)
            row.connect("notify::active", self.on_net_switch, service)
            self.net_switches[service] = row
            g.add(row)
        page.add(g)
        self.let_in = letin_page.LetIn(self)
        page.add(self.let_in.group)
        self.net_updating = False

    def show_network(self, nets, default, services, let_in):
        self.net_updating = True
        shown = panel_words.network_banner(nets, default)
        self.net_title.set_label(shown.title)
        self.net_sub.set_label(shown.line)
        for css in ("ek-warn", "ek-home", "ek-public"):
            self.net_banner.remove_css_class(css)
        for css in shown.colours:
            self.net_banner.add_css_class(css)
        self.net_fix.set_visible(shown.can_fix)
        self.fill_network_list(nets, default)
        for service, row in self.net_switches.items():
            row.set_sensitive(services is not None)
            row.set_active(bool(services) and service in services)
        self.let_in.show(let_in, shown.here)
        self.net_updating = False

    def fill_network_list(self, nets, default):
        """A row for each saved network, or one saying there are none."""
        for row in self.net_rows:
            self.net_list.remove(row)
        self.net_rows = []
        for n in nets:
            self.add_network_row(self.network_row(n, default))
        if not nets:
            self.add_network_row(Adw.ActionRow(title=_("No saved networks yet")))

    def add_network_row(self, row):
        self.net_list.add(row)
        self.net_rows.append(row)

    def network_row(self, network, default):
        """One saved network's row: a fixed Public place for open Wi-Fi, a drop-down for the rest."""
        zone = network.zone or default or net.PUBLIC
        if network.fixed_public:
            return self.open_wifi_row(network, zone)
        choices, picked = panel_words.place_choices(zone)
        row = Adw.ComboRow(title=network.name, model=Gtk.StringList.new(choices),
                           subtitle=panel_words.place_line(network), use_markup=False)
        row.set_selected(picked)
        row.connect("notify::selected", self.on_place, network)
        return row

    def open_wifi_row(self, network, zone):
        row = Adw.ActionRow(title=network.name, use_markup=False, subtitle=panel_words.open_wifi_line(network, zone))
        if zone == net.PUBLIC:
            row.add_suffix(Gtk.Label(label=_(net.PLACES[net.PUBLIC]), css_classes=["dim-label"]))
        else:       # set another way (a terminal); open Wi-Fi shouldn't let anything in
            fix = Gtk.Button(label=_("Make it a Public place"), valign=Gtk.Align.CENTER)
            fix.connect("clicked", lambda *_, n=network: self.save_place(n, net.PUBLIC))
            row.add_suffix(fix)
        return row

    def on_place(self, row, _param, network):
        zones = list(net.PLACES)
        if self.net_updating or row.get_selected() >= len(zones):
            return
        self.save_place(network, zones[row.get_selected()])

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

    def on_net_switch(self, row, _param, service):
        if not self.net_updating:
            self.admin(["firewall", service, "on" if row.get_active() else "off"],
                       (_("{name}: on.") if row.get_active() else _("{name}: off.")).format(name=row.get_title()))

    def admin(self, args, done_text):
        """A firewall change as administrator (asks for the password); the page shows what really happened."""
        def done(rc):
            self.toast(done_text if rc == 0 else _("Nothing changed."))
            self.refresh()
        if not spawn(ADMIN + args, done):
            self.toast(_("Nothing changed."))
            self.refresh()

    def sharing_page(self, page):
        """Whether sharing is on and working here, the sharing password, and the folders shared."""
        box, self.share_title, self.share_sub = banner("folder-remote-symbolic", _("Checking sharing…"))
        self.share_banner = box
        g = Adw.PreferencesGroup()
        g.add(box)
        page.add(g)
        g = Adw.PreferencesGroup(title=_("Sharing"), description=_(
            "For everyone on this computer, on Home networks only, never on Work or a Public place. Changes ask for "
            "an administrator password."))
        self.share_switch = Adw.SwitchRow(title=_("Share folders on Home networks"), sensitive=False,
                                          use_markup=False)
        self.share_switch.connect("notify::active", self.on_share_switch)
        g.add(self.share_switch)
        self.share_pw = Adw.ActionRow(title=_("Sharing password"))
        self.share_pw_button = Gtk.Button(label=_("Set"), valign=Gtk.Align.CENTER)
        self.share_pw_button.connect("clicked", lambda *_args: self.ask_share_password(False))
        self.share_pw.add_suffix(self.share_pw_button)
        g.add(self.share_pw)
        page.add(g)
        self.share_list = Adw.PreferencesGroup(title=_("Folders"), description=_(
            "Other computers open these as you, so whatever they save belongs to you."))
        add = Gtk.Button(label=_("Add a folder"), valign=Gtk.Align.CENTER)
        add.connect("clicked", lambda *_args: self.pick_share_folder())
        self.share_list.set_header_suffix(add)
        page.add(self.share_list)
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
        self.share_title.set_label(title)
        self.share_sub.set_label(sub)
        self.share_banner.remove_css_class("ek-warn")
        if warn:
            self.share_banner.add_css_class("ek-warn")
        on = next((n for n in nets if n.device), None)
        away = on is not None and not home
        self.share_switch.set_sensitive(not away and (ready or state["on"]))   # off works where smb.conf was replaced
        self.share_switch.set_active(state["on"] and not away)
        self.share_switch.set_subtitle(
            # Translators: {place} is a phrase such as "a Work network" or "a Public place".
            _("Off here: {name} is {place}.").format(
                name=on.name, place=panel_words.place_words(on.zone or net.PUBLIC)) + " " +
            (_("It comes back on by itself on a Home network.") if state["on"] else
             _("Turn it on from a Home network.")) if away else "")
        self.share_pw.set_subtitle(
            _("Other computers ask for your user name, {user}, and this password. It isn't your login "
              "password.").format(user=user) + ("" if has_pw else " " + _("Not set yet.")))
        self.share_pw_button.set_label(_("Change") if has_pw else _("Set"))
        for row in self.share_rows:
            self.share_list.remove(row)
        self.share_rows = []
        for f in (f for f in state["folders"] if f["owner"] == user):
            where = short_home(f["path"])
            row = Adw.ActionRow(title=f["name"], subtitle=where if os.path.isdir(f["path"]) else
                                _("{path}. Folder not found: it was moved or deleted.").format(path=where),
                                use_markup=False)
            mode = Gtk.DropDown.new_from_strings([_(m) for m in sharing.MODES.values()])
            mode.set_valign(Gtk.Align.CENTER)
            mode.set_selected(list(sharing.MODES).index(f["mode"]))
            mode.connect("notify::selected", self.on_share_mode, f)
            row.add_suffix(mode)
            row.add_suffix(icon_button(
                "user-trash-symbolic", _("Stop sharing it"), _("Stop sharing {name}").format(name=f["name"]),
                lambda f=f: self.admin_reply(["sharing", "remove", f["path"]],
                                             _("{name} isn't shared now.").format(name=f["name"]))))
            self.share_list.add(row)
            self.share_rows.append(row)
        if not self.share_rows:
            row = Adw.ActionRow(title=_("No folders shared yet"), subtitle=_("Add a folder from your home folder."))
            self.share_list.add(row)
            self.share_rows.append(row)
        self.share_updating = False

    def on_share_switch(self, row, _param):
        if self.share_updating:
            return
        if row.get_active() and GLib.get_user_name() not in self.share_state["passwords"]:
            self.share_updating = True
            row.set_active(False)
            self.share_updating = False
            self.ask_share_password(True)
            return
        self.admin_reply(["sharing", "on" if row.get_active() else "off"],
                         _("Sharing is on.") if row.get_active() else _("Sharing is off."))

    def on_share_mode(self, drop, _param, folder):
        if self.share_updating:
            return
        mode = list(sharing.MODES)[drop.get_selected()]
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

    def webcam_section(self, page):
        """Webcam Control's switch, off until turned on, with Install Brave and Install Chrome when neither is there."""
        g = Adw.PreferencesGroup(title=_("Meetings in the browser"))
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
        page.add(g)
        self.webcam_updating = self.webcam_busy = False

    def show_webcam(self, state, browsers):
        """What was read; nothing while a change is waiting for its password, so the switch doesn't jump back."""
        if self.webcam_busy:
            return False
        self.webcam_updating = True         # set_active below calls on_webcam_switch at once
        self.webcam_switch.set_sensitive(True)
        self.webcam_switch.set_active(state == "on")
        self.webcam_switch.set_subtitle(panel_words.webcam_line(state, browsers))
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

    def boot_section(self, page):
        """Common fixes as switches and your own settings, saved together with Apply; what's in use and what's next."""
        g = Adw.PreferencesGroup(title=_("Boot options"), description=_(
            "Settings the computer starts with. Pick them, then click Apply. Saving takes about a minute and asks "
            "for an administrator password; the change starts at the next restart, and the version before stays "
            "as the fallback."))
        self.boot_status = Adw.ActionRow(title=_("Checking…"))
        self.boot_spinner = Adw.Spinner(visible=False)
        self.boot_status.add_prefix(self.boot_spinner)
        self.boot_button = Gtk.Button(label=_("Restart now"), valign=Gtk.Align.CENTER, visible=False)
        self.boot_button.connect("clicked", self.on_boot_button)
        self.boot_status.add_suffix(self.boot_button)
        g.add(self.boot_status)
        self.boot_pending = Adw.ActionRow(title=_("Not saved yet"), subtitle=_("Click Apply when you're ready."),
                                          visible=False)
        for label, handler, style in ((_("Cancel"), self.on_boot_cancel, []),
                                      (_("Apply"), self.on_boot_apply, ["suggested-action"])):
            b = Gtk.Button(label=label, valign=Gtk.Align.CENTER, css_classes=style)
            b.connect("clicked", lambda *_args, h=handler: h())
            self.boot_pending.add_suffix(b)
        g.add(self.boot_pending)
        page.add(g)
        g = Adw.PreferencesGroup(title=_("Common fixes"), description=_(
            "Fixes many people use. Each one can cost a little battery, so turn one on only for a problem you "
            "have."))
        self.boot_switches = []
        for settings, title, about in bootopts.COMMON:
            row = Adw.SwitchRow(title=_(title), sensitive=False)
            row.connect("notify::active", self.on_boot_switch, settings)
            self.boot_switches.append((row, settings, about))
            g.add(row)
        page.add(g)
        self.boot_own = Adw.PreferencesGroup(title=_("Your own settings"))
        self.boot_entry = Adw.EntryRow(title=_("Add a setting, like amdgpu.abmlevel=0"), show_apply_button=True)
        self.boot_entry.connect("apply", self.on_boot_add)
        self.boot_own.add(self.boot_entry)
        page.add(self.boot_own)
        self.boot_rows, self.boot_on, self.boot_want = [], [], []
        self.boot_seen = (None, [])         # (the next start's settings, this start's), as last read
        self.boot_busy = self.boot_updating = self.boot_dirty = False
        self.boot_failed = ""

    def show_boot(self, upcoming, running):
        """upcoming: the settings the next start uses (None: unreadable); running: the ones this start used."""
        if upcoming != self.boot_seen[0]:       # the next start changed: an old failure no longer applies
            self.boot_failed = ""
        self.boot_seen = (upcoming, running)
        if self.boot_busy:      # saving: the progress stays until it has finished
            return
        upcoming = upcoming or []
        common = [s for s in upcoming if s in bootopts.COMMON_SETTINGS]
        self.boot_on = bootopts.merged(common, [s for s in bootopts.added() if s in upcoming])   # typed ones win
        if not self.boot_dirty:      # picks not saved yet stay picked
            self.boot_want = list(self.boot_on)
        self.show_boot_choices()
        self.show_boot_status()

    def show_boot_choices(self):
        """The switches and your own settings as picked; each switch also says what's in use and what's next."""
        upcoming, running = self.boot_seen
        free = upcoming is not None and not self.boot_busy
        self.boot_updating = True
        for row, settings, about in self.boot_switches:
            row.set_sensitive(free)
            row.set_active(all(s in self.boot_want for s in settings))
            status = bootopts.switch_status(settings, running, upcoming or [])
            row.set_subtitle(" ".join(x for x in (_(status) if status else "", f"{_(about)}.", " ".join(settings))
                                      if x))
        self.boot_updating = False
        self.boot_entry.set_sensitive(free)
        for row in self.boot_rows:
            self.boot_own.remove(row)
        self.boot_rows = []
        for s in (s for s in self.boot_want if s not in bootopts.COMMON_SETTINGS):
            row = Adw.ActionRow(title=s, subtitle=bootopts.risk(s) or _("Added by you"))
            row.add_suffix(icon_button(
                "user-trash-symbolic", _("Take it out"), _("Take out {setting}").format(setting=s),
                lambda s=s: self.boot_pick([x for x in self.boot_want if x != s]), sensitive=free))
            self.boot_own.add(row)
            self.boot_rows.append(row)
        self.boot_dirty = self.boot_dirty and sorted(self.boot_want) != sorted(self.boot_on)
        self.boot_pending.set_visible(free and self.boot_dirty)

    def show_boot_status(self):
        upcoming, running = self.boot_seen
        title, sub, restart = bootopts.status_words(upcoming, running, self.boot_on, self.boot_failed)
        self.boot_status.set_title(title)
        self.boot_status.set_subtitle(sub)
        self.boot_spinner.set_visible(False)
        self.boot_button.set_visible(restart)

    def boot_pick(self, want):
        """A change picked but not saved: Apply saves it, Cancel puts back what's saved."""
        self.boot_want, self.boot_failed, self.boot_dirty = want, "", True
        self.show_boot_choices()
        self.show_boot_status()

    def on_boot_button(self, _button):
        restart_now()

    def on_boot_switch(self, row, _param, settings):
        if self.boot_updating or self.boot_busy:
            return
        self.boot_pick(bootopts.merged(self.boot_want, list(settings)) if row.get_active()
                       else [s for s in self.boot_want if s not in settings])

    def on_boot_cancel(self):
        self.boot_dirty, self.boot_failed = False, ""
        self.show_boot(*self.boot_seen)

    def on_boot_apply(self):
        self.boot_apply(self.boot_want)

    def on_boot_add(self, entry):
        if self.boot_busy:
            return
        settings = entry.get_text().split()
        problems = [bootopts.problem(s) for s in settings if bootopts.problem(s)]
        if not settings or problems:
            self.toast(problems[0] if problems else _("Type a setting first."))
            return
        upcoming = self.boot_seen[0] or []
        had = [s for s in settings if s in upcoming and s not in self.boot_on]
        if had:     # the system's own: taking it out isn't Wheelhouse's to do, so it isn't listed here
            self.toast(_("The computer already starts with {setting}.").format(setting=had[0]))
            return
        risky = [(s, bootopts.risk(s)) for s in settings if bootopts.risk(s)]
        new = bootopts.merged(self.boot_want, settings)
        if not risky:
            entry.set_text("")
            self.boot_pick(new)
            return
        d = Adw.AlertDialog(heading=_("This setting is risky"),
                            body="\n\n".join(f"{s}: {why}" for s, why in risky) + "\n\n" +
                            _("Add it only if you know you need it. If the computer then won't start, automatic "
                              "rollback goes back to the version before."))
        d.add_response("cancel", _("Cancel"))
        d.add_response("add", _("Add anyway"))
        d.set_response_appearance("add", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_default_response("cancel")
        d.set_close_response("cancel")

        def answered(_dialog, response):
            if response == "add":
                entry.set_text("")
                self.boot_pick(new)
        d.connect("response", answered)
        d.present(self)

    def boot_apply(self, settings):
        """One change at a time, shown as it goes: saving, then done (restart) or why it didn't work."""
        self.boot_busy, self.boot_failed = True, ""
        self.show_boot_choices()
        self.boot_status.set_title(_("Saving your change. This takes about a minute."))
        self.boot_status.set_subtitle(_("Don't restart until it says it's done."))
        self.boot_spinner.set_visible(True)
        self.boot_button.set_visible(False)
        self.helper_reply(BOOT_OPTIONS + ["set", *settings], None, after_any=self.boot_done)

    def boot_done(self):
        """The helper ended: until the refresh reads the next start, the row says it's checking."""
        self.boot_busy = False
        rc, said = self.last_reply
        cancelled = rc in PASSWORD_NOT_GIVEN       # the picks stay picked, to apply again
        self.boot_failed = said if rc and not cancelled else ""
        self.boot_dirty = cancelled
        self.boot_status.set_title(_("Checking…"))
        self.boot_status.set_subtitle("")
        self.boot_spinner.set_visible(False)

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
        state["certs"] = len(self.t.cert_alerts() or [])
        state["boot_low"] = bool(bootspace.boot_low())
        GLib.idle_add(self.show_state, state)

    def show_state(self, s):
        if s["staged"]:
            title, sub, button, warn = (_("A new version is ready"), _("It starts when you restart the computer."),
                                        ("restart", N_("Restart now")), False)
        elif s["paused"]:
            title, sub, button, warn = (_("Automatic updates are paused until {day}").format(
                                            day=day_text(s["paused"])),
                                        _("After an undo, so the same update doesn't come straight back. They turn "
                                          "back on by themselves."), ("updates", N_("Resume now")), True)
        elif not s["on"]:
            title, sub, button, warn = (_("Automatic updates are off"),
                                        _("Nothing updates until you run System Update."), ("updates", N_("Turn on")),
                                        True)
        elif s["certs"]:
            n = s["certs"]
            title, sub, button, warn = (ngettext("A certificate needs attention", "{n} certificates need attention",
                                                 n).format(n=n),
                                        _("A security certificate expired, expires within 30 days, or was removed."),
                                        ("certificates", N_("Details")), True)
        elif s["boot_low"]:
            title, sub, button, warn = (_("The startup partition is nearly full"),
                                        _("It has less room than one new version needs."),
                                        ("boot-space", N_("Details")), True)
        else:
            title, sub, button, warn = (_("Your computer is in good shape"), _("Automatic updates are on."),
                                        ("update", N_("Update now")), False)
        if s["since"]:
            sub += " " + _("This version is from {when}.").format(when=s["since"])
        self.banner_title.set_label(title)
        self.banner_sub.set_label(sub)
        self.banner_action, label = button
        self.banner_button.set_label(_(label))
        self.banner.remove_css_class("ek-warn")
        self.banner_icon.set_from_icon_name("emblem-important-symbolic" if warn else "object-select-symbolic")
        if warn:
            self.banner.add_css_class("ek-warn")
        self.banner_button.set_visible(True)
        self.set_shown(N_("Certificate alerts"), bool(s["certs"]))
        d, mb = s["disk"], 1_000_000
        self.disk_row.set_title(_("{size} free").format(size=human(d.free // mb)))
        self.disk_row.set_subtitle(_("{used} of {total} used").format(used=human(d.used // mb),
                                                                      total=human(d.total // mb)))
        self.disk_bar.set_value(d.used / d.total if d.total else 0)
        self.set_subtitle(N_("Automatic updates"), _("On. Turn them on or off.") if s["on"] and not s["paused"] else
                          _("Paused. Turn them on or off.") if s["paused"] else _("Off. Turn them on or off."))
        self.set_subtitle(N_("Unlock disk automatically"), _("On. Skip the disk password at startup.") if s["unlock"]
                          else _("Off. Skip the disk password at startup."))
        self.usual = s["usual"]
        self.set_subtitle(N_("Zoom meetings"), _("They open in Chrome.") if s["chrome"] else
                          _("They open in your usual browser. Choose to be asked about Chrome again.") if s["usual"]
                          else _("The first meeting asks whether to install Chrome or use your usual browser."))
        return False

    def set_shown(self, title, shown):
        for r in self.subtitles.get(title, []):
            r.set_visible(shown)

    def set_subtitle(self, title, text):
        for r in self.subtitles.get(title, []):
            r.set_subtitle(text)

    def activate_tool(self, tool):
        if tool.action == "windows":
            self.pick_windows_file()
        elif tool.action == "zoom":
            self.zoom_choice()
        elif where := panel_words.section_page(tool.action):
            self.show(where)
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
        self.content_title.set_title(self.busy() or _("Wheelhouse"))
        self.back.set_visible(True)
        self.waiting.set_revealed(False)
        self.split.set_show_content(True)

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

    def on_banner_button(self, button):
        action = self.banner_action
        if action == "restart":
            restart_now()
        elif action == "updates":
            self.run_tool(N_("Automatic updates"), [TOOLS, "updates"])
        elif action == "certificates":
            self.run_tool(N_("Certificate alerts"), [TOOLS, "certificates"])
        elif action == "boot-space":
            self.run_tool(N_("Startup partition"), [TOOLS, "boot-space"])
        else:
            self.activate_tool(next(t for t in self.tools if t.command == "evenkeel-os-update"))

    def on_page(self, box, row):
        if row is None:
            return
        self.search.set_text("")
        self.trail.clear()
        self.back.set_visible(False)
        self.stack.set_visible_child_name(row.key)
        self.show_waiting()
        self.content_title.set_title(page_names()[row.key])
        self.split.set_show_content(True)

    def on_search(self, entry):
        words = entry.get_text().lower().split()
        if not words:
            row = self.sidebar.get_selected_row()
            self.back.set_visible(False)
            self.stack.set_visible_child_name(row.key if row else "overview")
            self.show_waiting()
            return
        page = self.stack.get_child_by_name("search")
        page.remove(self.results)
        self.results = Adw.PreferencesGroup(title=_("Matching tools"))
        names = page_names()
        shown = set()
        for tool in self.tools:
            if tool.matches(words) and tool.title not in shown:
                shown.add(tool.title)
                self.results.add(self.row(tool, where=f"{names[tool.page]}: {tr(tool.about)}".rstrip(": ")))
        if not shown:
            self.results.set_description(_("No tool matches. Try another word."))
        page.add(self.results)
        self.back.set_visible(False)
        self.stack.set_visible_child_name("search")
        self.show_waiting()
        self.content_title.set_title(_("Search"))
        if not self.split.get_collapsed():      # narrow window: the results show on Enter, keeping the box in view
            self.split.set_show_content(True)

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
        f = Gtk.FileFilter(name=_("Windows programs (.exe, .msi)"))
        for pattern in ("*.exe", "*.msi", "*.EXE", "*.MSI"):
            f.add_pattern(pattern)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        downloads = user_folder("DOWNLOAD")
        dialog = Gtk.FileDialog(title=_("Pick a Windows program"), filters=filters, default_filter=f)
        if downloads.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(downloads)))

        def picked(d, result):
            try:
                path = d.open_finish(result).get_path()
            except GLib.Error:
                return
            self.run_tool(N_("Windows programs"), [PACKAGES, "windows", path])
        dialog.open(self, None, picked)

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
        self.sidebar.select_row(self.page_rows.get(page, self.page_rows["overview"]))
        self.present()
        self.sidebar.get_selected_row().grab_focus()      # not the search box, so its hint stays readable


def open_window(tools_module, page="overview", first_login=False):
    """Open the window, or bring it to the front on the page asked for; first_login shows the guide."""
    app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)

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
