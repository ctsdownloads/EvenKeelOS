import sys
import types

import evenkeel_os_ui
import pytest
from panel_fakes import Widget, install_toolkit

BIGGER = 1.05
BIGGEST = 2.0


@pytest.fixture
def yours(monkeypatch, tmp_path):
    """Look and feel's sections, loaded on a toolkit that notes every call, with nothing saved yet."""
    before = set(sys.modules)
    install_toolkit(monkeypatch)
    module = evenkeel_os_ui.load_program("build_files/evenkeel_os_yours.py", "yours")
    monkeypatch.setattr(module.appearance, "STATE", tmp_path / "appearance.json")
    monkeypatch.setattr(module, "time_format", lambda: "%H:%M")
    yield module
    for name in set(sys.modules) - before:
        del sys.modules[name]


class Settings(Widget):
    """GNOME's interface settings: a text size that can be read and set, and the change handlers given."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size, self.changed = 1.0, []

    def get_double(self, _key):
        return self.size

    def set_double(self, _key, value):
        self.size = value

    def get_string(self, _key):
        return "Sans 11"

    def connect(self, signal, handler, *extra):
        self.changed.append((signal, handler))


def made(yours, monkeypatch):
    monkeypatch.setattr(yours.Gio, "Settings", Settings)
    window = types.SimpleNamespace(toasts=[])
    window.toast = window.toasts.append
    return yours.Yours(window)


def pressed(widget):
    (handler,) = [h for signal, h, _extra in widget.handlers if signal in ("clicked", "toggled")]
    handler(widget)


def test_each_section_comes_with_the_line_for_its_page_and_fonts_takes_its_tools(yours, monkeypatch):
    (_dark, dark_line), (_slides, slides_line), (_fonts, fonts_line) = made(yours, monkeypatch).pages
    assert dark_line.startswith("Switches the dark style for you.")
    assert slides_line == "The wallpaper changes to the next picture in a folder of yours."
    assert fonts_line == ""


def test_dark_style_on_the_tab_picks_the_same_as_its_page(yours, monkeypatch):
    shown = made(yours, monkeypatch)
    opened = []
    card = shown.dark_tile(lambda: opened.append(True))
    row = card.told("append")[-1][0]
    off, sun, custom = (b for (b,) in row.told("append"))
    assert off.kwargs["active"] is True
    sun.get_active = lambda: True
    pressed(sun)
    assert shown.mode.told("set_selected")[-1] == (1,)
    pressed(card.press)
    assert opened == [True]


def test_choosing_on_the_page_marks_the_choice_on_the_tab(yours, monkeypatch):
    shown = made(yours, monkeypatch)
    monkeypatch.setattr(yours.appearance, "apply", lambda state: None)
    shown.dark_tile(lambda: None)
    shown.dark_buttons = [Widget(), Widget(), Widget()]
    chosen = Widget()
    chosen.get_selected = lambda: 2
    shown.on_mode(chosen, None)
    assert shown.dark_buttons[2].told("set_active") == [(True,)]
    assert shown.state["schedule"] == "custom"


def test_the_slideshow_switch_on_the_tab_is_the_one_on_its_page(yours, monkeypatch):
    shown = made(yours, monkeypatch)
    card = shown.slides_tile(lambda: None)
    (switch,) = card.top.told("add_overlay")[0]
    assert shown.slides.told("bind_property") == [("active", switch, "active", yours.BOTH_WAYS)]


def test_the_fonts_card_steps_the_text_size_and_has_change_fonts_and_back(yours, monkeypatch):
    shown = made(yours, monkeypatch)
    opened = []
    card = shown.fonts_tile(lambda: opened.append(True))
    sizes, fonts = (b for (b,) in card.row.told("append"))
    smaller, size, bigger = (w for (w,) in sizes.told("append"))
    assert size.kwargs["label"] == "1.00"
    pressed(bigger)
    assert shown.ui.size == BIGGER
    shown.ui.size = BIGGEST
    pressed(bigger)
    assert shown.ui.size == BIGGEST         # no bigger than the biggest
    pressed(smaller)
    assert shown.ui.size == BIGGEST - 0.05
    (signal, changed), = [c for c in shown.ui.changed if c[0] == "changed::text-scaling-factor"]
    changed(shown.ui, "text-scaling-factor")
    assert size.told("set_label") == [("1.95",)]
    change, back = (w for (w,) in fonts.told("append"))
    pressed(change)
    assert opened == [True]
    monkeypatch.setattr(shown, "on_back", lambda _button: opened.append("back"))
    pressed(back)
    assert opened == [True, "back"]
    assert card.buttons is fonts
