"""GTK 4 and libadwaita 1 for Wheelhouse's pages: the versions are picked here, once."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

__all__ = ["Adw", "GObject", "Gdk", "GLib", "Gio", "Gtk"]
