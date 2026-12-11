"""The EvenKeelOS Wheelhouse window: every EvenKeelOS tool, on pages in one window."""
import threading

from evenkeel_os_gtk import Adw, Gdk, Gio, GLib, Gtk
import evenkeel_os_answers as answers
import evenkeel_os_apps_page as apps_page
import evenkeel_os_guide as guide
import evenkeel_os_guide_page as guide_page
import evenkeel_os_help_page as help_page
import evenkeel_os_home as home_page
import evenkeel_os_look_page as look_page
import evenkeel_os_network_page as network_page
import evenkeel_os_panel_words as panel_words
import evenkeel_os_sharing_page as sharing_page
import evenkeel_os_window_state as state_reader
import evenkeel_os_tiles as tiles
import evenkeel_os_window_cards as tool_cards
import evenkeel_os_window_top as top_bar
import evenkeel_os_updates_page as updates_page
import evenkeel_os_webcam_page as webcam_page
import evenkeel_os_yours as yours
from evenkeel_os_dialogs import Dialogs
from evenkeel_os_window_tools import TABS, page_names, tool_list, tr
from evenkeel_os_ui import _, grown
from evenkeel_os_paths import ADMIN_PROGRAM, CODECS_PROGRAM, PACKAGES_PROGRAM, TOOLS_PROGRAM

APP_ID = "io.github.ctsdownloads.evenkeel-os.Tools"
LOGIN_WELCOME = "login-welcome"     # the guide's welcome page as shown at login, with "Don't show this again"
ADMIN = ["pkexec", ADMIN_PROGRAM]
# Their windows show here.
OURS = (TOOLS_PROGRAM, PACKAGES_PROGRAM, "/usr/bin/evenkeel-os-update", CODECS_PROGRAM)
WINDOW_WIDTH = 1040
WINDOW_HEIGHT = 760
SMALLEST = 360                      # the narrowest and shortest the window goes
CSS = b"""
.ek-layout { border-radius: 18px; padding: 16px; }
.ek-layout:checked { box-shadow: inset 0 0 0 2px #12355b; background: none; }
.ek-in-use { color: @accent_color; font-weight: bold; font-size: 0.9em; }
.ek-top { background: #12355b; color: #f4f1ea; box-shadow: none; }
.ek-top .ek-brand image { color: #2bb3a3; }
.ek-top entry { background: #ffffff; color: #1e1e1e; border-radius: 12px; min-height: 40px; }
.ek-top button.ek-tab { background: none; color: #c9d4e2; border-radius: 999px; min-height: 40px; padding: 0 14px; }
.ek-top button.ek-tab:hover { background: alpha(#f4f1ea, 0.12); }
.ek-top button.ek-tab:checked { background: #f4f1ea; color: #12355b; font-weight: bold; }
.ek-top.ek-search { padding-top: 10px; padding-bottom: 10px; }
.ek-tabs { padding: 4px 12px 10px; }
"""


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
        self.current = None          # the tool running now: one at a time, its windows on the "tool" page
        self.current_argv = None
        self.before = "home"         # the page to go back to from the tool page
        self.dialogs = Dialogs(self, self.on_dialogs)
        self.home = home_page.Home(self)
        self.yours = yours.Yours(self)
        self.first_cards, self.last_cards = {}, {}     # a part's cards before and after its tools' own
        self.narrow_rows = []        # cards side by side that go one under another in a narrow window
        self.narrowest_rows = []     # banners with a button, which put it under their words only when narrower
        self.cards = tool_cards.ToolCards(self)
        self.apps = apps_page.AppsPage(self)
        self.updates = updates_page.UpdatesPage(self)
        self.look = look_page.LookPage(self)
        self.help = help_page.HelpPage(self)
        self.network = network_page.NetworkPage(self)
        self.sharing = sharing_page.SharingPage(self)
        self.webcam = webcam_page.WebcamPage(self)
        self.guide = guide_page.GuidePages(self, page_names(), spawn)
        self.reader = state_reader.StateReader(self)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        for key, _name, _icon, _parts in TABS:
            self.stack.add_named(self.cards.page(key), key)
        self.answers = answers.Answers()
        self.stack.add_named(self.answers.page, "search")
        self.stack.add_named(self.dialogs.widget, "tool")
        self.trail = []              # pages the back arrow returns to, newest last
        self.last_tab = "home"       # the page an emptied search box goes back to
        self.guide.add_to(self.stack)
        self.cards.detail_pages()
        self.top = top_bar.TopBar(self)
        self.toasts.set_child(self.top.build(self.stack))
        self.set_content(self.toasts)
        self.connect("close-request", self.on_close)
        self.refresh()

    def fit_to_text(self):
        """Resize at once when the text size changes, to the size the window would open at now."""
        if not (self.is_maximized() or self.is_fullscreen()):
            self.set_default_size(*grown(WINDOW_WIDTH, WINDOW_HEIGHT, Gdk))

    def go(self, name):
        """Open a page from inside another; the back arrow returns, one page at a time."""
        here = self.stack.get_visible_child_name()
        if here != name:
            self.trail.append(self.before if here == "tool" else here)
        self.show_page(name)
        self.top.back.set_visible(True)
        self.show_waiting()

    def show_page(self, name):
        """Show a page and light its tab: the guide's pages are under Help, search results under none."""
        self.stack.set_visible_child_name(name)
        if name in self.top.tabs:
            self.last_tab = name
        self.top.mark_tab(name if name in self.top.tabs else panel_words.DETAIL_TAB.get(name) or
                          ("help" if name.startswith("guide") else None))

    def admin_reply(self, args, done_text, text=None, after=None, after_any=None):
        """A change as administrator (Shared folders, Let an app in); the helper's own words when it refuses."""
        self.helper_reply(ADMIN + args, done_text, text, after, after_any)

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

    def refresh(self, *_args):
        for read in self.reader.readers():
            threading.Thread(target=read, daemon=True).start()
        return False

    def activate_tool(self, tool):
        if tool.action == "windows":
            self.apps.pick_windows_file()
        elif tool.action == "zoom":
            self.apps.zoom_choice()
        elif where := panel_words.section_page(tool.action):
            self.show(where) if where in self.top.tabs else self.go(where)
        elif tool.action == "guide":
            self.show("guide")
        elif isinstance(tool.action, str) and tool.action.startswith("guide-"):
            self.go(tool.action)
        elif tool.action == "codecs-remove":
            self.apps.remove_codecs()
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
        self.top.back.set_visible(True)
        self.top.waiting.set_revealed(False)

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
            self.top.waiting.set_title(_("{name} is waiting for an answer.").format(name=busy) if self.dialogs.open
                                       else _("{name} is still working.").format(name=busy))
        self.top.waiting.set_revealed(bool(busy))

    def go_back(self):
        """Back one page. From the tool page, a tool that is open stays open, behind the bar at the top."""
        name = self.before if self.stack.get_visible_child_name() == "tool" else \
            self.trail.pop() if self.trail else self.before
        self.show_page(name)
        self.top.back.set_visible(bool(self.trail))
        self.show_waiting()

    def on_close(self, _window):
        busy = self.busy()
        if busy:
            self.toast(_("{name} is still open. Close Wheelhouse once it's done.").format(name=busy))
            self.show_tool()
            return True
        self.dialogs.close()
        return False

    def open_tab(self, key):
        """A tab's page, fresh: no search words, nothing to go back to."""
        self.top.search.set_text("")
        self.trail.clear()
        self.top.back.set_visible(False)
        self.show_page(key)
        self.show_waiting()

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=6, use_markup=False))

    def show(self, page):
        """Bring the window forward on a tab, the guide, or LOGIN_WELCOME; any other page opens Home."""
        if page == LOGIN_WELCOME:
            self.guide.hide.set_visible(True)
            self.go(f"guide-{guide.WELCOME}")
        elif page == "guide":
            self.go("guide")
        else:
            key = page if page in self.top.tabs else "home"
            self.open_tab(key)
            self.top.tabs[key].grab_focus()      # not the search box, so its hint stays readable
        self.present()


def open_window(tools_module, page="home"):
    """Open the window, or bring it to the front on the page asked for (LOGIN_WELCOME: the guide as shown at login)."""
    app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS + home_page.CSS + tiles.CSS + answers.CSS)

    def command_line(a, cl):
        args = cl.get_arguments()[1:]
        want = next((x.split("=", 1)[1] for x in args if x.startswith("--page=")), page)
        win = a.get_active_window()
        if win is None:
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            win = Window(a, tools_module)
        win.show(want)
        return 0
    app.connect("command-line", command_line)
    return app.run([TOOLS_PROGRAM, f"--page={page}"])
