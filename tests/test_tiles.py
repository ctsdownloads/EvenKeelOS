import sys
import types

import evenkeel_os_ui
import pytest
from panel_fakes import Widget, install_toolkit

PADDING = 18
COLUMNS = 4


@pytest.fixture
def tiles(monkeypatch):
    """The cards and banners module, loaded on a toolkit that notes every call; its own modules are not kept."""
    before = set(sys.modules)
    install_toolkit(monkeypatch)
    yield evenkeel_os_ui.load_program("build_files/evenkeel_os_tiles.py", "tiles")
    for name in set(sys.modules) - before:
        del sys.modules[name]


def clicked(widget, *args):
    (handler,) = [h for signal, h, _extra in widget.handlers if signal in ("clicked", "toggled")]
    handler(widget, *args)


def test_a_page_is_wider_than_a_settings_page_and_holds_what_is_added(tiles):
    page = tiles.Page()
    (clamp,) = page.told("set_child")[0]
    assert clamp.kwargs["maximum_size"] == tiles.PAGE_WIDTH
    assert clamp.kwargs["child"] is page.box
    page.add("part")
    assert page.box.told("append") == [("part",)]


def test_a_banner_names_the_part_of_the_ship_over_its_title_and_line(tiles):
    banner = tiles.Banner("icon-name", tiles.CROWS_NEST, "Title", "The line")
    wheel, = banner.root.told("add_overlay")[0]
    assert wheel.kwargs["icon_name"] == tiles.WHEEL
    assert banner.root.told("set_child") == [(banner.words,)]
    mark, text = (w for (w,) in banner.words.told("append"))
    assert mark is banner.mark
    assert [w.kwargs.get("label") for (w,) in text.told("append")] == ["CROW'S NEST", "Title", "The line"]


def test_the_wheelhouse_banner_keeps_the_name_as_it_is(tiles):
    _mark, text = (w for (w,) in tiles.Banner("icon-name").words.told("append"))
    assert text.told("append")[0][0].kwargs["label"] == "WHEELHOUSE"


def test_a_banner_takes_one_colour_at_a_time(tiles):
    banner = tiles.Banner("icon-name")
    banner.colour("ek-home")
    assert banner.root.told("remove_css_class") == [("ek-home",), ("ek-public",), ("ek-warn",)]
    assert banner.root.told("add_css_class") == [("ek-home",)]


def test_a_row_of_choices_sits_along_the_bottom_of_its_card_inside_its_edges(tiles):
    card = tiles.Tile("folder-symbolic", "Here")
    row = Widget()
    card.add_choices(row)
    assert [row.told(side) for side in ("set_margin_start", "set_margin_end", "set_margin_bottom")] == [[(18,)]] * 3
    assert card.told("append")[-1] == (row,)


def test_a_card_that_is_pressed_runs_what_it_was_given(tiles):
    pressed = []
    card = tiles.Tile("icon-name", "Name", "Its line", lambda: pressed.append(True), ("ek-small",))
    assert card.kwargs["css_classes"] == ["card", "ek-tile", "ek-small"]
    icon, name, line = (w for (w,) in card.body.told("append"))
    assert (icon.kwargs["icon_name"], name.kwargs["label"], line.kwargs["label"]) == ("icon-name", "Name", "Its line")
    assert card.top.kwargs["child"] is card.press
    clicked(card.press)
    assert pressed == [True]


def test_a_card_with_nothing_to_press_is_only_its_words(tiles):
    card = tiles.Tile("", "Name")
    assert card.body.told("add_css_class") == [("ek-body",)]
    assert card.top.kwargs["child"] is card.body
    assert card.line.kwargs["visible"] is False
    assert len(card.body.told("append")) == len(("name", "line"))


def test_a_cards_line_shows_only_when_it_has_words(tiles):
    card = tiles.Tile("icon-name", "Name", "Line")
    card.set_subtitle("")
    card.set_subtitle("New")
    assert card.line.told("set_visible") == [(False,), (True,)]


def test_a_corner_widget_sits_top_right_on_its_own(tiles):
    card = tiles.Tile("icon-name", "Name")
    switch = card.corner(Widget())
    assert card.top.told("add_overlay") == [(switch,)]
    assert (switch.told("set_margin_top"), switch.told("set_margin_end")) == ([(PADDING,)], [(PADDING,)])


def test_buttons_go_in_one_row_under_the_words(tiles):
    done = []
    card = tiles.Tile("icon-name", "Name")
    first = card.button("One", lambda: done.append(1))
    second = card.button("Two", lambda: done.append(2), ())
    assert card.told("append")[1:] == [(card.extra,)]
    assert card.extra.told("append") == [(first,), (second,)]
    assert (first.kwargs["css_classes"], second.kwargs["css_classes"]) == (["pill", "ek-act"], [])
    clicked(second)
    assert done == [2]


def test_a_grid_holds_cards_up_to_its_columns_and_none_takes_the_focus(tiles, monkeypatch):
    made, holder = Widget(), Widget()
    made.get_last_child = lambda: holder
    monkeypatch.setattr(tiles.Gtk, "FlowBox", lambda **kwargs: made.kwargs.update(kwargs) or made)
    cards = [Widget(), Widget()]
    assert tiles.grid(cards, COLUMNS) is made
    assert made.kwargs["max_children_per_line"] == COLUMNS
    assert made.told("append") == [(c,) for c in cards]
    assert holder.told("set_focusable") == [(False,), (False,)]


def test_a_section_is_its_heading_its_line_and_its_parts(tiles):
    box = tiles.section("Heading", "part", line="A line")
    heading, line, part = (w for (w,) in box.told("append"))
    assert (heading.kwargs["label"], line.kwargs["label"], part) == ("Heading", "A line", "part")
    assert len(tiles.section("", "part").told("append")) == 1


def test_choices_pick_one_and_say_which_was_pressed(tiles):
    chose = []
    row, buttons = tiles.choices(["Home", "Work"], 1, chose.append, ("ek-places",))
    assert row.kwargs["css_classes"] == ["ek-seg", "ek-places"]
    assert [(b.kwargs["label"], b.kwargs["active"]) for b in buttons] == [("Home", False), ("Work", True)]
    assert buttons[1].kwargs["group"] is buttons[0]
    buttons[0].get_active = lambda: True
    buttons[1].get_active = lambda: False
    clicked(buttons[0])
    clicked(buttons[1])
    assert chose == [0]


def test_back_goes_back_to_its_tab(tiles):
    went = []
    b = tiles.back("Apps", lambda: went.append(True))
    (inner,) = b.told("set_child")[0]
    assert [w.kwargs.get("label") for (w,) in inner.told("append")] == [None, "Apps"]
    clicked(b)
    assert went == [True]


@pytest.mark.parametrize(("art", "width", "height"),
                         [((640, 427), 480, 320), ((640, 427), 0, 0), ((640, 427), -1, 427), (None, 480, 0)])
def test_a_screenshot_is_as_tall_as_its_width_needs_and_never_pushes_cards_apart(tiles, art, width, height):
    shot = tiles.Screenshot("/somewhere/layout.png")
    shot.get_paintable = lambda: art and types.SimpleNamespace(get_intrinsic_width=lambda: art[0],
                                                              get_intrinsic_height=lambda: art[1])
    assert shot.kwargs["file"].args == ("/somewhere/layout.png",)
    assert shot.do_measure(tiles.Gtk.Orientation.HORIZONTAL, -1) == (0, 0, -1, -1)
    assert shot.do_measure(tiles.Gtk.Orientation.VERTICAL, width) == (height, height, -1, -1)


def test_an_icon_button_is_flat_names_itself_to_a_screen_reader_and_calls_what_it_was_given(tiles):
    calls = []
    button = tiles.icon_button("edit-copy-symbolic", "Copy it", "Copy the command", lambda: calls.append("copied"),
                               sensitive=False)
    assert button.kwargs["icon_name"] == "edit-copy-symbolic"
    assert button.kwargs["tooltip_text"] == "Copy it"
    assert button.kwargs["css_classes"] == ["flat"]
    assert button.kwargs["sensitive"] is False
    (_properties, (label,)) = button.told("update_property")[0]
    assert label == "Copy the command"
    clicked(button, "extra", "args")
    assert calls == ["copied"]
