"""Stand-ins the Wheelhouse tests share: GTK 4 and libadwaita that note every call, and saved networks."""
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
