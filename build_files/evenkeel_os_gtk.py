"""GTK 4 and libadwaita 1 for Wheelhouse's pages: the versions are picked here, once."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

__all__ = ["Adw", "Gdk", "GLib", "Gio", "Gtk"]
