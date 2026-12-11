import sys

import evenkeel_os_guide as guide
import pytest
from panel_fakes import Widget, page_of, recorder, window


def jobs_module():
    """The shared state file names, as the window loaded them."""
    return sys.modules["evenkeel_os_jobs"]


def page_module():
    """The guide page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_guide_page"]


def guide_pages(panel, start=None):
    """The guide made on the noting toolkit: its window notes go and toast, start notes programs started."""
    calls = []
    made = window(panel, go=recorder(calls, "go"), toast=recorder(calls, "toast"))
    shown = page_module().GuidePages(made, panel.page_names(), start or recorder(calls, "start", {"start": True}))
    shown.calls = calls
    return shown


def test_every_topic_gets_a_page_and_the_list_of_topics_is_the_guide_page(panel):
    shown = guide_pages(panel)
    stack = Widget()
    shown.add_to(stack)
    names = [name for _page, name in stack.told("add_named")]
    assert names == ["guide", *(f"guide-{key}" for key, *_rest in guide.TOPICS)]


def test_only_the_welcome_page_holds_the_box_to_hide_it_at_login(panel, monkeypatch):
    groups = []
    monkeypatch.setattr(page_module().Adw, "PreferencesGroup", lambda **kwargs: groups.append(Widget(**kwargs))
                        or groups[-1])
    shown = guide_pages(panel)
    shown.add_to(Widget())
    assert len([g for g in groups if (shown.hide,) in g.told("add")]) == 1
    assert shown.hide.kwargs["visible"] is False
    assert shown.hide.kwargs["label"] == "Don't show this again at login"
    assert shown.hide.handlers == [("toggled", shown.on_hide, ())]


def test_a_topic_row_and_the_full_guide_row_open_their_pages(panel, monkeypatch):
    rows = []
    monkeypatch.setattr(page_module().Adw, "ActionRow", lambda **kwargs: rows.append(Widget(**kwargs))
                        or rows[-1])
    shown = guide_pages(panel)
    shown.add_to(Widget())
    first_topic = rows[0]
    (_signal, activated, _extra) = first_topic.handlers[0]
    activated(first_topic)
    full = next(r for r in rows if r.kwargs.get("title") == "The full guide")
    (_signal, activated, _extra) = full.handlers[0]
    activated(full)
    assert shown.calls == [("go", (f"guide-{guide.TOPICS[0][0]}",), {}), ("go", ("guide",), {})]


def test_every_show_me_button_says_what_it_opens_and_opens_it(panel, monkeypatch):
    buttons = []
    monkeypatch.setattr(page_module().Gtk, "Button", lambda **kwargs: buttons.append(Widget(**kwargs))
                        or buttons[-1])
    shown = guide_pages(panel)
    shown.add_to(Widget())
    shows = [show for _key, _title, _icon, _about, articles in guide.TOPICS for _heading, steps in articles
             for _text, show in steps if show]
    assert len(buttons) == len(shows)
    for b, show in zip(buttons, shows, strict=True):
        assert b.told("update_property")[0][1] == [f"Show me: {shown.target(show)}"]
    for b, show in zip(buttons, shows, strict=True):
        shown.calls.clear()
        (_signal, clicked, _extra) = b.handlers[0]
        clicked(b)
        kind, _sep, key = show.partition(":")
        assert shown.calls == ([("start", (["gnome-control-center", key],), {})] if kind == "settings"
                               else [("go", (key if kind == "page" else f"guide-{key}",), {})])


@pytest.mark.parametrize(("show", "target"), [("page:boot", "Updates and disk"), ("settings:wifi", "Settings")])
def test_a_show_me_names_the_tab_a_page_is_in_or_settings(panel, show, target):
    assert guide_pages(panel).target(show) == target


def test_a_show_me_for_a_topic_names_that_topic(panel):
    key, title = guide.TOPICS[0][0], guide.TOPICS[0][1]
    assert guide_pages(panel).target(f"topic:{key}") == title


@pytest.mark.parametrize(("show", "opened"), [("page:boot", ("go", ("boot",), {})),
                                              ("topic:apps", ("go", ("guide-apps",), {})),
                                              ("settings:wifi", ("start", (["gnome-control-center", "wifi"],), {}))])
def test_show_me_opens_a_page_a_topic_or_settings(panel, show, opened):
    shown = guide_pages(panel)
    shown.on_show_me(show)
    assert shown.calls == [opened]


def test_settings_that_did_not_open_say_so(panel):
    shown = guide_pages(panel, start=lambda _argv: False)
    shown.on_show_me("settings:wifi")
    assert shown.calls == [("toast", ("Settings didn't open.",), {})]


def test_dont_show_the_guide_again_is_saved_in_the_shared_state_folder_and_unticking_clears_it(
        panel, monkeypatch, tmp_path):
    monkeypatch.setattr(jobs_module(), "STATE", tmp_path / "state")
    hidden = tmp_path / "state" / "guide-hidden"
    monkeypatch.setattr(jobs_module(), "GUIDE_HIDDEN", hidden)
    shown = page_of(page_module().GuidePages, window(panel))
    ticked = Widget()
    ticked.get_active = lambda: True
    shown.on_hide(ticked)
    assert hidden.exists()
    ticked.get_active = lambda: False
    shown.on_hide(ticked)
    assert not hidden.exists()


def test_a_mark_that_cannot_be_saved_says_so(panel, monkeypatch, tmp_path):
    (tmp_path / "file").write_text("")
    monkeypatch.setattr(jobs_module(), "STATE", tmp_path / "file" / "state")      # a file where a folder must go
    monkeypatch.setattr(jobs_module(), "GUIDE_HIDDEN", tmp_path / "file" / "state" / "guide-hidden")
    shown = page_of(page_module().GuidePages, window(panel, toast=recorder(calls := [], "toast")))
    ticked = Widget()
    ticked.get_active = lambda: True
    shown.on_hide(ticked)
    assert calls == [("toast", ("That couldn't be saved.",), {})]
