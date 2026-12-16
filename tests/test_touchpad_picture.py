"""The touchpad steps' moving picture: fingers appear, tap, press or slide, then disappear, in a loop."""
import importlib
import sys
import types

import pytest
from conftest import ISO_SRC
from panel_fakes import fresh_modules, install_toolkit


@pytest.fixture
def picture(monkeypatch):
    install_toolkit(monkeypatch)
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.setitem(sys.modules, "langtable", types.ModuleType("langtable"))
    with fresh_modules(["touchpad_picture"]):
        yield importlib.import_module("touchpad_picture")


class Cairo:
    """A stand-in cairo context noting what's drawn."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args: self.calls.append((name, args))


def test_fingers_appear_stay_then_disappear(picture):
    assert [picture.shown(t) for t in (0.0, 0.15, 0.4, 0.7, 0.9)] == [0, 0, 1, 0, 0]
    assert 0 < picture.shown(0.2) < 1 and 0 < picture.shown(0.65) < 1


def test_a_tap_rings_only_while_the_fingers_are_down(picture):
    assert picture.ripple(0.1)[1] == 0 and picture.ripple(0.8)[1] == 0
    small, big = picture.ripple(0.3), picture.ripple(0.55)
    assert small[0] < big[0] and small[1] > big[1] > 0


def test_a_press_shades_only_while_pushing(picture):
    assert picture.pressed(0.2) == 0 and picture.pressed(0.45) == pytest.approx(0.35) and picture.pressed(0.7) == 0


def test_sliding_fingers_go_up_then_down_and_fade_out(picture):
    (start, _a), (top, _b), (end, gone) = picture.lift(0.25), picture.lift(0.5), picture.lift(0.9)
    assert start == end == -top > 0 and gone == 0


@pytest.mark.parametrize(("kind", "fingers"), [("tap1", 1), ("tap2", 2), ("press1", 1), ("press2", 2),
                                               ("corner-right", 1), ("corner-left", 1), ("button-left", 1),
                                               ("button-right", 1), ("slide2", 2), ("edge", 1)])
def test_each_picture_draws_its_fingers(picture, kind, fingers):
    drawn = picture.TouchpadPicture(kind)
    drawn.get_color = lambda: types.SimpleNamespace(red=0, green=0, blue=0)
    drawn.moment = lambda: picture.STILL
    cr = Cairo()
    drawn.draw(None, cr, 320, 180)
    assert sum(1 for name, args in cr.calls if name == "scale" and args == (9, 11)) == fingers


def test_with_animations_off_it_stays_still_with_the_fingers_down(picture, monkeypatch):
    drawn = picture.TouchpadPicture("tap1")
    settings = types.SimpleNamespace(props=types.SimpleNamespace(gtk_enable_animations=False))
    monkeypatch.setattr(picture.Gtk.Settings, "get_default", lambda: settings)
    drawn.start, drawn.now = 1.0, 2.0
    assert drawn.moment() == picture.STILL and picture.shown(picture.STILL) == 1


def test_a_new_picture_starts_its_loop_again(picture):
    drawn = picture.TouchpadPicture("tap1")
    drawn.start = 5.0
    drawn.set_kind("slide2")
    assert (drawn.kind, drawn.start) == ("slide2", None)


def test_each_frame_moves_the_loop_on_from_where_it_started(picture, monkeypatch):
    settings = types.SimpleNamespace(props=types.SimpleNamespace(gtk_enable_animations=True))
    monkeypatch.setattr(picture.Gtk.Settings, "get_default", lambda: settings)
    drawn = picture.TouchpadPicture("tap1")
    clock = types.SimpleNamespace(get_frame_time=lambda: 5_000_000)
    assert drawn.tick(drawn, clock) is True
    drawn.now = 5 + picture.TAP_SECONDS * 0.4
    assert drawn.moment() == pytest.approx(0.4)
    drawn.set_kind("slide2")
    drawn.tick(drawn, clock)
    drawn.now = 5 + picture.SLIDE_SECONDS * 0.5
    assert drawn.moment() == pytest.approx(0.5)


def test_a_finger_that_isnt_there_isnt_drawn(picture):
    cr = Cairo()
    picture.finger(cr, 10, 10, 0)
    assert cr.calls == []
