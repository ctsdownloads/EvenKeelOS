import sys
import types

import pytest
from panel_fakes import Widget, recorder, window

LAYOUT = "/usr/bin/evenkeel-os-layout"
LAYOUTS = 2         # Standard and Windows-style


def page_module():
    """The Look and feel page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_look_page"]


def look_page(panel, **attributes):
    calls = []
    shown = page_module().LookPage(window(panel, toast=recorder(calls, "toast"), home=Widget(), **attributes))
    shown.calls = calls
    return shown


def test_the_layout_in_use_is_what_the_layout_program_says(panel, commands):
    commands.answer(LAYOUT, stdout="windows\n")
    assert page_module().current_layout() == "windows"


def in_use_label(button):
    (inner,) = button.told("set_child")[0]
    (head,) = inner.told("append")[1]
    return head.told("append")[1][0]


def test_a_layout_picked_now_is_in_use_from_the_next_login(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    shown = look_page(panel)
    shown.on_layout = lambda *_args: None
    shown.layout_picker()
    for b in shown.layout_buttons:
        b.get_active = lambda: True
        (_signal, toggled, _extra) = b.handlers[0]
        toggled(b)
    standard, windows = (in_use_label(b) for b in shown.layout_buttons)
    assert (standard.kwargs["visible"], windows.kwargs["visible"]) == (True, False)
    assert standard.told("set_label") == [("In use",)]
    assert windows.told("set_label") == [("From your next login",)]


def test_each_layout_card_shows_a_screenshot_of_that_layout(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    shown = look_page(panel)
    shown.layout_picker()
    pictures = [b.told("set_child")[0][0].told("append")[0][0] for b in shown.layout_buttons]
    assert [type(p).__name__ for p in pictures] == ["Screenshot", "Screenshot"]
    assert [p.kwargs["file"].args for p in pictures] == [("/usr/share/evenkeel-os/layout-current.png",),
                                                         ("/usr/share/evenkeel-os/layout-windows.png",)]


def test_no_layout_read_marks_standard_as_in_use_and_the_two_cards_are_one_group(panel, commands):
    commands.answer(LAYOUT, stdout="")
    shown = look_page(panel)
    shown.layout_picker()
    first, second = shown.layout_buttons
    assert (first.kwargs["active"], second.kwargs["active"]) == (True, False)
    assert (first.kwargs["group"], second.kwargs["group"]) == (None, first)
    assert second.handlers[1][:3] == ("toggled", shown.on_layout, ("windows",))


def test_a_new_layout_shows_on_its_home_card(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    commands.answer(LAYOUT, "windows", stdout="")
    shown = look_page(panel)
    shown.on_layout(Widget(), "windows")
    assert shown.window.home.told("show_layout") == [("windows",)]
    assert shown.calls == [("toast", ("Log out and back in to see the new layout.",), {})]


def test_a_layout_that_does_not_change_says_so_and_the_other_card_is_picked_again(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    commands.answer(LAYOUT, "windows", returncode=1)
    shown = look_page(panel)
    picked, other = Widget(), Widget()
    shown.layout_buttons = [other, picked]
    shown.on_layout(picked, "windows")
    assert shown.calls == [("toast", ("The layout didn't change.",), {})]
    assert (other.told("set_active"), picked.told("set_active")) == ([(True,)], [])
    assert shown.window.home.told("show_layout") == []


@pytest.mark.parametrize(("active", "now"), [(False, "current"), (True, "windows")])
def test_a_card_unpicked_or_the_layout_already_in_use_changes_nothing(panel, commands, active, now):
    commands.answer(LAYOUT, stdout=f"{now}\n")
    shown = look_page(panel)
    button = Widget()
    button.get_active = lambda: active
    shown.on_layout(button, "windows")
    assert shown.calls == []
    assert commands.ran.count([LAYOUT]) == (1 if active else 0)


def test_the_look_page_has_its_banner_the_layouts_the_style_cards_and_the_fonts(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    opened = []
    yours = types.SimpleNamespace(dark_tile=lambda opens: ("dark", opens), slides_tile=lambda opens: ("slides", opens),
                                  fonts_tile=lambda opens: types.SimpleNamespace(row="row", buttons="buttons",
                                                                                 opens=opens))
    shown = look_page(panel, yours=yours, narrow_rows=[], go=opened.append,
                      cards=types.SimpleNamespace(find=lambda title: title, tile=lambda title: f"card {title}"))
    page = Widget()
    shown.fill(page)
    _banner, _layouts, grid, fonts = [w for (w,) in page.told("add")]
    assert fonts in shown.window.narrow_rows and shown.window.narrow_rows[1:] == ["row", "buttons"]
    (dark, accent, slides) = [w for (w,) in grid.told("append")]
    assert accent == "card Accent color and wallpaper"
    for opens in (dark[1], slides[1], fonts.opens):
        opens()
    assert opened == ["dark", "slides", "fonts"]
    assert len(shown.layout_buttons) == LAYOUTS      # the layouts' section is made from them
