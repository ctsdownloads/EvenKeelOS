"""Stand-ins the Wheelhouse tests share: GTK 4 and libadwaita that note every call, and saved networks."""
import contextlib
import enum
import sys
import types

import evenkeel_os_network as net

JOURNAL = []        # every widget made and every call made, across all widgets, in the order they happened


class WidgetKind(type):
    """Reading any name from a toolkit class gives another class: Gtk.Orientation.VERTICAL and Adw.Banner both work."""

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        made = WidgetKind(name, (Widget,), {})
        type.__setattr__(cls, name, made)
        return made


class Widget(metaclass=WidgetKind):
    """A widget: how it was made (args, kwargs), what it was told (calls) and what it was connected to (handlers)."""

    def __init__(self, *args, **kwargs):
        self.args, self.kwargs, self.calls, self.handlers = args, kwargs, [], []
        JOURNAL.append(("new", type(self).__name__))

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def note(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            JOURNAL.append(("call", f"{name}:{args[0]}" if name == "connect" else name))
            if name == "connect":
                self.handlers.append((args[0], args[1], args[2:]))
            return Widget()
        return note

    def told(self, name):
        """The arguments of each call to this method, in order."""
        return [args for called, args, _kwargs in self.calls if called == name]


class SubprocessFlags(enum.IntFlag):
    NONE = 0
    STDOUT_PIPE = 1
    STDERR_SILENCE = 2
    STDIN_PIPE = 4
    STDERR_PIPE = 8


class ToolkitError(Exception):
    """What GLib.Error is."""


class Toolkit(types.ModuleType):
    """gi.repository: any toolkit named is there."""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        made = WidgetKind(name, (Widget,), {})
        setattr(self, name, made)
        return made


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


def install_toolkit(monkeypatch):
    """Put the stand-in toolkit where `import gi` finds it; returns it."""
    JOURNAL.clear()
    toolkit = Toolkit("gi.repository")
    toolkit.GLib = WidgetKind("GLib", (Widget,), {"Error": ToolkitError})
    toolkit.Gio = WidgetKind("Gio", (Widget,), {"SubprocessFlags": SubprocessFlags})
    package = types.ModuleType("gi")
    package.require_version = lambda *_names: None
    monkeypatch.setitem(sys.modules, "gi", package)
    monkeypatch.setitem(sys.modules, "gi.repository", toolkit)
    return toolkit


def network(name="Cafe", kind=net.WIFI, device="wlan0", zone="", secured=True):
    """A saved network as Network safety lists it."""
    found = net.Network(f"uuid-{name}", name, kind, device)
    found.zone, found.secured = zone, secured
    return found


def window(panel, **attributes):
    """A Wheelhouse window made without opening anything, with only the attributes the test gives it."""
    made = object.__new__(panel.Window)
    made.__dict__.update(attributes)
    return made


class Program:
    """Gio.Subprocess: starting one is noted, and how it ends is what the test set."""

    def __init__(self, out="", exited=True, rc=0, finish_error=False, start_error=False):
        self.out, self.exited, self.rc, self.finish_error, self.start_error = out, exited, rc, finish_error, start_error
        self.started, self.text, self.callback = [], None, None

    def new(self, argv, flags):
        self.started.append((argv, flags))
        if self.start_error:
            raise ToolkitError
        return self

    def communicate_utf8_async(self, text, _cancel, callback):
        self.text, self.callback = text, callback

    def communicate_utf8_finish(self, _result):
        if self.finish_error:
            raise ToolkitError
        return True, self.out, ""

    def get_if_exited(self):
        return self.exited

    def get_exit_status(self):
        return self.rc

    def finish(self):
        self.callback(self, "result")


def recorder(calls, name, codes=None):
    """A function that notes each call as (name, args, kwargs) in calls and answers codes[name]."""
    def call(*args, **kwargs):
        calls.append((name, args, kwargs))
        return (codes or {}).get(name)
    return call


def page_of(kind, made_window, **attributes):
    """A Wheelhouse page made without building it: in made_window, with only the attributes the test gives it."""
    made = object.__new__(kind)
    made.__dict__.update(attributes, window=made_window)
    return made


def words_of(card):
    return card.name.kwargs["label"], card.line.told("set_label")[-1][0] if card.line.told("set_label") else \
        card.line.kwargs["label"]


def choices_on(card):
    """The names of a card's choice buttons, and which is picked."""
    (row,) = [w for (w,) in card.told("append") if "ek-seg" in w.kwargs.get("css_classes", [])]
    buttons = [b for (b,) in row.told("append")]
    return [b.kwargs["label"] for b in buttons], [b.kwargs["active"] for b in buttons].index(True) if any(
        b.kwargs["active"] for b in buttons) else None, buttons


STARTED_FLAGS = SubprocessFlags.STDOUT_PIPE | SubprocessFlags.STDERR_SILENCE


def reply_window(panel, monkeypatch, program):
    """A window whose program starts are noted in program, and whose toasts, refreshes and callbacks are noted."""
    calls = []
    monkeypatch.setattr(panel.Gio, "Subprocess", types.SimpleNamespace(new=program.new))
    monkeypatch.setattr(panel.GLib, "timeout_add_seconds", lambda *args: calls.append(("timeout", args, {})))
    shown = window(panel)
    shown.toast = recorder(calls, "toast")
    shown.refresh = recorder(calls, "refresh")
    shown.calls = calls
    return shown


def lit(shown):
    """Which of the window's tabs are lit, of those told either way."""
    return {key: tab.told("set_active")[-1][0] for key, tab in shown.top.tabs.items() if tab.told("set_active")}


def state_read(**changes):
    """The state Wheelhouse reads, with updates on, 1 GB of 2 GB used and nothing else to say."""
    disk = types.SimpleNamespace(free=10 ** 9, used=10 ** 9, total=2 * 10 ** 9)
    return {"staged": None, "paused": None, "on": True, "boot_low": False, "since": "", "disk": disk,
            "unlock": False, "usual": False, "chrome": False, "setup_done": False, **changes}
