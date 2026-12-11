import sys
import types

import pytest
from panel_fakes import JOURNAL, Widget, lit, page_of, recorder, window


def bar_module():
    """The top bar's module, as the window loaded it."""
    return sys.modules["evenkeel_os_window_top"]


def tabs_of(panel, **attributes):
    """A window with a top bar of three tabs, and only what moving between pages needs."""
    calls = []
    shown = window(panel, **{"trail": ["x"], "last_tab": "home", "stack": Widget(), **attributes})
    shown.top = page_of(bar_module().TopBar, shown, tabs={key: Widget() for key in ("home", "updates", "help")},
                        back=Widget(), search=Widget())
    shown.show_waiting = recorder(calls, "show_waiting")
    return shown, calls


def built(panel):
    """The top bar built on the noting toolkit, in a window that notes its breakpoints and its pages."""
    chips, least = Widget(), Widget()
    shown = window(panel, calls=[], narrow_rows=["side by side"], narrowest_rows=["banner"], answers=Widget(),
                   home=types.SimpleNamespace(narrow=lambda brand: (chips, least)))
    top = bar_module().TopBar(shown)
    view = top.build("the pages")
    return shown, top, view


def test_the_top_bar_holds_the_back_arrow_the_name_the_search_box_and_the_tabs(panel):
    shown, top, view = built(panel)
    assert view.kwargs["content"] == "the pages"
    (bar,), (tabs,), (waiting,) = view.told("add_top_bar")
    assert bar.kwargs["css_classes"] == ["ek-top", "ek-search"]
    assert bar.kwargs["title_widget"].kwargs == {"child": top.search, "maximum_size": 560, "hexpand": True}
    (back,), (brand,) = bar.told("pack_start")
    assert back is top.back
    assert [args[0] for args in brand.told("append")][1] is top.brand_name
    assert tabs.kwargs["css_classes"] == ["ek-top", "ek-tabs"]
    assert [args[0] for args in tabs.told("append")] == [top.tab_scroll, top.more]
    assert waiting is top.waiting
    assert top.more.handlers == [("clicked", top.on_more, ())]
    (narrow,), (chips,), (least,) = shown.told("add_breakpoint")
    assert narrow.told("add_setter") == [(top.brand_name, "visible", False)]
    assert chips.told("add_setter") == [("side by side", "orientation", panel.Gtk.Orientation.VERTICAL)]
    assert least.told("add_setter") == [("side by side", "orientation", panel.Gtk.Orientation.VERTICAL),
                                        ("banner", "orientation", panel.Gtk.Orientation.VERTICAL)]


def test_the_top_bars_buttons_go_back_show_the_open_tool_and_enter_opens_the_best_answer(panel):
    shown, top, _view = built(panel)
    pressed = []
    shown.go_back = lambda: pressed.append("back")
    shown.show_tool = lambda: pressed.append("tool")
    shown.answers.open_first = lambda: pressed.append("best match")
    (_signal, back, _extra), = top.back.handlers
    back(top.back)
    (_signal, show, _extra), = top.waiting.handlers
    show(top.waiting)
    (changed, (signal, enter, _args)) = top.search.handlers
    assert changed == ("search-changed", top.on_search, ())
    enter(top.search)
    assert (signal, pressed) == ("activate", ["back", "tool", "best match"])


def test_each_tab_is_named_for_its_page_and_opens_it(panel):
    _shown, top, _view = built(panel)
    names = sys.modules["evenkeel_os_window_tools"].page_names()
    assert list(top.tabs) == list(names)
    for key, tab in top.tabs.items():
        assert tab.handlers == [("clicked", top.on_tab, (key,))]
        assert tab.kwargs["css_classes"] == ["ek-tab"]
        assert tab.kwargs["child"].kwargs["label"] == names[key]
    assert ("call", "connect:changed") in JOURNAL          # the tab row's width: the arrow follows it


def test_clicking_a_tab_opens_it_and_lights_only_it_even_when_it_was_lit_already(panel):
    shown, _calls = tabs_of(panel)
    for _click in range(2):
        shown.top.on_tab(shown.top.tabs["help"], "help")
        assert lit(shown) == {"home": False, "updates": False, "help": True}
    assert shown.stack.told("set_visible_child_name") == [("help",), ("help",)]
    assert shown.last_tab == "help"


@pytest.mark.parametrize(("upper", "shown_now"), [(900, True), (601, False), (500, False)])
def test_the_arrow_shows_only_while_some_tabs_do_not_fit(panel, upper, shown_now):
    adj = Widget()
    adj.get_upper = lambda: upper
    adj.get_page_size = lambda: 600
    top = page_of(bar_module().TopBar, window(panel), more=Widget())
    top.on_tabs_resized(adj)
    assert top.more.told("set_visible") == [(shown_now,)]


@pytest.mark.parametrize(("at", "end", "to"), [(0, 600, 300), (450, 600, 600), (600, 600, 0)])
def test_the_arrow_moves_the_tabs_one_width_along_then_back_to_the_start(panel, at, end, to):
    adj = Widget()
    adj.get_value = lambda: at
    adj.get_upper = lambda: end + 300
    adj.get_page_size = lambda: 300
    scroll = Widget()
    scroll.get_hadjustment = lambda: adj
    page_of(bar_module().TopBar, window(panel), tab_scroll=scroll).on_more(None)
    assert adj.told("set_value") == [(to,)]


def test_emptying_the_search_box_goes_back_to_the_last_tab_only_from_the_results(panel):
    shown, _calls = tabs_of(panel, last_tab="updates", answers=Widget())
    shown.answers.first = print
    shown.top.search.get_text = lambda: " "
    shown.stack.get_visible_child_name = lambda: "help"
    shown.top.on_search(shown.top.search)
    assert shown.stack.told("set_visible_child_name") == []
    shown.stack.get_visible_child_name = lambda: "search"
    shown.top.on_search(shown.top.search)
    assert shown.stack.told("set_visible_child_name") == [("updates",)]
    assert shown.answers.first is None          # so Enter in the empty box opens nothing


def answers_to(panel, monkeypatch, typed):
    """What the answer screen shows for words typed, and the window showing it."""
    shown, calls = tabs_of(panel, tools=sys.modules["evenkeel_os_window_tools"].tool_list(), answers=Widget())
    shown.top.search.get_text = lambda: typed
    shown.top.on_search(shown.top.search)
    ((found,),) = shown.answers.told("show")
    monkeypatch.setattr(shown, "activate_tool", lambda tool: calls.append(("activate", tool.title)))
    return shown, calls, found


def test_a_plain_question_shows_the_answer_screen_with_the_best_match_first(panel, monkeypatch):
    shown, calls, found = answers_to(panel, monkeypatch, "Something broke after an update")
    assert [title for _icon, title, _line, _opened in found][:2] == ["Undo the last update", "System Update"]
    assert "Guide: Updates and safety" in [title for _icon, title, _line, _opened in found]
    assert found[0][:3] == ("edit-undo-symbolic", "Undo the last update",
                            "Go back to the version from before the last update")
    found[0][3]()
    assert ("activate", "Undo the last update") in calls
    assert shown.stack.told("set_visible_child_name") == [("search",)]
    assert lit(shown) == {key: False for key in shown.top.tabs}
    assert shown.top.back.told("set_visible") == [(False,)]
    assert ("show_waiting", (), {}) in calls


def test_a_tool_on_two_tabs_is_one_answer_and_words_that_match_nothing_show_none(panel, monkeypatch):
    _shown, _calls, found = answers_to(panel, monkeypatch, "revert")
    assert [title for _icon, title, _line, _opened in found] == ["Undo the last update"]
    _shown, _calls, found = answers_to(panel, monkeypatch, "unused")       # only the Disk tab's copy says it
    assert [(title, line) for _icon, title, line, _opened in found] == [
        ("Free up disk space", "Remove old system versions and unused app parts")]
    _shown, _calls, found = answers_to(panel, monkeypatch, "zzzz")
    assert found == []
