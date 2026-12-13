import sys
import types

from conftest import BUILD_FILES
from panel_fakes import Widget, page_of, state_read, window


def page_module():
    """The Updates and disk page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_updates_page"]


def overview(panel):
    """The page with only what showing the state needs: the disk row, its bar and the updates banner."""
    shown = page_of(page_module().UpdatesPage, window(panel), **{name: Widget() for name in (
        "disk_row", "disk_bar", "banner", "go")})
    shown.disk_row.name, shown.banner.title = Widget(), Widget()
    return shown


def test_the_state_read_fills_the_disk_row_and_the_updates_banner(panel):
    shown = overview(panel)
    shown.show(state_read())
    assert shown.disk_row.name.told("set_label") == [("1.0 GB free",)]
    assert shown.disk_row.told("set_subtitle") == [("1.0 GB of 2.0 GB used",)]
    assert shown.disk_bar.told("set_value") == [(0.5,)]
    assert shown.banner.title.told("set_label") == [("Automatic updates on",)]
    assert shown.banner.told("colour") == [()]


def test_the_updates_banner_turns_amber_when_updates_need_you(panel):
    for state in (state_read(on=False), state_read(paused="Friday")):
        shown = overview(panel)
        shown.show(state)
        assert shown.banner.told("colour") == [("ek-warn",)]


def test_a_disk_of_no_size_shows_an_empty_bar(panel):
    shown = overview(panel)
    shown.show(state_read(disk=types.SimpleNamespace(free=0, used=0, total=0)))
    assert shown.disk_bar.told("set_value") == [(0,)]


def made_window(panel):
    """A window with its tools list and only what the Updates and disk tab's start needs."""
    started = []
    shown = window(panel, narrow_rows=[], narrowest_rows=[], tools=sys.modules["evenkeel_os_window_tools"].tool_list(),
                   activate_tool=started.append)
    shown.cards = sys.modules["evenkeel_os_window_cards"].ToolCards(shown)
    return shown, started


def test_the_updates_banner_has_update_now_which_starts_system_update(panel):
    shown, started = made_window(panel)
    page = Widget()
    updates = page_module().UpdatesPage(shown)
    updates.fill_updates(page)
    assert page.told("add") == [(updates.banner.root,)]
    assert shown.narrowest_rows == [updates.banner.words]
    ((go,),) = [args for args in updates.banner.words.told("append") if args[0].kwargs.get("label") == "Update now"]
    go.handlers[0][1](go)
    assert [t.title for t in started] == ["System Update"]


def test_the_disk_section_has_its_room_free_up_space_and_unlock_beside_it(panel):
    shown, started = made_window(panel)
    page = Widget()
    updates = page_module().UpdatesPage(shown)
    updates.fill_disk(page)
    (row,) = shown.narrow_rows
    disk, unlock = [w for (w,) in row.told("append")]
    assert disk is updates.disk_row
    assert disk.told("set_hexpand") == [(True,)]
    assert unlock.told("set_size_request") == [(page_module().DISK_SIDE_WIDTH, -1)]
    assert unlock.name.kwargs["label"] == "Unlock disk automatically"
    assert updates.disk_row.told("insert_child_after") == [(updates.disk_bar, updates.disk_row.top)]
    ((button,),) = updates.disk_row.extra.told("append")
    assert button.kwargs["label"] == "Free up space"
    button.handlers[0][1](button)
    assert [t.title for t in started] == ["Free up disk space"]
    assert len(page.told("add")) == 1


SITUATIONS = {"a new version waiting": {"staged": {"staged": True}}, "updates paused": {"paused": 1_796_000_000},
              "updates off": {"on": False}, "all normal": {}}


def test_the_updates_tab_offers_the_same_next_step_as_home_in_every_situation(panel):
    home = sys.modules["evenkeel_os_home"]
    for situation, changes in SITUATIONS.items():
        state = state_read(**changes)
        shown = overview(panel)
        shown.show(state)
        action, name = home.hero_words(state).button
        assert shown.go.told("set_label") == [(name,)], situation
        assert shown.action == action, situation


def test_both_tabs_buttons_do_the_same_thing(panel, monkeypatch):
    home = sys.modules["evenkeel_os_home"]
    done = []
    monkeypatch.setattr(home, "run_action", lambda w, action: done.append((w, action)))
    shown, _started = made_window(panel)
    updates = page_module().UpdatesPage(shown)
    updates.fill_updates(Widget())
    updates.action = "restart"
    updates.go.handlers[0][1](updates.go)
    assert done == [(shown, "restart")]


def test_with_a_new_version_waiting_the_updates_tab_restarts_as_home_does(panel, monkeypatch):
    home = sys.modules["evenkeel_os_home"]
    asked = []
    monkeypatch.setattr(home.boot_page, "restart_now", lambda: asked.append("restart") or True)
    shown, started = made_window(panel)
    updates = page_module().UpdatesPage(shown)
    updates.fill_updates(Widget())
    updates.action = home.update_button(state_read(staged={"staged": True}))[0]
    updates.go.handlers[0][1](updates.go)
    assert asked == ["restart"] and started == []


def test_there_is_one_rule_for_the_update_button():
    source = (BUILD_FILES / "evenkeel_os_updates_page.py").read_text()
    assert "home_page.update_button(s)" in source and "home_page.run_action(" in source
    assert "Update now" not in source.replace('label=_("Update now")', "")
