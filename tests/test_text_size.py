"""Windows grow with the text size set in Settings or Wheelhouse, but stay on the screen."""
import time
import types

import pytest

import evenkeel_os_ui as ui


def gdk(*screens):
    """GTK's display with these screens, each (width, height); none at all when no screens are given."""
    monitors = [types.SimpleNamespace(get_geometry=lambda w=w, h=h: types.SimpleNamespace(width=w, height=h))
                for w, h in screens]
    model = types.SimpleNamespace(get_n_items=lambda: len(monitors), get_item=monitors.__getitem__)
    display = types.SimpleNamespace(get_monitors=lambda: model) if screens else None
    return types.SimpleNamespace(Display=types.SimpleNamespace(get_default=lambda: display))


@pytest.fixture
def text(commands):
    """Set the text size the way gsettings prints it."""
    def size(printed, returncode=0):
        commands.answer("gsettings", "get", *ui.TEXT_SIZE, stdout=printed, returncode=returncode)
    return size


@pytest.mark.parametrize(("printed", "returncode", "scale"),
                         [("1.45\n", 0, 1.45), ("1.0\n", 0, 1.0), ("0.8\n", 0, 1.0), ("", 1, 1.0), ("oops\n", 0, 1.0)])
def test_the_text_scale_is_what_is_set_but_never_below_normal(text, printed, returncode, scale):
    text(printed, returncode)
    assert ui.text_scale() == scale


def test_with_gsettings_missing_the_text_is_normal(commands):
    commands.answer("gsettings", error=FileNotFoundError("gsettings"))
    assert ui.text_scale() == 1.0


def test_the_room_is_most_of_the_smallest_screen():
    assert ui.screen_room(gdk((1920, 1080), (1280, 800))) == (1152, 720)


def test_with_no_screen_to_measure_the_room_fits_a_small_laptop_screen():
    assert ui.screen_room() == ui.NO_SCREEN_ROOM
    assert ui.screen_room(gdk()) == ui.NO_SCREEN_ROOM


def test_at_normal_text_a_window_keeps_its_size_without_measuring_the_screen(text):
    text("1.0\n")
    assert ui.grown(1040, 760, gdk=None) == (1040, 760)


def test_bigger_text_grows_the_window_by_the_same_amount(text):
    text("1.45\n")
    assert ui.grown(1040, 760, gdk((3840, 2160))) == (1508, 1102)


def test_a_grown_window_stops_at_the_screen_but_never_shrinks_below_normal(text):
    text("2.0\n")
    assert ui.grown(1040, 760, gdk((1920, 1080))) == (1728, 972)
    assert ui.grown(1040, 760, gdk((800, 600))) == (1040, 760)


def test_zenity_windows_grow_with_the_text(text, commands, monkeypatch):
    text("1.5\n")
    monkeypatch.setattr(ui, "GUI", True)
    commands.answer(ui.DIALOGS, stdout="1\n")
    assert ui.pick_from_list("Pick", ["Name"], [["a"], ["b"]]) == 1
    ui.progress("Working")
    window, bar = [cmd for cmd in commands.ran if cmd[0] == ui.DIALOGS]
    assert "--width=780" in window
    assert "--height=630" in window
    assert "--width=780" in bar


def test_a_progress_window_pulses_without_cancel_unless_it_is_told_otherwise(text, commands, monkeypatch):
    text("1.0\n")
    commands.answer(ui.DIALOGS)
    ui.progress("Working")
    ui.progress("Waiting", ())
    ui.progress("Copying", (ui.PULSATE,), title="Copy")
    [plain, cancelable, copying] = [cmd for cmd in commands.ran if cmd[0] == ui.DIALOGS]
    assert ("--pulsate" in plain, "--no-cancel" in plain) == (True, True)
    assert ("--pulsate" in cancelable, "--no-cancel" in cancelable) == (False, False)
    assert ("--pulsate" in copying, "--no-cancel" in copying, "--title=Copy" in copying) == (True, False, True)


EVENING_NOV_26 = time.struct_time((2026, 11, 26, 19, 2, 0, 3, 330, -1))


@pytest.mark.parametrize(("clock", "am_pm", "written"), [("'24h'", True, "November 26, 19:02"),
                                                         ("'12h'", True, "November 26, 7:02 PM"),
                                                         ("'12h'", False, "November 26, 19:02")])
def test_a_date_with_its_time_follows_the_clock_setting(commands, monkeypatch, clock, am_pm, written):
    commands.answer("gsettings", "get", "org.gnome.desktop.interface", "clock-format", stdout=clock + "\n")
    monkeypatch.setattr(ui, "HAS_AM_PM", am_pm)
    assert ui.date_time_text(EVENING_NOV_26) == written


def test_a_date_alone_has_no_time():
    assert ui.date_text(EVENING_NOV_26) == "November 26"
