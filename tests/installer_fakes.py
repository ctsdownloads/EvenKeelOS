"""Stand-ins the installer screen tests share: a toolkit with working text boxes, and the installer's modules on it."""
import contextlib
import enum
import html
import importlib
import sys
import types

import panel_fakes
import pytest
from conftest import ISO_SRC

INSTALLER = ISO_SRC / "evenkeel-os-installer"
MODULES = ["i18n", "data", "fitcheck", "screens", "widgets", "locale_screens", "disk_screens", "finish_screens"]


class Entry(panel_fakes.Widget):
    """A text box: what is typed is kept, and typing tells whoever is connected to "changed"."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.text, self.handlers_by_name = "", {}

    def connect(self, name, handler, *extra):
        self.handlers_by_name.setdefault(name, []).append((handler, extra))

    def get_text(self):
        return self.text

    def set_text(self, text):
        self.text = text
        self.fire("changed")

    def fire(self, name):
        for handler, extra in self.handlers_by_name.get(name, []):
            handler(self, *extra)


class Adjustment:
    """A scrolled list's position."""

    def __init__(self, value=0, page=300):
        self.value, self.page = value, page

    def get_value(self):
        return self.value

    def set_value(self, value):
        self.value = value

    def get_page_size(self):
        return self.page


class Row:
    """A list row that knows its place and where it is drawn: bounds are (top, height), or None when unknown."""

    def __init__(self, index=0, bounds=(0, 50)):
        self.index, self.bounds = index, bounds

    def get_index(self):
        return self.index

    def compute_bounds(self, _parent):
        top, tall = self.bounds or (0, 0)
        return self.bounds is not None, types.SimpleNamespace(get_y=lambda: top, get_height=lambda: tall)


class Pipe:
    """One end of a child program's input or output: what is written is kept, what is read comes from lines."""

    def __init__(self, lines=()):
        self.written, self.closed, self.lines, self.waiting = [], False, list(lines), None

    def write_all(self, data, _cancel):
        self.written.append(data)

    def close(self, _cancel):
        self.closed = True

    def read_line_async(self, _priority, _cancel, callback):
        self.waiting = callback

    def read_line_finish_utf8(self, _result):
        line = self.lines.pop(0) if self.lines else None
        return line, len(line or "")

    def deliver(self):
        """Hand the next line to whoever asked for it."""
        callback, self.waiting = self.waiting, None
        callback(self, "result")


class Child:
    """A program started through Gio.Subprocess."""

    def __init__(self, argv, flags, lines, succeeds):
        self.argv, self.flags, self.succeeds, self.waiting = argv, flags, succeeds, None
        self.stdin, self.stdout = Pipe(), Pipe(lines)

    def get_stdin_pipe(self):
        return self.stdin

    def get_stdout_pipe(self):
        return self.stdout

    def wait_check_async(self, _cancel, callback, *data):
        self.waiting = (callback, data)

    def wait_check_finish(self, _result):
        if not self.succeeds:
            raise panel_fakes.ToolkitError
        return True

    def finish(self):
        callback, data = self.waiting
        callback(self, "result", *data)


class Launcher:
    """Gio.Subprocess: every program started is kept; refuse makes starting one fail."""

    def __init__(self):
        self.children, self.refuse, self.lines, self.succeeds = [], None, [], True

    def new(self, argv, flags):
        if self.refuse:
            error = panel_fakes.ToolkitError(self.refuse)
            error.message = self.refuse
            raise error
        self.children.append(Child(argv, flags, self.lines, self.succeeds))
        return self.children[-1]


class Browser:
    """Gtk.UriLauncher: every link opened is kept, with the window it was opened from."""

    def __init__(self):
        self.opened = []

    def new(self, url):
        return types.SimpleNamespace(launch=lambda *where: self.opened.append((url, where)))


class Flags(enum.IntFlag):
    NONE = 0
    STDIN_PIPE = 1
    STDOUT_PIPE = 2
    STDOUT_SILENCE = 4
    STDERR_SILENCE = 8


class Window:
    """What a screen asks of the installer window: every call is kept."""

    def __init__(self, choices):
        self.choices, self.calls, self.updates, self.current = choices, [], 0, None

    def update(self):
        self.updates += 1

    def go_next(self):
        self.calls.append(("go_next",))

    def restart(self):
        self.calls.append(("restart",))

    def install(self):
        self.calls.append(("install",))

    def change(self, screen):
        self.calls.append(("change", screen))

    def install_failed(self, *what):
        self.calls.append(("install_failed", *what))

    def install_done(self):
        self.calls.append(("install_done",))


class Quality(types.ModuleType):
    """pwquality: results maps a password to its score, or to the error it is refused with."""

    class PWQError(Exception):
        """What pwquality raises."""

    def __init__(self):
        super().__init__("pwquality")
        self.results = {}
        quality = self

        class PWQSettings:
            def check(self, password):
                result = quality.results[password]
                if isinstance(result, Exception):
                    raise result
                return result
        self.PWQSettings = PWQSettings


def language_stub():
    """langtable with a few languages: every call takes its words as keywords, as the installer asks."""
    names = {"en": "English", "de": "German", "pt": "Portuguese", "en_US.UTF-8": "English (United States)"}
    stub = types.ModuleType("langtable")
    stub.language_name = lambda **ask: names.get(ask["languageId"], ask["languageId"])
    stub.timezone_name = lambda **_ask: ""
    stub.parse_locale = lambda name: types.SimpleNamespace(language=name.split("_")[0])
    stub.list_locales = lambda **ask: [ask["languageId"] + "_XX.UTF-8"]
    stub.list_keyboards = lambda **_ask: ["de", "fr"]
    return stub


@contextlib.contextmanager
def fresh_modules(names):
    """Import these modules afresh inside the block; afterwards put back the ones that were loaded before."""
    before = {name: sys.modules.get(name) for name in names}
    for name in names:
        sys.modules.pop(name, None)
    try:
        yield
    finally:
        for name in names:
            sys.modules.pop(name, None)
            if before[name] is not None:
                sys.modules[name] = before[name]


class Installer(types.SimpleNamespace):
    """The installer's modules loaded on the stand-in toolkit, and the stand-ins to steer them."""

    def window(self):
        return Window(self.screens.Choices())


def load(monkeypatch):
    """Load the installer's modules on stand-ins for GTK, pwquality and langtable; put everything back afterwards."""
    toolkit = panel_fakes.install_toolkit(monkeypatch)
    scheduled, launcher, quality, browser = [], Launcher(), Quality(), Browser()
    toolkit.GLib.markup_escape_text = staticmethod(html.escape)
    toolkit.GLib.idle_add = staticmethod(lambda func, *args: scheduled.append((func, args)))
    toolkit.GLib.timeout_add = staticmethod(lambda ms, func: scheduled.append((func, (ms,))) or len(scheduled))
    toolkit.GLib.source_remove = staticmethod(lambda source: scheduled.append(("removed", source)))
    toolkit.Gtk.UriLauncher = browser
    toolkit.Gdk.Texture = types.SimpleNamespace(new_from_bytes=lambda raw: ("texture", raw))
    toolkit.GLib.Bytes = types.SimpleNamespace(new=lambda raw: ("bytes", raw))
    toolkit.Gio.Subprocess = launcher
    toolkit.Gio.SubprocessFlags = Flags
    toolkit.Gio.DataInputStream = types.SimpleNamespace(new=lambda pipe: pipe)
    toolkit.Adw.EntryRow = toolkit.Adw.PasswordEntryRow = Entry
    toolkit.Gtk.Picture.new_for_filename = staticmethod(panel_fakes.Widget)
    monkeypatch.setitem(sys.modules, "langtable", language_stub())
    monkeypatch.setitem(sys.modules, "pwquality", quality)
    monkeypatch.syspath_prepend(str(INSTALLER))
    with fresh_modules(MODULES):
        yield Installer(toolkit=toolkit, scheduled=scheduled, launcher=launcher, pwquality=quality, browser=browser,
                        **{name: importlib.import_module(name) for name in MODULES})


@pytest.fixture
def installer(monkeypatch):
    """The installer's modules on the stand-in toolkit."""
    yield from load(monkeypatch)


@pytest.fixture
def make(installer):
    """Builds the screen class of that name, with these choices already made, on a window that notes its calls."""
    modules = [installer.screens, installer.locale_screens, installer.disk_screens, installer.finish_screens]

    def build(kind, **choices):
        win = installer.window()
        for name, value in choices.items():
            setattr(win.choices, name, value)
        return getattr(next(module for module in modules if hasattr(module, kind)), kind)(win)
    return build


def shown(screen):
    """The words of each line on a list screen."""
    return [(title, subtitle) for title, subtitle, _chosen in screen.items()]


def chosen(screen):
    """Whether each line on a list screen is the chosen one."""
    return [picked for _title, _subtitle, picked in screen.items()]


def titles(screen):
    """The title of each line on a list screen."""
    return [title for title, _subtitle, _chosen in screen.items()]
