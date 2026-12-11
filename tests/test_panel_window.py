import sys
import types

import evenkeel_os_guide as guide
import pytest
from panel_fakes import JOURNAL, STARTED_FLAGS, Program, SubprocessFlags, Widget, recorder, reply_window, window

REFRESH_AFTER = 4
TWO_TOOLS = 2
LAYOUT = "/usr/bin/evenkeel-os-layout"
TOOLS = "/usr/bin/evenkeel-os-tools"
PACKAGES = "/usr/bin/evenkeel-os-packages"
FAILED = 1
WELCOME_PAGE = "login-welcome"


def tool(panel, action, title="Odd tool"):
    return panel.Tool("home", "Group", title, "About it", "icon-name", action)


def test_a_tool_has_no_command_or_keywords_unless_given(panel):
    row = tool(panel, [TOOLS, "setup"])
    assert (row.page, row.group, row.title, row.about, row.icon, row.action) == (
        "home", "Group", "Odd tool", "About it", "icon-name", [TOOLS, "setup"])
    assert (row.command, row.keywords) == ("", "")


def test_a_tool_scores_two_for_a_word_in_its_title_and_one_in_its_about_command_or_keywords(panel):
    row = panel.Tool("p", "Hidden group", "Free space", "Remove things", "i", ["x"], "evenkeel-os-tools free-space",
                     "clean")
    assert [row.score([word]) for word in ("free", "things", "evenkeel-os-tools", "clean")] == [2, 1, 1, 1]
    assert [row.score(words) for words in (["free", "clean"], ["free", "nothing"], ["hidden"])] == [3, 2, 0]


def test_two_tools_with_the_same_words_are_still_two_tools(panel):
    assert tool(panel, ["x"]) != tool(panel, ["x"])
    assert len({tool(panel, ["x"]), tool(panel, ["x"])}) == TWO_TOOLS


def activations(panel, monkeypatch, action, spawned=True):
    """The calls the window makes when a tool with this action is picked."""
    calls = []
    shown = window(panel, tabs={key: Widget() for key, _name, _icon, _parts in panel.TABS})
    for name in ("pick_windows_file", "zoom_choice", "show", "go", "remove_codecs", "run_tool", "toast"):
        setattr(shown, name, recorder(calls, name))
    monkeypatch.setattr(panel, "spawn", lambda argv: calls.append(("spawn", (argv,), {})) or spawned)
    shown.activate_tool(tool(panel, action, "Odd tool"))
    return calls


@pytest.mark.parametrize(("action", "expected"), [
    ("windows", [("pick_windows_file", (), {})]), ("zoom", [("zoom_choice", (), {})]),
    ("layout", [("show", ("look",), {})]), ("network", [("show", ("network",), {})]),
    ("sharing", [("show", ("sharing",), {})]), ("bootopts", [("go", ("boot",), {})]),
    ("webcam", [("go", ("webcam",), {})]), ("ports", [("go", ("ports",), {})]), ("dark", [("go", ("dark",), {})]),
    ("slides", [("go", ("slides",), {})]), ("fonts", [("go", ("fonts",), {})]), ("guide", [("show", ("guide",), {})]),
    ("guide-welcome", [("go", ("guide-welcome",), {})]), ("codecs-remove", [("remove_codecs", (), {})])])
def test_a_tool_named_by_a_word_opens_what_the_word_names(panel, monkeypatch, action, expected):
    assert activations(panel, monkeypatch, action) == expected


def test_one_of_our_own_programs_runs_with_its_windows_inside(panel, monkeypatch):
    action = [TOOLS, "setup"]
    assert activations(panel, monkeypatch, action) == [("run_tool", ("Odd tool", action), {})]


def test_any_other_program_is_started_and_a_failed_start_says_so(panel, monkeypatch):
    action = ["gnome-control-center", "background"]
    assert activations(panel, monkeypatch, action) == [("spawn", (action,), {})]
    assert activations(panel, monkeypatch, action, spawned=False) == [
        ("spawn", (action,), {}), ("toast", ("Odd tool didn't start.",), {})]


def test_a_word_that_names_nothing_is_started_as_a_program_too(panel, monkeypatch):
    assert activations(panel, monkeypatch, "something-else") == [("spawn", ("something-else",), {})]


def page_of(panel, key):
    """What a page holds, in order: a section's name, or a heading with its cards' or rows' names."""
    shown = window(panel, tools=panel.tool_list(), first_cards={}, last_cards={}, setup_row=None)
    made = []

    def leaf(name):
        def build(page):
            made.append(name)
            page.add(Widget(leaf=name))
        return build
    shown.home = types.SimpleNamespace(footer=leaf("footer"))
    for name in ("home_start", "apps_start", "updates_start", "disk_start", "look_start", "help_start"):
        setattr(shown, name, leaf(name))
    shown.network = types.SimpleNamespace(fill=leaf("network_page"))
    shown.sharing = types.SimpleNamespace(fill=leaf("sharing_page"))
    shown.row = lambda row_tool: Widget(row=row_tool.title)
    shown.tile = lambda card_tool: Widget(row=card_tool.title)
    held = []
    for (item,) in shown.page(key).box.told("append"):
        if "leaf" in item.kwargs:
            held.append(item.kwargs["leaf"])
        elif "title" in item.kwargs:        # Home's rows
            held.append((item.kwargs["title"], [row.kwargs["row"] for (row,) in item.told("add")]))
        else:       # a heading and a grid of cards
            (heading,), (cards,) = item.told("append")
            held.append((heading.kwargs["label"], [card.kwargs["row"] for (card,) in cards.told("append")]))
    return held, made


def test_home_is_its_own_top_then_quick_fixes_with_setup_then_the_footer(panel):
    held, made = page_of(panel, "home")
    assert held == ["home_start", ("Quick fixes", ["Undo the last update", "Free up disk space",
                                                   "Save problem details", "Setup checklist"]), "footer"]
    assert made == ["home_start", "footer"]


@pytest.mark.parametrize(("key", "expected"), [
    ("apps", ["apps_start", ("Add apps", ["Get apps", "Install a package file", "Windows programs"]),
              ("Apps you added", ["Remove apps", "Start apps at login", "Repair app boxes"]),
              ("Extras", ["Media codecs", "Remove media codecs", "Get a VPN", "Zoom meetings", "Webcam Control"])]),
    ("updates", ["updates_start", ("Updates", ["Automatic updates", "Update firmware", "Undo the last update"]),
                 "disk_start", ("Advanced", ["Boot options", "Restart into BIOS settings", "Test automatic rollback",
                                             "Test warning messages"])]),
    ("network", ["network_page"]), ("sharing", ["sharing_page"]), ("look", ["look_start"]),
    ("help", ["help_start", ("EvenKeelOS guide", ["EvenKeelOS guide", *(t[1] for t in guide.TOPICS)]),
              ("When something goes wrong", ["Save problem details", "Undo the last update"])])])
def test_each_tab_is_its_own_sections_then_its_tools_cards_under_their_headings(panel, key, expected):
    held, _made = page_of(panel, key)
    assert held == expected


def test_home_starts_with_its_parts_and_the_layout_in_use(panel, commands):
    commands.answer(LAYOUT, stdout="windows\n")
    calls = []
    shown = window(panel, home=types.SimpleNamespace(fill=recorder(calls, "fill"),
                                                     show_layout=recorder(calls, "show_layout")))
    shown.home_start("page")
    assert calls == [("fill", ("page",), {}), ("show_layout", ("windows",), {})]


def test_every_tools_page_is_a_part_of_exactly_one_tab(panel):
    parts = [part for _key, _name, _icon, parts in panel.TABS for part in parts]
    assert len(parts) == len(set(parts))
    assert {tool.page for tool in panel.tool_list()} <= set(parts)
    assert panel.TAB_OF == {"home": "home", "apps": "apps", "updates": "updates", "disk": "updates",
                            "safety": "updates", "network": "network", "sharing": "sharing", "look": "look",
                            "help": "help"}


def test_the_tab_names_are_translated_as_tab_names(panel, monkeypatch):
    asked = []
    monkeypatch.setattr(panel, "pgettext", lambda context, text: asked.append(context) or text.upper())
    assert panel.page_names() == {"home": "HOME", "apps": "APPS", "updates": "UPDATES AND DISK",
                                  "network": "NETWORK SAFETY", "sharing": "SHARED FOLDERS", "look": "LOOK AND FEEL",
                                  "help": "HELP"}
    assert set(asked) == {"Wheelhouse tab"}


def tabbed(panel, **attributes):
    """A window with its tabs and only what moving between pages needs."""
    calls = []
    shown = window(panel, **{"tabs": {key: Widget() for key in ("home", "updates", "help")}, "trail": ["x"],
                             "last_tab": "home", "stack": Widget(), "search": Widget(), "back": Widget(),
                             **attributes})
    shown.show_waiting = recorder(calls, "show_waiting")
    shown.present = recorder(calls, "present")
    return shown, calls


def lit(shown):
    return {key: tab.told("set_active")[-1][0] for key, tab in shown.tabs.items() if tab.told("set_active")}


@pytest.mark.parametrize(("asked", "opened"), [("updates", "updates"), ("nowhere", "home")])
def test_opening_on_a_page_shows_its_tab_fresh_and_focuses_the_tab(panel, asked, opened):
    shown, calls = tabbed(panel)
    shown.show(asked)
    assert shown.stack.told("set_visible_child_name") == [(opened,)]
    assert lit(shown) == {key: key == opened for key in shown.tabs}
    assert shown.search.told("set_text") == [("",)]
    assert shown.trail == []
    assert shown.last_tab == opened
    assert shown.back.told("set_visible") == [(False,)]
    assert shown.tabs[opened].told("grab_focus") == [()]
    assert [name for name, _args, _kwargs in calls] == ["show_waiting", "present"]


def test_clicking_a_tab_opens_it_and_lights_only_it_even_when_it_was_lit_already(panel):
    shown, _calls = tabbed(panel)
    for _click in range(2):
        shown.on_tab(shown.tabs["help"], "help")
        assert lit(shown) == {"home": False, "updates": False, "help": True}
    assert shown.stack.told("set_visible_child_name") == [("help",), ("help",)]
    assert shown.last_tab == "help"


def test_a_page_opened_from_inside_another_is_where_an_emptied_search_goes_back_to(panel):
    shown, _calls = tabbed(panel, last_tab="help")
    shown.show_page("updates")
    assert shown.last_tab == "updates"
    shown.show_page("guide")
    assert shown.last_tab == "updates"


@pytest.mark.parametrize(("upper", "shown_now"), [(900, True), (601, False), (500, False)])
def test_the_arrow_shows_only_while_some_tabs_do_not_fit(panel, upper, shown_now):
    adj = Widget()
    adj.get_upper = lambda: upper
    adj.get_page_size = lambda: 600
    more = Widget()
    window(panel, more=more).on_tabs_resized(adj)
    assert more.told("set_visible") == [(shown_now,)]


@pytest.mark.parametrize(("name", "tab"), [("guide", "help"), ("guide-welcome", "help"), ("search", None),
                                          ("updates", "updates")])
def test_a_page_lights_its_own_tab_the_guide_lights_help_and_search_results_none(panel, name, tab):
    shown, _calls = tabbed(panel)
    shown.show_page(name)
    assert lit(shown) == {key: key == tab for key in shown.tabs}


def test_emptying_the_search_box_goes_back_to_the_last_tab_only_from_the_results(panel):
    shown, _calls = tabbed(panel, last_tab="updates", answers=Widget())
    shown.answers.first = print
    shown.search.get_text = lambda: " "
    shown.stack.get_visible_child_name = lambda: "help"
    shown.on_search(shown.search)
    assert shown.stack.told("set_visible_child_name") == []
    shown.stack.get_visible_child_name = lambda: "search"
    shown.on_search(shown.search)
    assert shown.stack.told("set_visible_child_name") == [("updates",)]
    assert shown.answers.first is None          # so Enter in the empty box opens nothing


def answers_to(panel, monkeypatch, typed):
    """What the answer screen shows for words typed, and the window showing it."""
    shown, calls = tabbed(panel, tools=panel.tool_list(), answers=Widget())
    shown.search.get_text = lambda: typed
    shown.on_search(shown.search)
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
    assert lit(shown) == {key: False for key in shown.tabs}
    assert ("show_waiting", (), {}) in calls


def test_a_tool_on_two_tabs_is_one_answer_and_words_that_match_nothing_show_none(panel, monkeypatch):
    _shown, _calls, found = answers_to(panel, monkeypatch, "revert")
    assert [title for _icon, title, _line, _opened in found] == ["Undo the last update"]
    _shown, _calls, found = answers_to(panel, monkeypatch, "unused")       # only the Disk tab's copy says it
    assert [(title, line) for _icon, title, line, _opened in found] == [
        ("Free up disk space", "Remove old system versions and unused app parts")]
    _shown, _calls, found = answers_to(panel, monkeypatch, "zzzz")
    assert found == []


@pytest.mark.parametrize(("at", "end", "to"), [(0, 600, 300), (450, 600, 600), (600, 600, 0)])
def test_the_arrow_moves_the_tabs_one_width_along_then_back_to_the_start(panel, at, end, to):
    adj = Widget()
    adj.get_value = lambda: at
    adj.get_upper = lambda: end + 300
    adj.get_page_size = lambda: 300
    scroll = Widget()
    scroll.get_hadjustment = lambda: adj
    window(panel, tab_scroll=scroll).on_more(None)
    assert adj.told("set_value") == [(to,)]


def test_an_admin_change_starts_the_helper_through_pkexec_and_toasts_when_it_worked(panel, monkeypatch):
    program = Program()
    shown = reply_window(panel, monkeypatch, program)
    after = recorder(shown.calls, "after")
    shown.admin_reply(["sharing", "on"], "Sharing is on.", None, after)
    assert program.started == [(panel.ADMIN + ["sharing", "on"], STARTED_FLAGS)]
    assert program.text is None
    program.finish()
    assert shown.calls == [("toast", ("Sharing is on.",), {}), ("after", (), {}), ("refresh", (), {}),
                           ("timeout", (REFRESH_AFTER, shown.refresh), {})]


def test_a_password_given_is_sent_to_the_helper_on_its_standard_input(panel, monkeypatch):
    program = Program()
    shown = reply_window(panel, monkeypatch, program)
    shown.admin_reply(["sharing", "password"], "Saved.", "secret")
    assert program.started == [(panel.ADMIN + ["sharing", "password"], STARTED_FLAGS | SubprocessFlags.STDIN_PIPE)]
    assert program.text == "secret"


@pytest.mark.parametrize(("rc", "out", "toast"), [
    (1, "first\nthe reason\n", "the reason"), (3, "the reason\n", "the reason"), (4, "x\nthe reason", "the reason"),
    (2, "the reason\n", "Nothing changed."), (1, "", "Nothing changed."), (1, "\n", "Nothing changed."),
    (5, "the reason\n", "Nothing changed.")])
def test_a_helper_that_refuses_gives_its_own_last_line_only_for_its_own_codes(panel, monkeypatch, rc, out, toast):
    program = Program(out=out, rc=rc)
    shown = reply_window(panel, monkeypatch, program)
    after = recorder(shown.calls, "after")
    shown.admin_reply(["sharing", "on"], "Sharing is on.", None, after)
    program.finish()
    assert shown.calls[0] == ("toast", (toast,), {})
    assert shown.last_reply == (rc, toast)
    assert "after" not in [name for name, _args, _kwargs in shown.calls]
    assert shown.calls[-2:] == [("refresh", (), {}), ("timeout", (REFRESH_AFTER, shown.refresh), {})]


def test_a_helper_that_did_not_exit_counts_as_failed(panel, monkeypatch):
    program = Program(exited=False, rc=0, out="a reason\n")
    shown = reply_window(panel, monkeypatch, program)
    shown.admin_reply(["sharing", "on"], "Sharing is on.")
    program.finish()
    assert shown.calls[0] == ("toast", ("a reason",), {})


def test_an_answer_that_cannot_be_read_counts_as_having_no_words(panel, monkeypatch):
    program = Program(finish_error=True, rc=1)
    shown = reply_window(panel, monkeypatch, program)
    shown.admin_reply(["sharing", "on"], "Sharing is on.")
    program.finish()
    assert shown.calls[0] == ("toast", ("Nothing changed.",), {})


def test_a_helper_that_cannot_start_says_nothing_changed_and_still_runs_after_any(panel, monkeypatch):
    program = Program(start_error=True)
    shown = reply_window(panel, monkeypatch, program)
    after_any = recorder(shown.calls, "after_any")
    shown.helper_reply(panel.ADMIN + ["x"], "Done.", after_any=after_any)
    assert shown.calls == [("toast", ("Nothing changed.",), {}), ("after_any", (), {})]
    assert shown.last_reply == (1, "Nothing changed.")
    assert program.callback is None


def test_after_any_runs_however_the_helper_ended_and_before_the_refresh(panel, monkeypatch):
    program = Program(rc=FAILED)
    shown = reply_window(panel, monkeypatch, program)
    after_any = recorder(shown.calls, "after_any")
    shown.helper_reply(panel.ADMIN + ["x"], "Done.", after_any=after_any)
    program.finish()
    assert [name for name, _args, _kwargs in shown.calls] == ["toast", "after_any", "refresh", "timeout"]


# Boot options: picked with the switches or typed, saved together with Apply

INIT_STEPS = [("new", "Stack"), ("new", "SearchEntry"), ("new", "Banner"), *[("call", "add_breakpoint")] * 3,
              ("call", "connect:close-request"), ("call", "refresh")]


def opened_window(panel, monkeypatch, commands, threads=None):
    """A Wheelhouse window made on the noting toolkit, its state readers noted in threads instead of started."""
    commands.answer(LAYOUT, stdout="windows\n")
    monkeypatch.setattr(panel, "Dialogs", Widget)
    monkeypatch.setattr(panel, "threading", types.SimpleNamespace(Thread=lambda target, daemon: (
        threads.append(target) if threads is not None else None) or JOURNAL.append(("call", "refresh")) or Widget()))
    monkeypatch.setattr(panel, "yours", types.SimpleNamespace(Yours=lambda _window: types.SimpleNamespace(
        pages=[(Widget(), "A line"), (Widget(), "A line"), (Widget(), "")],
        dark_tile=lambda _opened: Widget(), slides_tile=lambda _opened: Widget(), fonts_tile=lambda _opened: Widget())))
    return panel.Window("the app", types.SimpleNamespace())


def test_the_window_builds_its_pages_tabs_and_handlers_in_order(panel, monkeypatch, commands):
    threads = []
    opened = opened_window(panel, monkeypatch, commands, threads)
    assert opened.kwargs == {"application": "the app", "title": "EvenKeelOS Wheelhouse", "default_width": 1040,
                             "default_height": 760, "width_request": 360, "height_request": 360}
    (signal, handler), = opened.text_size.told("connect")
    assert signal == "changed::text-scaling-factor"
    fitted = []
    opened.fit_to_text = lambda: fitted.append(True)
    handler(opened.text_size, "text-scaling-factor")
    assert fitted == [True]
    tab_keys = [key for key, _name, _icon, _parts in panel.TABS]
    assert [args[1] for args in opened.stack.told("add_named")] == (
        tab_keys + ["search", "tool", "guide"] + [f"guide-{topic[0]}" for topic in guide.TOPICS] +
        ["boot", "ports", "webcam", "dark", "slides", "fonts", "terminal"])
    assert list(opened.tabs) == tab_keys
    for key, tab in opened.tabs.items():
        assert tab.handlers == [("clicked", opened.on_tab, (key,))]
        assert tab.kwargs["css_classes"] == ["ek-tab"]
        assert tab.kwargs["child"].kwargs["label"] == panel.page_names()[key]
    assert ("close-request", opened.on_close, ()) in opened.handlers
    (changed, (signal, enter, _args)) = opened.search.handlers
    assert changed == ("search-changed", opened.on_search, ())
    pressed = []
    opened.answers.first = lambda: pressed.append("best match")
    enter(opened.search)
    assert (signal, pressed) == ("activate", ["best match"])
    assert [step for step in JOURNAL if step in INIT_STEPS] == INIT_STEPS[:-1] + [INIT_STEPS[-1]] * len(threads)
    assert threads == [opened.read_state, opened.read_webcam, opened.read_network, opened.read_boot]
    assert (opened.before, opened.last_tab, opened.trail) == ("home", "home", [])
    assert ("call", "connect:changed") in JOURNAL          # the tab row's width: the arrow follows it


def test_the_top_bar_holds_the_back_arrow_the_name_the_search_box_and_the_tabs(panel, monkeypatch, commands):
    opened = opened_window(panel, monkeypatch, commands)
    content = opened.stack       # the pages, in the toolbar view the toasts hold
    (view,), = opened.toasts.told("set_child")
    assert view.kwargs["content"] is content
    assert opened.told("set_content") == [(opened.toasts,)]
    (top,), (tabs,), (waiting,) = view.told("add_top_bar")
    assert top.kwargs["css_classes"] == ["ek-top", "ek-search"]
    assert top.kwargs["title_widget"].kwargs == {"child": opened.search, "maximum_size": 560, "hexpand": True}
    (back,), (brand,) = top.told("pack_start")
    assert back is opened.back
    assert [args[0] for args in brand.told("append")][1] is opened.brand_name
    assert tabs.kwargs["css_classes"] == ["ek-top", "ek-tabs"]
    assert [args[0] for args in tabs.told("append")] == [opened.tab_scroll, opened.more]
    assert waiting is opened.waiting
    assert opened.more.handlers == [("clicked", opened.on_more, ())]
    (narrow,), (chips,), (least,) = opened.told("add_breakpoint")
    assert narrow.told("add_setter") == [(opened.brand_name, "visible", False)]
    assert chips.told("add_setter")[0] == (opened.brand_name, "visible", False)
    assert least.told("add_setter")[0] == (opened.brand_name, "visible", False)



# Webcam Control's switch, on the Apps page

def test_reading_the_network_happens_off_screen_and_both_pages_are_shown_after(panel, monkeypatch):
    shown = window(panel, network=types.SimpleNamespace(show="network show", switches={"ssh": 1, "ipp": 2}),
                   sharing=types.SimpleNamespace(show="sharing show"))
    later = []
    monkeypatch.setattr(panel.GLib, "idle_add", lambda *args: later.append(args))
    monkeypatch.setattr(panel.net, "let_in", lambda _zone: {"ssh", "ipp"})
    monkeypatch.setattr(panel.net, "running", lambda service: service == "ssh")
    monkeypatch.setattr(panel.net, "networks", lambda: ["the networks"])
    monkeypatch.setattr(panel.net, "default_zone", lambda: "public")
    monkeypatch.setattr(panel.letin, "load", lambda: "let in")
    for name, value in (("load", "shared"), ("set_up", True), ("running", False)):
        monkeypatch.setattr(panel.sharing, name, lambda v=value: v)
    shown.read_network()
    assert later == [("network show", ["the networks"], "public", {"ssh"}, "let in"),
                     ("sharing show", "shared", ["the networks"], True, False)]


def test_reading_the_state_happens_off_screen_and_is_shown_after(panel, monkeypatch):
    shown = window(panel, webcam=types.SimpleNamespace(show="the webcam section's show"))
    later = []
    monkeypatch.setattr(panel.GLib, "idle_add", lambda *args: later.append(args))
    monkeypatch.setattr(panel.webcam, "state", lambda: "mixed")
    monkeypatch.setattr(panel.webcam, "browsers_installed", lambda: ["com.google.Chrome"])
    shown.read_webcam()
    assert later == [("the webcam section's show", "mixed", ["com.google.Chrome"])]


def test_the_webcam_tool_found_by_search_opens_its_page(panel, monkeypatch):
    (found,) = [t for t in panel.tool_list() if t.action == "webcam"]
    assert found.score(["webcam", "brave"])
    assert activations(panel, monkeypatch, "webcam") == [("go", ("webcam",), {})]


def overview(panel):
    """A window with only what showing the state needs: Home, the disk row and the rows with a state."""
    shown = window(panel, subtitles={}, **{name: Widget() for name in (
        "home", "disk_row", "disk_bar", "updates_banner", "setup_row")})
    shown.disk_row.name, shown.updates_banner.title = Widget(), Widget()
    return shown


def test_the_rows_that_show_the_current_state_are_found_by_their_tools_key_not_their_words(panel):
    shown = overview(panel)
    for t in panel.tool_list():
        shown.row(t)
    assert sorted(shown.subtitles) == ["disk-unlock", "updates", "zoom"]
    shown.show_state(overview_state(unlock=True))
    assert shown.subtitles["updates"][0].told("set_subtitle")[-1] == ("On. Turn them on or off.",)
    assert shown.subtitles["disk-unlock"][0].told("set_subtitle")[-1] == ("On. Skip the disk password at startup.",)


def overview_state(**changes):
    disk = types.SimpleNamespace(free=10 ** 9, used=10 ** 9, total=2 * 10 ** 9)
    return {"staged": None, "paused": None, "on": True, "boot_low": False, "since": "", "disk": disk,
            "unlock": False, "usual": False, "chrome": False, "setup_done": False, **changes}


def test_the_state_read_goes_to_home_and_to_the_disk_row(panel):
    shown = overview(panel)
    state = overview_state()
    shown.show_state(state)
    assert shown.home.told("show") == [(state,)]
    assert shown.disk_row.name.told("set_label") == [("1.0 GB free",)]
    assert shown.disk_bar.told("set_value") == [(0.5,)]
    assert shown.updates_banner.title.told("set_label") == [("Automatic updates on",)]
    assert shown.updates_banner.told("colour") == [()]
    assert shown.setup_row.told("set_visible") == [(False,)]


def test_the_updates_banner_turns_amber_when_updates_need_you_and_setup_shows_once_done(panel):
    shown = overview(panel)
    shown.show_state(overview_state(on=False, setup_done=True))
    assert shown.updates_banner.title.told("set_label") == [("Updates off",)]
    assert shown.updates_banner.told("colour") == [("ek-warn",)]
    assert shown.setup_row.told("set_visible") == [(True,)]


def test_the_startup_partition_room_is_read_with_the_state(panel, monkeypatch, tmp_path):
    sent = []
    monkeypatch.setattr(panel.GLib, "idle_add", lambda fn, state: sent.append(state))
    monkeypatch.setattr(panel.bootspace, "boot_low", lambda: (1, 2, 3))
    monkeypatch.setattr(panel.zoom, "chrome_command", lambda: "")
    monkeypatch.setattr(panel.zoom, "uses_usual_browser", lambda: False)
    tools_module = types.SimpleNamespace(updates_on=lambda: True, paused_until=lambda: None, when=lambda d: "",
                                         DISK_UNLOCK_ON=tmp_path / "unlock")
    monkeypatch.setattr(panel.health, "deployments", lambda: [{"booted": True}])
    window(panel, t=tools_module).read_state()
    assert sent[-1]["boot_low"] is True


@pytest.mark.parametrize(("action", "opens"), [("boot-space", ("Startup partition", [TOOLS, "boot-space"])),
                                               ("updates", ("Automatic updates", [TOOLS, "updates"]))])
def test_homes_details_button_opens_the_tool_home_is_showing(panel, action, opens):
    calls = []
    shown = window(panel, run_tool=lambda *args: calls.append(args))
    shown.on_home_button(action)
    assert calls == [opens]


@pytest.mark.parametrize(("dropped", "opens"), [
    ("/home/a/app.rpm", ("Install a package file", [PACKAGES, "install", "/home/a/app.rpm"])),
    ("/home/a/setup.EXE", ("Windows programs", [PACKAGES, "windows", "/home/a/setup.EXE"]))])
def test_a_file_dropped_on_wheelhouse_opens_the_tool_for_its_kind(panel, dropped, opens):
    calls = []
    shown = window(panel, run_tool=lambda *args: calls.append(args))
    files = types.SimpleNamespace(get_files=lambda: [types.SimpleNamespace(get_path=lambda: dropped)])
    shown.on_drop(None, files, 0, 0, Widget())
    assert calls == [opens]


@pytest.mark.parametrize(("maximized", "resized"), [(False, [(1508, 1102)]), (True, [])])
def test_the_open_window_resizes_when_the_text_size_changes_unless_maximized(panel, monkeypatch, maximized, resized):
    monkeypatch.setattr(panel, "grown", lambda w, h, _gdk: (round(w * 1.45), round(h * 1.45)))
    shown = window(panel)
    shown.is_maximized = lambda: maximized
    shown.is_fullscreen = lambda: False
    sizes = []
    shown.set_default_size = lambda w, h: sizes.append((w, h))
    shown.fit_to_text()
    assert sizes == resized


def test_picking_a_windows_program_opens_a_file_window_for_exe_and_msi_and_runs_the_pick(panel, monkeypatch):
    calls = []
    shown = window(panel, run_tool=recorder(calls, "run_tool"))
    opened = []
    monkeypatch.setattr(panel, "open_file", lambda *args: opened.append(args))
    shown.pick_windows_file()
    (parent, title, (name, patterns), picked), = opened
    assert (parent, title, name, patterns) == (shown, "Pick a Windows program", "Windows programs (.exe, .msi)",
                                               ["*.exe", "*.msi", "*.EXE", "*.MSI"])
    picked(None)
    assert calls == []
    picked("/home/a/Downloads/setup.exe")
    assert calls == [("run_tool", ("Windows programs",
                                   [panel.PACKAGES_PROGRAM, "windows", "/home/a/Downloads/setup.exe"]), {})]



def test_every_show_me_in_the_guide_that_opens_a_page_names_a_tab_or_a_page_inside_one(panel):
    pages = {show.split(":", 1)[1] for _key, _title, _icon, _about, articles in guide.TOPICS
             for _heading, steps in articles for _text, show in steps if show.startswith("page:")}
    assert pages <= set(panel.page_names()) | set(panel.panel_words.DETAIL_TAB)
    assert {"boot", "ports"} <= pages


def test_a_new_layout_shows_on_its_home_card(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    shown = window(panel, home=Widget(), toast=lambda _text: None)
    shown.on_layout(Widget(), "windows")
    assert shown.home.told("show_layout") == [("windows",)]


def test_the_window_style_holds_homes_too(panel, monkeypatch):
    provider = Widget()
    monkeypatch.setattr(panel.Gtk, "CssProvider", lambda: provider)
    panel.open_window(types.SimpleNamespace())
    assert provider.told("load_from_data") == [(panel.CSS + panel.home_page.CSS + panel.tiles.CSS + panel.answers.CSS,)]


def test_the_guide_opens_with_no_box_to_hide_it_and_the_welcome_page_at_login_has_one(panel):
    opened = []
    hide = Widget()
    shown = window(panel, guide=types.SimpleNamespace(hide=hide), go=opened.append,
                   present=lambda: opened.append("up"))
    shown.show("guide")
    assert hide.told("set_visible") == []
    shown.show(panel.LOGIN_WELCOME)
    assert opened == ["guide", "up", f"guide-{guide.WELCOME}", "up"]
    assert hide.told("set_visible") == [(True,)]


def test_showing_a_tab_opens_it_and_an_unknown_page_opens_home(panel):
    calls = []
    shown = window(panel, tabs={"home": Widget(), "look": Widget()}, open_tab=calls.append, present=lambda: None,
                   go=lambda page: calls.append(f"go {page}"))
    shown.show("look")
    for page in ("nowhere", "guides", f"guide-{guide.WELCOME}"):
        shown.show(page)
    assert calls == ["look", "home", "home", "home"]
    assert shown.tabs["look"].told("grab_focus") == [()]


@pytest.mark.parametrize(("page", "words", "opens"), [
    ("guide", [], ["guide"]),
    (WELCOME_PAGE, [f"--page={WELCOME_PAGE}"], [WELCOME_PAGE]),
    (WELCOME_PAGE, ["--page=look"], ["look"]),
])
def test_the_command_line_opens_the_page_asked_for(panel, monkeypatch, page, words, opens):
    assert panel.LOGIN_WELCOME == WELCOME_PAGE
    app = Widget()
    opened = []
    app.get_active_window = lambda: types.SimpleNamespace(show=opened.append)
    monkeypatch.setattr(panel.Adw, "Application", lambda **_kwargs: app)
    panel.open_window(types.SimpleNamespace(), page)
    assert app.told("run") == [([panel.TOOLS_PROGRAM, f"--page={page}"],)]
    [(_name, handler, _rest)] = app.handlers
    assert handler(app, types.SimpleNamespace(get_arguments=lambda: ["wheelhouse", *words])) == 0
    assert opened == opens


@pytest.mark.parametrize("works", [True, False])
def test_restart_now_on_home_restarts_the_way_the_top_bar_does_or_says_it_didnt(panel, monkeypatch, works):
    restarted = []
    monkeypatch.setattr(panel.boot_page, "restart_now", lambda: restarted.append(True) or works)
    shown = window(panel, toast=recorder(calls := [], "toast"))
    shown.on_home_button("restart")
    assert restarted == [True]
    assert calls == ([] if works else [("toast", ("The restart didn't start. Use the menu at the top right.",), {})])


def in_use_label(button):
    (inner,) = button.told("set_child")[0]
    (head,) = inner.told("append")[1]
    return head.told("append")[1][0]


def test_a_layout_picked_now_is_in_use_from_the_next_login(panel, commands):
    commands.answer(LAYOUT, stdout="current\n")
    shown = window(panel)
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
    shown = window(panel)
    shown.layout_picker()
    pictures = [b.told("set_child")[0][0].told("append")[0][0] for b in shown.layout_buttons]
    assert [type(p).__name__ for p in pictures] == ["Screenshot", "Screenshot"]
    assert [p.kwargs["file"].args for p in pictures] == [("/usr/share/evenkeel-os/layout-current.png",),
                                                         ("/usr/share/evenkeel-os/layout-windows.png",)]


def test_wheelhouse_tests_load_programs_from_the_repository_not_the_installed_system(panel):
    loaded = sys.modules["evenkeel_os_packages.reading"]
    assert loaded.load_program.__name__ == "repo_program"
