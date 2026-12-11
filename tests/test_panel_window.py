import sys
import types

import evenkeel_os_guide as guide
import pytest
from panel_fakes import JOURNAL, Program, STARTED_FLAGS, SubprocessFlags, Widget, lit, page_of, recorder, \
    reply_window, window

REFRESH_AFTER = 4
LAYOUT = "/usr/bin/evenkeel-os-layout"
TOOLS = "/usr/bin/evenkeel-os-tools"
FAILED = 1
WELCOME_PAGE = "login-welcome"
TAB_KEYS = ("home", "updates", "help")


def tool(panel, action, title="Odd tool"):
    return sys.modules["evenkeel_os_window_tools"].Tool("home", "Group", title, "About it", "icon-name", action)


def top_of(made_window, keys=TAB_KEYS):
    """The window's top bar with its tabs, back arrow and search box, made without building it."""
    return page_of(sys.modules["evenkeel_os_window_top"].TopBar, made_window, tabs={key: Widget() for key in keys},
                   back=Widget(), search=Widget(), waiting=Widget())


def activations(panel, monkeypatch, action, spawned=True):
    """The calls the window makes when a tool with this action is picked."""
    calls = []
    shown = window(panel)
    shown.top = top_of(shown, [key for key, _name, _icon, _parts in sys.modules["evenkeel_os_window_tools"].TABS])
    shown.apps = types.SimpleNamespace(**{name: recorder(calls, name) for name in (
        "pick_windows_file", "zoom_choice", "remove_codecs")})
    for name in ("show", "go", "run_tool", "toast"):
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


def tabbed(panel, **attributes):
    """A window with its top bar and only what moving between pages needs."""
    calls = []
    shown = window(panel, **{"trail": ["x"], "last_tab": "home", "stack": Widget(), "before": "home", **attributes})
    shown.top = top_of(shown)
    shown.show_waiting = recorder(calls, "show_waiting")
    shown.present = recorder(calls, "present")
    return shown, calls


@pytest.mark.parametrize(("asked", "opened"), [("updates", "updates"), ("nowhere", "home")])
def test_opening_on_a_page_shows_its_tab_fresh_and_focuses_the_tab(panel, asked, opened):
    shown, calls = tabbed(panel)
    shown.show(asked)
    assert shown.stack.told("set_visible_child_name") == [(opened,)]
    assert lit(shown) == {key: key == opened for key in shown.top.tabs}
    assert shown.top.search.told("set_text") == [("",)]
    assert shown.trail == []
    assert shown.last_tab == opened
    assert shown.top.back.told("set_visible") == [(False,)]
    assert shown.top.tabs[opened].told("grab_focus") == [()]
    assert [name for name, _args, _kwargs in calls] == ["show_waiting", "present"]


def test_a_page_opened_from_inside_another_is_where_an_emptied_search_goes_back_to(panel):
    shown, _calls = tabbed(panel, last_tab="help")
    shown.show_page("updates")
    assert shown.last_tab == "updates"
    shown.show_page("guide")
    assert shown.last_tab == "updates"


@pytest.mark.parametrize(("name", "tab"), [("guide", "help"), ("guide-welcome", "help"), ("search", None),
                                          ("updates", "updates"), ("terminal", "help")])
def test_a_page_lights_its_own_tab_the_guide_lights_help_and_search_results_none(panel, name, tab):
    shown, _calls = tabbed(panel)
    shown.show_page(name)
    assert lit(shown) == {key: key == tab for key in shown.top.tabs}


@pytest.mark.parametrize(("here", "kept"), [("help", "help"), ("tool", "updates")])
def test_a_page_opened_from_another_keeps_the_way_back_and_the_tool_page_goes_back_to_its_own(panel, here, kept):
    shown, calls = tabbed(panel, trail=[], before="updates")
    shown.stack.get_visible_child_name = lambda: here
    shown.go("boot")
    assert shown.trail == [kept]
    assert shown.stack.told("set_visible_child_name") == [("boot",)]
    assert shown.top.back.told("set_visible") == [(True,)]
    assert [name for name, _args, _kwargs in calls] == ["show_waiting"]


def test_opening_the_page_shown_again_adds_no_way_back(panel):
    shown, _calls = tabbed(panel, trail=[])
    shown.stack.get_visible_child_name = lambda: "boot"
    shown.go("boot")
    assert shown.trail == []


@pytest.mark.parametrize(("here", "trail", "after"), [
    ("boot", ["home", "help"], ("help", ["home"], True)), ("boot", ["help"], ("help", [], False)),
    ("boot", [], ("updates", [], False)), ("tool", ["help"], ("updates", ["help"], True))])
def test_back_goes_one_page_back_and_from_a_tool_to_the_page_it_was_opened_from(panel, here, trail, after):
    opened, left, arrow = after
    shown, calls = tabbed(panel, trail=list(trail), before="updates")
    shown.stack.get_visible_child_name = lambda: here
    shown.go_back()
    assert shown.stack.told("set_visible_child_name") == [(opened,)]
    assert shown.trail == left
    assert shown.top.back.told("set_visible") == [(arrow,)]
    assert [name for name, _args, _kwargs in calls] == ["show_waiting"]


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


def test_an_admin_change_passes_after_any_on_to_the_helper(panel, monkeypatch):
    program = Program(rc=FAILED)
    shown = reply_window(panel, monkeypatch, program)
    shown.admin_reply(["webcam-control", "on"], "On.", after_any=recorder(shown.calls, "after_any"))
    program.finish()
    assert [name for name, _args, _kwargs in shown.calls] == ["toast", "after_any", "refresh", "timeout"]


INIT_STEPS = [("new", "Stack"), ("new", "SearchEntry"), ("new", "Banner"), *[("call", "add_breakpoint")] * 3,
              ("call", "connect:close-request"), ("call", "refresh")]


def opened_window(panel, monkeypatch, commands, threads=None, guide_made=None):
    """A Wheelhouse window made on the noting toolkit, its state readers noted in threads instead of started."""
    commands.answer(LAYOUT, stdout="windows\n")
    monkeypatch.setattr(panel, "Dialogs", Widget)
    monkeypatch.setattr(panel, "threading", types.SimpleNamespace(Thread=lambda target, daemon: (
        threads.append(target) if threads is not None else None) or JOURNAL.append(("call", "refresh")) or Widget()))
    monkeypatch.setattr(panel, "yours", types.SimpleNamespace(Yours=lambda _window: types.SimpleNamespace(
        pages=[(Widget(), "A line"), (Widget(), "A line"), (Widget(), "")],
        dark_tile=lambda _opened: Widget(), slides_tile=lambda _opened: Widget(), fonts_tile=lambda _opened: Widget())))
    if guide_made is not None:
        real = panel.guide_page.GuidePages
        monkeypatch.setattr(panel.guide_page, "GuidePages",
                            lambda *args: guide_made.append(args) or real(*args))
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
    tab_keys = [key for key, _name, _icon, _parts in sys.modules["evenkeel_os_window_tools"].TABS]
    assert [args[1] for args in opened.stack.told("add_named")] == (
        tab_keys + ["search", "tool", "guide"] + [f"guide-{topic[0]}" for topic in guide.TOPICS] +
        ["boot", "ports", "webcam", "dark", "slides", "fonts", "terminal"])
    assert list(opened.top.tabs) == tab_keys
    assert ("close-request", opened.on_close, ()) in opened.handlers
    assert [step for step in JOURNAL if step in INIT_STEPS] == INIT_STEPS[:-1] + [INIT_STEPS[-1]] * len(threads)
    assert threads == [opened.reader.read_state, opened.reader.read_webcam, opened.reader.read_network,
                       opened.reader.read_boot]
    assert (opened.before, opened.last_tab, opened.trail) == ("home", "home", [])
    assert opened.reader.t is opened.t


def test_the_guide_gets_the_tab_names_and_the_real_program_starter(panel, monkeypatch, commands):
    made = []
    opened = opened_window(panel, monkeypatch, commands, guide_made=made)
    ((made_window, names, start),) = made
    assert made_window is opened
    assert names == sys.modules["evenkeel_os_window_tools"].page_names()
    assert start is panel.spawn


def test_the_webcam_card_on_apps_follows_the_webcam_pages_switch(panel, monkeypatch, commands):
    opened = opened_window(panel, monkeypatch, commands)
    assert opened.webcam.card is not None
    bound = opened.webcam.switch.told("bind_property")
    assert [(name, other) for name, _switch, other, _flags in bound] == [("active", "active"),
                                                                         ("sensitive", "sensitive")]


def test_the_top_bar_holds_the_pages_and_the_window_shows_it(panel, monkeypatch, commands):
    opened = opened_window(panel, monkeypatch, commands)
    (view,), = opened.toasts.told("set_child")
    assert view.kwargs["content"] is opened.stack
    assert opened.told("set_content") == [(opened.toasts,)]


def test_refresh_reads_each_part_of_the_state_in_a_thread_of_its_own(panel, monkeypatch):
    started = []
    shown = window(panel, reader=types.SimpleNamespace(readers=lambda: ["state", "network"]))
    monkeypatch.setattr(panel, "threading", types.SimpleNamespace(Thread=lambda target, daemon: types.SimpleNamespace(
        start=lambda: started.append((target, daemon)))))
    assert shown.refresh() is False
    assert started == [("state", True), ("network", True)]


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


def test_every_show_me_in_the_guide_that_opens_a_page_names_a_tab_or_a_page_inside_one(panel):
    pages = {show.split(":", 1)[1] for _key, _title, _icon, _about, articles in guide.TOPICS
             for _heading, steps in articles for _text, show in steps if show.startswith("page:")}
    assert pages <= set(sys.modules["evenkeel_os_window_tools"].page_names()) | set(panel.panel_words.DETAIL_TAB)
    assert {"boot", "ports"} <= pages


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
    shown = window(panel, open_tab=calls.append, present=lambda: None, go=lambda page: calls.append(f"go {page}"))
    shown.top = top_of(shown, ("home", "look"))
    shown.show("look")
    for page in ("nowhere", "guides", f"guide-{guide.WELCOME}"):
        shown.show(page)
    assert calls == ["look", "home", "home", "home"]
    assert shown.top.tabs["look"].told("grab_focus") == [()]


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


def test_the_first_command_line_makes_the_window_with_its_style(panel, monkeypatch):
    app = Widget()
    app.get_active_window = lambda: None
    monkeypatch.setattr(panel.Adw, "Application", lambda **_kwargs: app)
    made = []
    monkeypatch.setattr(panel, "Window", lambda a, tools_module: made.append((a, tools_module)) or
                        types.SimpleNamespace(show=made.append))
    added = []
    monkeypatch.setattr(panel.Gtk.StyleContext, "add_provider_for_display", lambda *args: added.append(args))
    tools_module = types.SimpleNamespace()
    panel.open_window(tools_module, "look")
    [(_name, handler, _rest)] = app.handlers
    handler(app, types.SimpleNamespace(get_arguments=lambda: ["wheelhouse"]))
    assert made == [(app, tools_module), "look"]
    assert len(added) == 1


def test_a_toast_shows_for_six_seconds_as_plain_text(panel):
    shown = window(panel, toasts=Widget())
    shown.toast("Saved <b>")
    ((toast,),) = shown.toasts.told("add_toast")
    assert toast.kwargs == {"title": "Saved <b>", "timeout": 6, "use_markup": False}


@pytest.mark.parametrize("ok", [True, False])
def test_a_program_started_answers_whether_it_started_and_reports_how_it_ended(panel, monkeypatch, ok):
    launcher = Widget()
    proc = Widget()
    if not ok:
        def refused(_argv):
            raise panel.GLib.Error
        launcher.spawnv = refused
    else:
        launcher.spawnv = lambda argv: proc
    monkeypatch.setattr(panel.Gio.SubprocessLauncher, "new", lambda _flags: launcher)
    ended = []
    assert panel.spawn(["prog"], ended.append, "/run/socket") is ok
    assert launcher.told("setenv") == [("EVENKEEL_OS_PANEL", "/run/socket", True)]
    if ok:
        ((_none, finished),) = proc.told("wait_async")
        for waited, rc in ((True, 0), (False, 1)):
            done = types.SimpleNamespace(wait_finish=lambda _r, w=waited: w, get_exit_status=lambda: 0)
            finished(done, "result")
            assert ended[-1] == rc


def test_a_program_started_with_nothing_to_wait_for_and_no_panel_is_just_started(panel, monkeypatch):
    launcher = Widget()
    proc = Widget()
    launcher.spawnv = lambda argv: proc
    monkeypatch.setattr(panel.Gio.SubprocessLauncher, "new", lambda _flags: launcher)
    assert panel.spawn(["prog"]) is True
    assert (launcher.told("setenv"), proc.told("wait_async")) == ([], [])


# One tool at a time, its windows on the tool page

def running(panel, current=None, asked=(), here="home"):
    """A window for running tools: its dialogs, stack and top bar note what they are told."""
    calls = []
    shown, _calls = tabbed(panel, current=current, current_argv=["argv"] if current else None, trail=[],
                           dialogs=Widget())
    shown.dialogs.path = "/run/socket"
    shown.dialogs.open = [types.SimpleNamespace(req={"title": title}) for title in asked]
    shown.stack.get_visible_child_name = lambda: here
    shown.toast = recorder(calls, "toast")
    shown.refresh = recorder(calls, "refresh")
    shown.calls = calls
    del shown.show_waiting
    return shown


@pytest.mark.parametrize(("current", "asked", "busy"), [
    ("Free up disk space", (), "Free up disk space"), (None, ("First", "Install VPN"), "Install VPN"),
    (None, ("",), "A tool"), (None, (), None)])
def test_the_tool_open_is_the_one_started_here_or_one_still_asking(panel, current, asked, busy):
    assert running(panel, current, asked).busy() == busy


def test_a_tool_runs_with_its_windows_on_the_tool_page_and_ends_back_where_it_was(panel, monkeypatch):
    shown = running(panel)
    started = []
    monkeypatch.setattr(panel, "spawn", lambda argv, done, socket: started.append((argv, done, socket)) or True)
    ended = []
    shown.run_tool("Free up disk space", [TOOLS, "free-space"], ended.append)
    ((argv, done, socket),) = started
    assert (argv, socket) == ([TOOLS, "free-space"], "/run/socket")
    assert (shown.current, shown.current_argv) == ("Free up disk space", [TOOLS, "free-space"])
    assert shown.dialogs.told("show") == [("Free up disk space",)]
    assert shown.stack.told("set_visible_child_name") == [("tool",)]
    assert (shown.before, shown.top.back.told("set_visible"), shown.top.waiting.told("set_revealed")) == (
        "home", [(True,)], [(False,)])
    shown.stack.get_visible_child_name = lambda: "tool"
    done(0)
    assert (shown.current, shown.current_argv) == (None, None)
    assert ended == [0]
    assert shown.stack.told("set_visible_child_name")[-1] == ("home",)
    assert shown.calls[-1] == ("refresh", (), {})


def test_a_tool_that_does_not_start_says_so_and_nothing_is_running(panel, monkeypatch):
    shown = running(panel)
    monkeypatch.setattr(panel, "spawn", lambda *_args: False)
    shown.run_tool("Free up disk space", [TOOLS, "free-space"])
    assert shown.calls == [("toast", ("Free up disk space didn't start.",), {})]
    assert shown.current is None


@pytest.mark.parametrize(("argv", "toasts"), [
    (["other"], [("toast", ("Updates is still open. Finish it first.",), {})]), (["argv"], [])])
def test_a_second_tool_waits_and_the_open_one_is_shown(panel, monkeypatch, argv, toasts):
    shown = running(panel, current="Updates")
    monkeypatch.setattr(panel, "spawn", lambda *_args: pytest.fail("started a second tool"))
    shown.run_tool("Other", argv)
    assert shown.calls == toasts
    assert shown.dialogs.told("show") == [("Updates",)]


def test_a_tool_ended_without_after_still_refreshes(panel):
    shown = running(panel, current="Updates", here="help")
    shown.tool_done(0, None)
    assert shown.calls == [("refresh", (), {})]
    assert shown.top.waiting.told("set_revealed") == [(False,)]


def test_a_question_from_a_tool_shows_the_tool_page(panel):
    shown = running(panel, asked=("Install VPN",), here="help")
    shown.on_dialogs()
    assert shown.stack.told("set_visible_child_name") == [("tool",)]
    assert shown.before == "help"


def test_on_another_page_a_bar_says_the_tool_is_waiting_or_working(panel):
    asking = running(panel, current="Updates", asked=("Install VPN",), here="help")
    asking.show_waiting()
    assert asking.top.waiting.told("set_title") == [("Updates is waiting for an answer.",)]
    assert asking.top.waiting.told("set_revealed") == [(True,)]
    working = running(panel, current="Updates", here="help")
    working.on_dialogs()
    assert working.top.waiting.told("set_title") == [("Updates is still working.",)]
    idle = running(panel)
    idle.show_waiting()
    assert (idle.top.waiting.told("set_title"), idle.top.waiting.told("set_revealed")) == ([], [(False,)])


def test_the_tool_page_left_open_while_a_tool_works_stays_shown(panel):
    shown = running(panel, current="Updates", here="tool")
    shown.on_dialogs()
    assert shown.stack.told("set_visible_child_name") == []


@pytest.mark.parametrize(("current", "kept_open"), [("Updates", True), (None, False)])
def test_closing_waits_for_an_open_tool_and_otherwise_closes_its_windows(panel, current, kept_open):
    shown = running(panel, current=current)
    assert shown.on_close(shown) is kept_open
    if kept_open:
        assert shown.calls == [("toast", ("Updates is still open. Close Wheelhouse once it's done.",), {})]
        assert shown.dialogs.told("close") == []
    else:
        assert shown.dialogs.told("close") == [()]


def test_wheelhouse_tests_load_programs_from_the_repository_not_the_installed_system(panel):
    loaded = sys.modules["evenkeel_os_packages.reading"]
    assert loaded.load_program.__name__ == "repo_program"
