import sys
import types

import evenkeel_os_guide as guide
import pytest
from panel_fakes import Widget, page_of, recorder, window

LAYOUT = "/usr/bin/evenkeel-os-layout"


def cards_module():
    """The tool cards' module, as the window loaded it."""
    return sys.modules["evenkeel_os_window_cards"]


def tools():
    return sys.modules["evenkeel_os_window_tools"].tool_list()


def cards_in(made_window):
    return page_of(cards_module().ToolCards, made_window, subtitles={}, setup_row=None)


def page_of_tab(panel, key, first_cards=None, last_cards=None):
    """What a tab holds, in order: a section's name, or a heading with its cards' or rows' names."""
    shown = window(panel, tools=tools(), first_cards=first_cards or {}, last_cards=last_cards or {})
    made = []

    def leaf(name):
        def build(page):
            made.append(name)
            page.add(Widget(leaf=name))
        return build
    shown.home = types.SimpleNamespace(footer=leaf("footer"))
    shown.apps = types.SimpleNamespace(fill=leaf("apps_start"))
    shown.updates = types.SimpleNamespace(fill_updates=leaf("updates_start"), fill_disk=leaf("disk_start"))
    shown.look = types.SimpleNamespace(fill=leaf("look_start"))
    shown.help = types.SimpleNamespace(fill=leaf("help_start"))
    shown.network = types.SimpleNamespace(fill=leaf("network_page"))
    shown.sharing = types.SimpleNamespace(fill=leaf("sharing_page"))
    cards = cards_in(shown)
    cards.home_start = leaf("home_start")
    cards.row = lambda row_tool: Widget(row=row_tool.title)
    cards.tile = lambda card_tool: Widget(row=card_tool.title)
    held = []
    for (item,) in cards.page(key).box.told("append"):
        if "leaf" in item.kwargs:
            held.append(item.kwargs["leaf"])
        elif "title" in item.kwargs:        # Home's rows
            held.append((item.kwargs["title"], [row.kwargs["row"] for (row,) in item.told("add")]))
        else:       # a heading and a grid of cards
            (heading,), (grid,) = item.told("append")
            held.append((heading.kwargs["label"], [card.kwargs["row"] for (card,) in grid.told("append")]))
    return held, made


def test_home_is_its_own_top_then_quick_fixes_with_setup_then_the_footer(panel):
    held, made = page_of_tab(panel, "home")
    assert held == ["home_start", ("Quick fixes", ["Undo the last update", "Free up disk space",
                                                   "Save problem details", "Setup checklist"]), "footer"]
    assert made == ["home_start", "footer"]


@pytest.mark.parametrize(("key", "expected"), [
    ("apps", ["apps_start", ("Add apps", ["Get apps", "Install a package file", "Windows programs"]),
              ("Apps you added", ["Remove apps", "Start apps at login", "Repair app boxes"]),
              ("Extras", ["Media codecs", "Remove media codecs", "Get a VPN", "Zoom meetings", "Webcam Control"])]),
    ("updates", ["updates_start", ("Updates", ["What updated", "Automatic updates", "Update firmware",
                                                    "Undo the last update"]),
                 "disk_start", ("Advanced", ["Boot options", "Restart into BIOS settings", "Test automatic rollback",
                                             "Test warning messages"])]),
    ("network", ["network_page"]), ("sharing", ["sharing_page"]), ("look", ["look_start"]),
    ("help", ["help_start", ("EvenKeelOS guide", ["EvenKeelOS guide", *(t[1] for t in guide.TOPICS)]),
              ("When something goes wrong", ["Save problem details", "Undo the last update", "Test sleep"])])])
def test_each_tab_is_its_own_sections_then_its_tools_cards_under_their_headings(panel, key, expected):
    held, _made = page_of_tab(panel, key)
    assert held == expected


def test_a_parts_own_cards_go_before_its_first_group_and_after_its_last(panel):
    held, _made = page_of_tab(panel, "help", {"help": [Widget(row="first")]}, {"help": [Widget(row="last")]})
    (_start, (_first_heading, first), (_last_heading, last)) = held
    assert (first[0], last[-1]) == ("first", "last")
    assert "last" not in first and "first" not in last


def test_home_starts_with_its_parts_and_the_layout_in_use(panel, commands):
    commands.answer(LAYOUT, stdout="windows\n")
    calls = []
    shown = window(panel, home=types.SimpleNamespace(fill=recorder(calls, "fill"),
                                                     show_layout=recorder(calls, "show_layout")))
    cards_in(shown).home_start("page")
    assert calls == [("fill", ("page",), {}), ("show_layout", ("windows",), {})]


def test_the_rows_that_show_the_current_state_are_found_by_their_tools_key_not_their_words(panel):
    cards = cards_in(window(panel))
    for t in tools():
        cards.row(t)
    assert sorted(cards.subtitles) == ["disk-unlock", "updates", "zoom"]
    cards.show_status("updates", "On. Turn them on or off.")
    assert cards.subtitles["updates"][0].told("set_subtitle") == [("On. Turn them on or off.",)]


def test_a_row_shows_its_tool_and_starts_it_and_setup_waits_until_setup_is_done(panel):
    started = []
    cards = cards_in(window(panel, activate_tool=started.append))
    setup = next(t for t in tools() if t.title == "Setup checklist")
    row = cards.row(setup)
    assert row.kwargs == {"title": "Setup checklist", "subtitle": setup.about, "activatable": True}
    assert cards.setup_row is row
    assert row.told("set_visible") == [(False,)]
    (_signal, activated, _extra), = row.handlers
    activated(row)
    assert started == [setup]


def test_a_card_starts_its_tool_and_a_guide_card_has_no_line(panel):
    started = []
    cards = cards_in(window(panel, activate_tool=started.append))
    listed = tools()
    small = next(t for t in listed if t.look == "small" and not str(t.action).startswith("guide"))
    card = cards.tile(small)
    assert card.line.kwargs["label"] == small.about
    assert "ek-small" in card.kwargs["css_classes"]
    card.press.handlers[0][1](card.press)
    assert started == [small]
    topic = next(t for t in listed if t.action == "guide-welcome")
    assert cards.tile(topic).line.kwargs["label"] == ""


def test_the_webcam_card_gets_a_switch_that_follows_the_webcam_pages_own(panel):
    webcam = types.SimpleNamespace(card=None, switch=Widget())
    cards = cards_in(window(panel, webcam=webcam))
    card = cards.tile(next(t for t in tools() if t.action == "webcam"))
    assert webcam.card is card
    ((name, corner, other, flags), (name2, corner2, other2, flags2)) = webcam.switch.told("bind_property")
    assert (name, other, name2, other2) == ("active", "active", "sensitive", "sensitive")
    assert corner is corner2
    assert flags == flags2 == cards_module().BOTH_WAYS


def test_a_tool_is_found_by_its_title(panel):
    cards = cards_in(window(panel, tools=tools()))
    assert cards.find("Free up disk space").page == "home"


def test_a_page_inside_a_tab_has_a_way_back_to_its_tab_then_its_banner_and_parts(panel):
    opened = []
    shown = window(panel, stack=Widget(), open_tab=opened.append)
    banner = types.SimpleNamespace(root="the banner")
    cards_in(shown).detail_page("ports", banner, ["the list"])
    ((page, name),) = shown.stack.told("add_named")
    assert name == "ports"
    back, *rest = [w for (w,) in page.box.told("append")]
    assert rest == ["the banner", "the list"]
    back.handlers[0][1](back)
    assert opened == ["network"]


def test_the_pages_inside_tabs_are_boot_ports_history_webcam_the_look_pages_and_the_terminal(panel):
    shown = window(panel, stack=Widget(), tools=tools(), network=types.SimpleNamespace(
        let_in=types.SimpleNamespace(group="ports group")), webcam=types.SimpleNamespace(group="webcam group"),
        yours=types.SimpleNamespace(pages=[("dark", "A line"), ("slides", ""), ("fonts", "")]),
        help=types.SimpleNamespace(terminal_list=lambda: "commands"))
    cards_in(shown).detail_pages()
    names = [name for _page, name in shown.stack.told("add_named")]
    assert names == ["boot", "ports", "history", "webcam", "dark", "slides", "fonts", "terminal"]
    assert callable(shown.show_boot)
