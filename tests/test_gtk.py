import importlib
import sys


def test_the_pages_get_gtk_4_and_libadwaita_1(panel, monkeypatch):
    asked = []
    monkeypatch.setattr(sys.modules["gi"], "require_version", lambda name, version: asked.append((name, version)))
    gtk = importlib.reload(sys.modules["evenkeel_os_gtk"])
    assert asked == [("Gtk", "4.0"), ("Adw", "1")]
    assert (gtk.Gtk, gtk.Adw) == (sys.modules["gi.repository"].Gtk, sys.modules["gi.repository"].Adw)
