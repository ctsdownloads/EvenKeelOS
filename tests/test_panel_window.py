import sys
import types

import evenkeel_os_guide as guide
import evenkeel_os_network as net
import evenkeel_os_ui
import pytest
from package_fakes import recorder
from panel_fakes import JOURNAL, SubprocessFlags, ToolkitError, Widget, install_toolkit, network

REFRESH_AFTER = 4
TWO_TOOLS = 2
LAYOUT = "/usr/bin/evenkeel-os-layout"
TOOLS = "/usr/bin/evenkeel-os-tools"
FAILED = 1


@pytest.fixture
def panel(monkeypatch):
    """The Wheelhouse window's module, loaded on a toolkit that notes every call; its own modules are not kept."""
    before = set(sys.modules)
    install_toolkit(monkeypatch)
    yield evenkeel_os_ui.load_program("build_files/evenkeel_os_panel.py", "panel")
    for name in set(sys.modules) - before:
        del sys.modules[name]


def window(panel, **attributes):
    """A Wheelhouse window made without opening anything, with only the attributes the test gives it."""
    made = object.__new__(panel.Window)
    made.__dict__.update(attributes)
    return made


def tool(panel, action, title="Odd tool"):
    return panel.Tool("overview", "Group", title, "About it", "icon-name", action)


def test_a_tool_has_no_command_or_keywords_unless_given(panel):
    row = tool(panel, [TOOLS, "setup"])
    assert (row.page, row.group, row.title, row.about, row.icon, row.action) == (
        "overview", "Group", "Odd tool", "About it", "icon-name", [TOOLS, "setup"])
    assert (row.command, row.keywords) == ("", "")


def test_a_tool_matches_words_in_its_title_about_command_and_keywords_only(panel):
    row = panel.Tool("p", "Hidden group", "Free space", "Remove things", "i", ["x"], "evenkeel-os-tools free-space",
                     "clean")
    assert [row.matches([word]) for word in ("free", "things", "evenkeel-os-tools", "clean")] == [True] * 4
    assert row.matches(["free", "clean"])
    assert not row.matches(["free", "nothing"])
    assert not row.matches(["hidden"])


def test_two_tools_with_the_same_words_are_still_two_tools(panel):
    assert tool(panel, ["x"]) != tool(panel, ["x"])
    assert len({tool(panel, ["x"]), tool(panel, ["x"])}) == TWO_TOOLS


def activations(panel, monkeypatch, action, spawned=True):
    """The calls the window makes when a tool with this action is picked."""
    calls = []
    shown = window(panel)
    for name in ("pick_windows_file", "zoom_choice", "show", "open_guide", "go", "remove_codecs", "run_tool",
                 "toast"):
        setattr(shown, name, recorder(calls, name))
    monkeypatch.setattr(panel, "spawn", lambda argv: calls.append(("spawn", (argv,), {})) or spawned)
    shown.activate_tool(tool(panel, action, "Odd tool"))
    return calls


@pytest.mark.parametrize(("action", "expected"), [
    ("windows", [("pick_windows_file", (), {})]), ("zoom", [("zoom_choice", (), {})]),
    ("layout", [("show", ("yours",), {})]), ("yours", [("show", ("yours",), {})]),
    ("network", [("show", ("network",), {})]), ("sharing", [("show", ("sharing",), {})]),
    ("bootopts", [("show", ("disk",), {})]), ("guide", [("open_guide", (), {})]),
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


def page_of(panel, monkeypatch, key):
    """What a page holds, in order: a leaf section's name, or a group's title with its rows' titles."""
    shown = window(panel, tools=panel.tool_list())
    made = []

    def leaf(name):
        def build(*args):
            made.append(name)
            marker = Widget(leaf=name)
            if args:        # a section that is given the page adds itself to it
                args[0].add(marker)
            return marker
        return build
    for name in ("overview_banner", "drop_zone", "disk_space", "layout_picker", "network_page", "sharing_page",
                 "boot_section", "terminal_list", "webcam_section"):
        setattr(shown, name, leaf(name))
    shown.row = lambda row_tool: Widget(row=row_tool.title)
    monkeypatch.setattr(panel, "yours", types.SimpleNamespace(
        Yours=lambda _window: types.SimpleNamespace(groups=lambda: [Widget(leaf="yours group")])))
    page = shown.page(key)
    held = []
    for (item,) in page.told("add"):
        if "leaf" in item.kwargs:
            held.append(item.kwargs["leaf"])
        else:
            rows = [row.kwargs.get("row") or row.kwargs["title"] for (row,) in item.told("add")]
            held.append((item.kwargs["title"], rows))
    return held, made


def test_the_overview_page_starts_with_its_banner_then_the_tool_groups(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "overview")
    assert held == ["overview_banner",
                    ("Quick fixes", ["Undo the last update", "Free up disk space", "Save problem details"]),
                    ("Getting started", ["Setup checklist"])]
    assert made == ["overview_banner"]


def test_the_apps_page_starts_with_the_drop_zone_and_ends_with_webcam_control(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "apps")
    assert held[0] == "drop_zone"
    assert held[1] == ("Get apps", ["Get apps"])
    assert held[-2][0] == "More ways to get apps"
    assert "Webcam Control" not in held[-2][1]      # a section, not a row
    assert held[-1] == "webcam_section"
    assert made == ["drop_zone", "webcam_section"]


def test_the_disk_page_has_its_bar_first_and_the_boot_section_last(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "disk")
    assert held == ["disk_space", ("Disk space", ["Free up disk space"]),
                    ("Starting the computer", ["Unlock disk automatically", "Restart into BIOS settings"]),
                    "boot_section"]
    assert made == ["disk_space", "boot_section"]


def test_the_yours_page_is_its_layout_picker_then_the_groups_of_its_own_module(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "yours")
    assert held == ["layout_picker", ("Colors and wallpaper", ["Accent color and wallpaper"]), "yours group"]
    assert made == ["layout_picker"]


@pytest.mark.parametrize("key", ["network", "sharing"])
def test_the_network_and_sharing_pages_are_their_own_sections_with_no_tool_rows(panel, monkeypatch, key):
    held, made = page_of(panel, monkeypatch, key)
    assert held == [f"{key}_page"]
    assert made == [f"{key}_page"]


def test_the_updates_page_ends_with_the_group_about_apps_from_their_own_sources(panel, monkeypatch):
    held, _made = page_of(panel, monkeypatch, "updates")
    assert held[0] == ("Updating", ["System Update", "Automatic updates", "Update firmware"])
    assert [title for title, _rows in held] == ["Updating", "Apps from their own download sources"]


def test_the_safety_nets_page_holds_undo_and_the_two_tests(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "safety")
    assert held == [("If something went wrong", ["Undo the last update"]),
                    ("Check that it can't break", ["Test automatic rollback", "Test warning messages"])]
    assert made == []


def test_each_page_is_in_exactly_one_sidebar_section(panel):
    in_sections = [key for _name, _about, _icon, keys in panel.SECTIONS for key in keys]
    assert in_sections == [key for key, _name, _icon in panel.PAGES]


def test_a_section_heading_shows_its_icon_name_and_line_and_cannot_be_picked(panel):
    row = panel.Window.section_heading("Anchor", "Undo an update and test the safety nets",
                                       "evenkeel-os-anchor-symbolic")
    assert row.kwargs["selectable"] is False
    assert row.kwargs["activatable"] is False
    assert row.kwargs["focusable"] is False
    box = row.kwargs["child"]
    top, line = (args[0] for args in box.told("append"))
    assert line.kwargs["label"] == "Undo an update and test the safety nets"
    assert line.kwargs["wrap"] is True
    image, name = (args[0] for args in top.told("append"))
    assert image.args == ("evenkeel-os-anchor-symbolic",)
    assert name.kwargs["label"] == "Anchor" and name.kwargs["wrap"] is True


@pytest.mark.parametrize(("asked", "picked"), [("safety", "safety"), ("updates", "updates"), ("nowhere", "overview")])
def test_opening_on_a_page_picks_its_row_by_name_whatever_headings_come_before_it(panel, asked, picked):
    rows = {key: Widget(key=key) for key in ("overview", "updates", "safety")}
    shown = window(panel, page_rows=rows, sidebar=Widget())
    shown.present = lambda: None
    shown.sidebar.get_selected_row = lambda: rows[picked]
    shown.show(asked)
    assert shown.sidebar.told("select_row") == [(rows[picked],)]
    assert rows[picked].told("grab_focus") == [()]


def test_the_help_page_ends_with_the_terminal_list_and_has_a_row_for_each_guide_topic(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "help")
    assert held[-1] == "terminal_list"
    assert made == ["terminal_list"]
    assert [title for title in guide_rows(held)][:len(guide.TOPICS)] == [topic[1] for topic in guide.TOPICS]


def guide_rows(held):
    return [row for item in held if isinstance(item, tuple) and item[0] == "How to do things" for row in item[1]
            if row != "EvenKeelOS guide"]


def test_a_page_that_is_not_one_of_the_pages_holds_nothing(panel, monkeypatch):
    held, made = page_of(panel, monkeypatch, "search")
    assert (held, made) == ([], [])


def show_network(panel, nets, default, services=None, let_in=None):
    """A window showing the network state; returns it with the rows it had before."""
    old_rows = [Widget(), Widget()]
    labels = {name: Widget() for name in ("net_title", "net_sub", "net_banner", "net_fix", "net_list", "let_in")}
    shown = window(panel, net_rows=old_rows, net_switches={"ssh": Widget(), "ipp": Widget()}, **labels)
    shown.on_place = lambda *_args: None
    shown.save_place = recorder(calls := [], "save_place")
    shown.calls = calls
    shown.show_network(nets, default, services, let_in)
    return shown, old_rows


def test_a_connected_home_network_is_shown_with_its_words_colour_and_row(panel):
    cafe = network("Cafe", zone=net.HOME)
    shown, old_rows = show_network(panel, [cafe], net.PUBLIC, let_in=["entry"])
    assert shown.net_title.told("set_label") == [("Cafe is your home network",)]
    assert shown.net_sub.told("set_label") == [(
        "Phones, file sharing and apps you run can reach this computer. System services stay closed unless switched "
        "on below.",)]
    assert shown.net_banner.told("remove_css_class") == [("ek-warn",), ("ek-home",), ("ek-public",)]
    assert shown.net_banner.told("add_css_class") == [("ek-home",)]
    assert shown.net_fix.told("set_visible") == [(False,)]
    assert shown.net_list.told("remove") == [(row,) for row in old_rows]
    assert shown.let_in.told("show") == [(["entry"], net.HOME)]
    assert shown.net_updating is False


def test_a_default_that_is_not_public_warns_and_shows_the_fix_button(panel):
    shown, _old = show_network(panel, [network(zone=net.HOME)], net.HOME)
    assert shown.net_banner.told("add_css_class") == [("ek-home",), ("ek-warn",)]
    assert shown.net_fix.told("set_visible") == [(True,)]
    assert shown.net_sub.told("set_label") == [(
        "New networks on this computer aren't a Public place yet. Fix sets that.",)]


def test_a_firewall_that_does_not_answer_is_said_and_has_no_fix_button(panel):
    shown, _old = show_network(panel, [], None)
    assert shown.net_title.told("set_label") == [("The firewall isn't answering",)]
    assert shown.net_fix.told("set_visible") == [(False,)]
    assert shown.net_banner.told("add_css_class") == [("ek-warn",)]
    assert shown.let_in.told("show") == [(None, None)]


def test_no_saved_network_gives_a_row_that_says_so(panel):
    shown, _old = show_network(panel, [], net.PUBLIC)
    (row,) = shown.net_rows
    assert row.kwargs == {"title": "No saved networks yet"}
    assert shown.net_list.told("add") == [(row,)]


def test_a_password_network_gets_a_drop_down_with_its_place_picked(panel):
    wired = network("Cable", kind=net.WIRED, device="eth0", zone=net.WORK)
    shown, _old = show_network(panel, [wired], net.PUBLIC)
    (row,) = shown.net_rows
    assert row.kwargs["title"] == "Cable"
    assert row.kwargs["subtitle"] == "Wired, connected now. Applies to every cable you plug in, not only this one"
    assert row.kwargs["model"].args == (["Home", "Work", "Public place"],)
    assert row.told("set_selected") == [(1,)]
    assert row.handlers == [("notify::selected", shown.on_place, (wired,))]


def test_a_zone_that_is_no_place_gets_its_own_entry_picked_last(panel):
    shown, _old = show_network(panel, [network(zone="trusted")], net.PUBLIC)
    (row,) = shown.net_rows
    assert row.kwargs["model"].args == (["Home", "Work", "Public place", "Other (trusted)"],)
    assert row.told("set_selected") == [(len(net.PLACES),)]


def test_open_wifi_in_a_public_place_has_a_label_and_no_button(panel):
    open_wifi = network("Open", secured=False, zone="")
    shown, _old = show_network(panel, [open_wifi], net.PUBLIC)
    (row,) = shown.net_rows
    assert row.kwargs == {"title": "Open", "use_markup": False,
                          "subtitle": "Wi-Fi, connected now. Open Wi-Fi is always a Public place."}
    (label,) = [args[0] for args in row.told("add_suffix")]
    assert label.kwargs["label"] == "Public place"


def test_open_wifi_set_to_another_place_has_a_button_that_makes_it_public(panel):
    open_wifi = network("Open", secured=False, zone=net.HOME)
    shown, _old = show_network(panel, [open_wifi], net.PUBLIC)
    (row,) = shown.net_rows
    assert row.kwargs["subtitle"] == (
        "Wi-Fi, connected now. Open Wi-Fi, but set to Home. Anyone can make a network with its name.")
    (button,) = [args[0] for args in row.told("add_suffix")]
    assert button.kwargs["label"] == "Make it a Public place"
    (_signal, handler, _extra) = button.handlers[0]
    handler(button)
    assert shown.calls == [("save_place", (open_wifi, net.PUBLIC), {})]


@pytest.mark.parametrize(("services", "sensitive", "ssh_on", "ipp_on"), [
    (None, False, False, False), (set(), True, False, False), ({"ssh"}, True, True, False),
    ({"ssh", "ipp"}, True, True, True)])
def test_the_firewall_switches_follow_the_services_that_run(panel, services, sensitive, ssh_on, ipp_on):
    shown, _old = show_network(panel, [], net.PUBLIC, services)
    assert [(name, row.told("set_sensitive"), row.told("set_active")) for name, row in shown.net_switches.items()] == [
        ("ssh", [(sensitive,)], [(ssh_on,)]), ("ipp", [(sensitive,)], [(ipp_on,)])]


class Program:
    """Gio.Subprocess: starting one is noted, and how it ends is what the test set."""

    def __init__(self, out="", exited=True, rc=0, finish_error=False, start_error=False):
        self.out, self.exited, self.rc, self.finish_error, self.start_error = out, exited, rc, finish_error, start_error
        self.started, self.text, self.callback = [], None, None

    def new(self, argv, flags):
        self.started.append((argv, flags))
        if self.start_error:
            raise ToolkitError
        return self

    def communicate_utf8_async(self, text, _cancel, callback):
        self.text, self.callback = text, callback

    def communicate_utf8_finish(self, _result):
        if self.finish_error:
            raise ToolkitError
        return True, self.out, ""

    def get_if_exited(self):
        return self.exited

    def get_exit_status(self):
        return self.rc

    def finish(self):
        self.callback(self, "result")


def reply_window(panel, monkeypatch, program):
    """A window whose program starts are noted in program, and whose toasts, refreshes and callbacks are noted."""
    calls = []
    monkeypatch.setattr(panel.Gio, "Subprocess", types.SimpleNamespace(new=program.new))
    monkeypatch.setattr(panel.GLib, "timeout_add_seconds", lambda *args: calls.append(("timeout", args, {})))
    shown = window(panel)
    shown.toast = recorder(calls, "toast")
    shown.refresh = recorder(calls, "refresh")
    shown.calls = calls
    return shown


STARTED_FLAGS = SubprocessFlags.STDOUT_PIPE | SubprocessFlags.STDERR_SILENCE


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


def switched(panel, monkeypatch, program, on):
    """The SSH switch on the Network safety page, turned on or off, with the helper answering as program does."""
    shown = reply_window(panel, monkeypatch, program)
    shown.net_updating = False
    row = Widget()
    row.get_active = lambda: on
    row.get_title = lambda: "SSH"
    shown.on_net_switch(row, None, "ssh")
    program.finish()
    return shown


@pytest.mark.parametrize(("on", "args", "done"), [(True, ["firewall", "ssh", "on"], "SSH: on."),
                                                  (False, ["firewall", "ssh", "off"], "SSH: off.")])
def test_a_firewall_switch_asks_the_helper_and_says_when_it_worked(panel, monkeypatch, on, args, done):
    program = Program()
    shown = switched(panel, monkeypatch, program, on)
    assert program.started == [(panel.ADMIN + args, STARTED_FLAGS)]
    assert shown.calls[0] == ("toast", (done,), {})


def test_a_firewall_switch_that_fails_shows_the_helpers_reason(panel, monkeypatch):
    shown = switched(panel, monkeypatch, Program(out="The firewall didn't reload.\n", rc=1), on=True)
    assert shown.calls[0] == ("toast", ("The firewall didn't reload.",), {})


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

PSR = ("i915.enable_psr=0",)
ABM = "amdgpu.abmlevel=0"


def boot_window(panel, monkeypatch, added=()):
    """The Disk page's Boot options section, made on the noting toolkit, with Wheelhouse having added `added`."""
    monkeypatch.setattr(panel.bootopts, "added", lambda: list(added))
    shown = window(panel)
    shown.boot_section(Widget())
    shown.calls = []
    shown.toast = recorder(shown.calls, "toast")
    shown.helper_reply = recorder(shown.calls, "helper_reply")
    return shown


def switch_for(shown, settings):
    return next(row for row, s, _about in shown.boot_switches if s == settings)


def flip(shown, settings, on):
    shown.on_boot_switch(types.SimpleNamespace(get_active=lambda: on), None, settings)


def test_the_section_starts_checking_with_every_switch_greyed_out_and_nothing_to_apply(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    assert shown.boot_status.kwargs == {"title": "Checking…"}
    assert shown.boot_pending.kwargs["visible"] is False
    assert [b.kwargs["label"] for (b,) in shown.boot_pending.told("add_suffix")] == ["Cancel", "Apply"]
    assert len(shown.boot_switches) == len(panel.bootopts.COMMON)
    assert all(row.kwargs["sensitive"] is False for row, _s, _a in shown.boot_switches)
    assert shown.boot_spinner.kwargs == {"visible": False}


def test_what_is_read_sets_the_switches_and_says_what_is_in_use_and_what_is_next(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet", *PSR], ["quiet"])
    row = switch_for(shown, PSR)
    assert row.told("set_active")[-1] == (True,)
    assert row.told("set_subtitle")[-1][0].startswith("On after you restart. Turns off Panel Self Refresh.")
    assert shown.boot_status.told("set_title")[-1] == ("Done. Your change starts when you restart.",)
    assert shown.boot_button.told("set_visible")[-1] == (True,)
    assert shown.boot_pending.told("set_visible")[-1] == (False,)
    assert shown.calls == []


def test_flipping_a_switch_only_picks_it_until_apply(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    assert shown.boot_want == list(PSR)
    assert shown.boot_pending.told("set_visible")[-1] == (True,)
    assert shown.calls == []        # nothing saved, no password asked
    shown.show_boot(["quiet"], ["quiet"])       # a refresh keeps what's picked
    assert shown.boot_want == list(PSR)
    flip(shown, PSR, False)         # back as it was: nothing to apply
    assert shown.boot_pending.told("set_visible")[-1] == (False,)


def test_cancel_puts_back_what_is_saved(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_cancel()
    assert shown.boot_want == []
    assert shown.boot_pending.told("set_visible")[-1] == (False,)


def test_apply_saves_what_is_picked_and_shows_it_saving_with_nothing_else_to_click(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    ((name, (argv, done), kwargs),) = shown.calls
    assert (name, argv, done) == ("helper_reply", panel.BOOT_OPTIONS + ["set", *PSR], None)    # it says how it went
    assert kwargs == {"after_any": shown.boot_done}
    assert shown.boot_status.told("set_title")[-1] == ("Saving your change. This takes about a minute.",)
    assert shown.boot_status.told("set_subtitle")[-1] == ("Don't restart until it says it's done.",)
    assert shown.boot_spinner.told("set_visible")[-1] == (True,)
    assert shown.boot_button.told("set_visible")[-1] == (False,)
    assert switch_for(shown, PSR).told("set_sensitive")[-1] == (False,)
    assert shown.boot_pending.told("set_visible")[-1] == (False,)
    titles = len(shown.boot_status.told("set_title"))
    shown.show_boot(["quiet"], ["quiet"])       # a refresh while saving leaves the progress up
    assert len(shown.boot_status.told("set_title")) == titles


def test_when_saving_ends_well_it_says_done_and_offers_the_restart(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    shown.last_reply = (0, "Done. Your change starts when you restart.")
    shown.boot_done()
    shown.show_boot(["quiet", *PSR], ["quiet"])
    assert (shown.boot_busy, shown.boot_dirty, shown.boot_failed) == (False, False, "")
    assert shown.boot_status.told("set_title")[-1] == ("Done. Your change starts when you restart.",)
    assert shown.boot_button.told("set_visible")[-1] == (True,)
    assert shown.boot_spinner.told("set_visible")[-1] == (False,)


def test_when_saving_fails_it_says_why_until_the_next_pick(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    shown.last_reply = (1, "The boot options didn't change: busy")
    shown.boot_done()
    shown.show_boot(["quiet"], ["quiet"])
    assert shown.boot_status.told("set_title")[-1] == ("It didn't work",)
    assert shown.boot_status.told("set_subtitle")[-1] == (
        "The boot options didn't change: busy The switches show what the next start uses.",)
    assert shown.boot_want == []
    flip(shown, PSR, True)
    assert shown.boot_failed == ""


SG, ABM_FIX = ("amdgpu.sg_display=0",), ("amdgpu.abmlevel=0",)


def test_flipping_a_switch_off_and_on_again_leaves_nothing_to_apply(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet", *SG, *ABM_FIX], ["quiet", *SG, *ABM_FIX])
    flip(shown, SG, False)
    flip(shown, SG, True)       # now listed after the other one: the order doesn't count
    assert shown.boot_pending.told("set_visible")[-1] == (False,)


def saving_window(panel, monkeypatch, program):
    """The section with its real helper_reply, a change picked and Apply clicked; program is the helper."""
    shown = boot_window(panel, monkeypatch)
    monkeypatch.setattr(panel.Gio, "Subprocess", types.SimpleNamespace(new=program.new))
    monkeypatch.setattr(panel.GLib, "timeout_add_seconds", lambda *args: None)
    del shown.helper_reply
    shown.refresh = lambda: None
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    return shown


@pytest.mark.parametrize("said", ["Done. Your change starts when you restart.",
                                  "Saved. The computer already uses these settings, so no restart is needed."])
def test_the_helper_says_how_saving_went_and_the_row_checks_again_before_saying_more(panel, monkeypatch, said):
    program = Program(out=f"{said}\n")
    shown = saving_window(panel, monkeypatch, program)
    program.finish()
    assert shown.calls == [("toast", (said,), {})]
    assert (shown.boot_busy, shown.boot_dirty, shown.boot_failed) == (False, False, "")
    assert shown.boot_status.told("set_title")[-1] == ("Checking…",)
    assert shown.boot_spinner.told("set_visible")[-1] == (False,)


@pytest.mark.parametrize("rc", [126, 127])
def test_a_password_not_given_keeps_the_picks_to_apply_again_and_is_no_failure(panel, monkeypatch, rc):
    program = Program(rc=rc)
    shown = saving_window(panel, monkeypatch, program)
    program.finish()
    assert (shown.boot_dirty, shown.boot_failed, shown.boot_want) == (True, "", list(PSR))
    shown.show_boot(["quiet"], ["quiet"])
    assert shown.boot_pending.told("set_visible")[-1] == (True,)
    assert shown.boot_status.told("set_title")[-1] == ("No boot options added",)


def test_a_failure_shows_until_the_next_start_changes_or_cancel(panel, monkeypatch):
    program = Program(rc=1, out="The boot options didn't change: busy\n")
    shown = saving_window(panel, monkeypatch, program)
    program.finish()
    shown.show_boot(["quiet"], ["quiet"])
    assert shown.boot_status.told("set_title")[-1] == ("It didn't work",)
    shown.show_boot(["quiet", *PSR], ["quiet"])
    assert shown.boot_failed == ""
    shown.boot_failed = "still"
    shown.on_boot_cancel()
    assert shown.boot_failed == ""


def test_a_typed_setting_the_computer_already_starts_with_is_not_picked(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet", "rhgb"], ["quiet", "rhgb"])
    shown.on_boot_add(typed("rhgb"))
    assert shown.calls == [("toast", ("The computer already starts with rhgb.",), {})]
    assert shown.boot_want == []


def test_restart_now_restarts_the_way_the_top_bar_does(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    restarted = []
    monkeypatch.setattr(panel, "restart_now", lambda: restarted.append(True))
    shown.on_boot_button(None)
    assert restarted == [True]


def typed(text):
    entry = Widget()
    entry.get_text = lambda: text
    return entry


def test_a_typed_setting_is_picked_like_a_switch_and_its_trash_button_unpicks_it(panel, monkeypatch):
    own = "nvidia_drm.fbdev=1"
    trash = []
    monkeypatch.setattr(panel, "icon_button", lambda *args, **kwargs: trash.append((args, kwargs)) or Widget())
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    entry = typed(own)
    shown.on_boot_add(entry)
    assert shown.boot_want == [own]
    assert entry.told("set_text") == [("",)]
    (row,) = shown.boot_rows
    assert row.kwargs["title"] == own
    (icon, _tip, label, take_out), kwargs = trash[-1]
    assert (icon, label, kwargs) == ("user-trash-symbolic", f"Take out {own}", {"sensitive": True})
    take_out()
    assert shown.boot_want == []
    assert shown.boot_rows == []
    assert shown.calls == []


@pytest.mark.parametrize(("text", "said"), [("", "Type a setting first."),
                                            ("init=/bin/sh", "init runs a program with full control while the "
                                                             "computer starts, so it can't be added here.")])
def test_a_typed_setting_that_cannot_be_added_says_why(panel, monkeypatch, text, said):
    shown = boot_window(panel, monkeypatch)
    shown.on_boot_add(typed(text))
    assert shown.calls == [("toast", (said,), {})]


def test_typing_while_saving_does_nothing(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.boot_busy = True
    shown.on_boot_add(typed(ABM))
    assert (shown.calls, shown.boot_want) == ([], [])


@pytest.mark.parametrize(("answer", "picked"), [("add", ["nomodeset"]), ("cancel", [])])
def test_a_risky_setting_is_picked_only_after_add_anyway(panel, monkeypatch, answer, picked):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    dialogs = []
    monkeypatch.setattr(panel.Adw, "AlertDialog", lambda **kwargs: dialogs.append(Widget(**kwargs)) or dialogs[-1])
    shown.on_boot_add(typed("nomodeset"))
    (dialog,) = dialogs
    assert dialog.kwargs["heading"] == "This setting is risky"
    _signal, answered, _extra = dialog.handlers[0]
    answered(dialog, answer)
    assert shown.boot_want == picked


INIT_STEPS = [("new", "Stack"), ("new", "Banner"), ("new", "SearchEntry"), ("new", "NavigationSplitView"),
              ("call", "add_breakpoint"), ("call", "connect:close-request"), ("call", "refresh")]


def test_the_window_builds_its_pages_sidebar_and_handlers_in_order(panel, monkeypatch, commands):
    commands.answer(LAYOUT, stdout="windows\n")
    threads = []
    monkeypatch.setattr(panel, "Dialogs", Widget)
    monkeypatch.setattr(panel, "threading", types.SimpleNamespace(Thread=lambda target, daemon: threads.append(
        target) or JOURNAL.append(("call", "refresh")) or Widget()))
    monkeypatch.setattr(panel, "yours", types.SimpleNamespace(
        Yours=lambda _window: types.SimpleNamespace(groups=lambda: [Widget()])))
    tools_module = types.SimpleNamespace()
    opened = panel.Window("the app", tools_module)
    assert opened.kwargs == {"application": "the app", "title": "EvenKeelOS Wheelhouse", "default_width": 1040,
                             "default_height": 760}
    assert opened.t is tools_module
    (signal, handler), = opened.text_size.told("connect")
    assert signal == "changed::text-scaling-factor"
    fitted = []
    opened.fit_to_text = lambda: fitted.append(True)
    handler(opened.text_size, "text-scaling-factor")
    assert fitted == [True]
    page_keys = [key for key, _name, _icon in panel.PAGES]
    assert [args[1] for args in opened.stack.told("add_named")] == (
        page_keys + ["search", "tool", "guide"] + [f"guide-{topic[0]}" for topic in guide.TOPICS])
    rows = [row for (row,) in opened.sidebar.told("append")]
    headings = [row for row in rows if row.kwargs.get("selectable") is False]
    assert len(headings) == len(panel.SECTIONS)
    expected = []
    for _name, _about, _icon, keys in panel.SECTIONS:
        expected += ["heading", *keys]
    assert ["heading" if row in headings else row.key for row in rows] == expected
    assert opened.page_rows == {row.key: row for row in rows if row not in headings}
    assert [(signal, handler) for signal, handler, _extra in opened.sidebar.handlers] == [
        ("row-selected", opened.on_page), ("row-activated", opened.on_page)]
    assert ("close-request", opened.on_close, ()) in opened.handlers
    assert opened.search.handlers[0][:2] == ("search-changed", opened.on_search)
    assert [step for step in JOURNAL if step in INIT_STEPS] == INIT_STEPS[:-1] + [INIT_STEPS[-1]] * len(threads)
    assert threads == [opened.read_state, opened.read_webcam, opened.read_network, opened.read_boot]
    assert opened.before == "overview"
    assert opened.trail == []


def test_the_two_sides_are_joined_in_a_split_that_folds_at_a_narrow_width(panel, monkeypatch, commands):
    commands.answer(LAYOUT, stdout="windows\n")
    monkeypatch.setattr(panel, "Dialogs", Widget)
    monkeypatch.setattr(panel, "threading", types.SimpleNamespace(Thread=lambda **_kwargs: Widget()))
    monkeypatch.setattr(panel, "yours", types.SimpleNamespace(
        Yours=lambda _window: types.SimpleNamespace(groups=lambda: [Widget()])))
    opened = panel.Window("the app", types.SimpleNamespace())
    assert type(opened.split).__name__ == "NavigationSplitView"
    assert opened.toasts.told("set_child") == [(opened.split,)]
    assert opened.told("set_content") == [(opened.toasts,)]
    ((breakpoint_,),) = opened.told("add_breakpoint")
    assert breakpoint_.told("add_setter") == [(opened.split, "collapsed", True)]


# Webcam Control's switch, on the Apps page

def webcam_window(panel):
    """The Apps page's Webcam Control section, made on the noting toolkit."""
    shown = window(panel)
    page = Widget()
    shown.webcam_section(page)
    return shown, page


def test_the_webcam_section_is_a_switch_that_starts_greyed_out_with_both_installs_hidden(panel):
    shown, page = webcam_window(panel)
    (group,) = [g for (g,) in page.told("add")]
    assert group.kwargs == {"title": "Meetings in the browser"}
    assert group.told("add") == [(shown.webcam_switch,)]
    assert shown.webcam_switch.kwargs == {"title": "Webcam Control", "sensitive": False, "use_markup": False}
    assert shown.webcam_switch.told("add_suffix") == [(b,) for b in shown.webcam_installs]
    assert [(b.kwargs["label"], b.kwargs["visible"]) for b in shown.webcam_installs] == [
        ("Install Brave", False), ("Install Chrome", False)]
    assert shown.webcam_switch.handlers[0][:2] == ("notify::active", shown.on_webcam_switch)
    assert (shown.webcam_updating, shown.webcam_busy) == (False, False)


def test_each_install_button_runs_its_own_install_inside_the_window(panel):
    shown, _page = webcam_window(panel)
    ran = []
    shown.run_tool = lambda title, argv: ran.append((title, argv))
    for b in shown.webcam_installs:
        _signal, handler, _extra = b.handlers[0]
        handler(b)
    assert ran == [("Webcam Control", [TOOLS, "install-brave"]), ("Webcam Control", [TOOLS, "install-chrome"])]


@pytest.mark.parametrize(("state", "browsers", "brave_shown"), [
    ("on", ["com.brave.Browser"], False), ("off", [], True), ("mixed", ["com.google.Chrome"], False)])
def test_the_switch_shows_what_is_read(panel, state, browsers, brave_shown):
    shown, _page = webcam_window(panel)
    shown.helper_reply = lambda *args, **kwargs: pytest.fail("the helper was asked")
    assert shown.show_webcam(state, browsers) is False
    assert shown.webcam_switch.told("set_sensitive") == [(True,)]
    assert shown.webcam_switch.told("set_active") == [(state == "on",)]
    assert shown.webcam_switch.told("set_subtitle") == [(panel.panel_words.webcam_line(state, browsers),)]
    assert [b.told("set_visible") for b in shown.webcam_installs] == [[(brave_shown,)]] * 2
    assert shown.webcam_updating is False


def flips_when_set(switch):
    """A switch that, like GTK's, tells its handler at once when it's set to the other position."""
    _signal, handler, _extra = switch.handlers[0]
    position = [False]

    def set_active(on):
        if on != position[0]:
            position[0] = on
            handler(types.SimpleNamespace(get_active=lambda: on, set_sensitive=lambda _s: None), None)
    switch.set_active = set_active


def test_setting_the_switch_from_what_was_read_never_asks_the_helper(panel):
    shown, _page = webcam_window(panel)
    asked = []
    shown.helper_reply = lambda *args, **kwargs: asked.append(args)
    flips_when_set(shown.webcam_switch)
    shown.show_webcam("on", ["com.brave.Browser"])
    shown.show_webcam("off", ["com.brave.Browser"])
    assert asked == []
    shown.webcam_switch.set_active(True)        # the person flipping it: the helper is asked
    assert [argv for argv, _done in asked] == [panel.ADMIN + ["webcam-control", "on"]]


def test_while_a_change_waits_for_its_password_what_is_read_is_not_shown(panel):
    shown, _page = webcam_window(panel)
    shown.webcam_busy = True
    assert shown.show_webcam("off", []) is False
    assert shown.webcam_switch.told("set_active") == []


@pytest.mark.parametrize(("active", "argv", "done"), [
    (True, ["webcam-control", "on"], "Webcam Control is on. If Brave or Chrome is open, close it and open it again."),
    (False, ["webcam-control", "off"], "Webcam Control is off. Brave and Chrome take it out by themselves.")])
def test_flipping_the_switch_greys_it_out_and_asks_the_admin_helper_once(panel, active, argv, done):
    shown = window(panel, webcam_updating=False, webcam_busy=False)
    asked = []
    shown.helper_reply = lambda args, text, after_any: asked.append((args, text, after_any))
    row = Widget()
    row.get_active = lambda: active
    shown.on_webcam_switch(row, None)
    ((args, text, finished),) = asked
    assert (args, text) == (panel.ADMIN + argv, done)
    assert row.told("set_sensitive") == [(False,)]
    assert shown.webcam_busy is True
    finished()
    assert shown.webcam_busy is False


def test_the_switch_set_from_what_was_read_asks_nothing(panel):
    shown = window(panel, webcam_updating=True)
    shown.helper_reply = lambda *args, **kwargs: pytest.fail("the helper was asked")
    shown.on_webcam_switch(types.SimpleNamespace(get_active=lambda: True), None)


def test_reading_the_state_happens_off_screen_and_is_shown_after(panel, monkeypatch):
    shown = window(panel)
    later = []
    monkeypatch.setattr(panel.GLib, "idle_add", lambda *args: later.append(args))
    monkeypatch.setattr(panel.webcam, "state", lambda: "mixed")
    monkeypatch.setattr(panel.webcam, "browsers_installed", lambda: ["com.google.Chrome"])
    shown.read_webcam()
    assert later == [(shown.show_webcam, "mixed", ["com.google.Chrome"])]


def test_the_webcam_tool_found_by_search_opens_the_apps_page(panel, monkeypatch):
    (found,) = [t for t in panel.tool_list() if t.action == "webcam"]
    assert found.matches(["webcam", "brave"])
    assert activations(panel, monkeypatch, "webcam") == [("show", ("apps",), {})]


def overview(panel):
    """A window with only what the Overview banner and its rows need."""
    return window(panel, subtitles={}, **{name: Widget() for name in (
        "banner_title", "banner_sub", "banner_button", "banner", "banner_icon", "disk_row", "disk_bar")})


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
            "unlock": False, "usual": False, "chrome": False, **changes}


def test_overview_warns_when_the_startup_partition_is_nearly_full(panel):
    shown = overview(panel)
    shown.show_state(overview_state(boot_low=True))
    assert shown.banner_title.told("set_label") == [("The startup partition is nearly full",)]
    assert shown.banner_sub.told("set_label") == [("It has less room than one new version needs.",)]
    assert shown.banner_action == "boot-space"
    assert shown.banner.told("add_css_class") == [("ek-warn",)]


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


def test_the_banner_details_open_the_startup_partition_warning(panel):
    calls = []
    shown = window(panel, banner_action="boot-space", run_tool=lambda *args: calls.append(args))
    shown.on_banner_button(None)
    assert calls == [("Startup partition", [TOOLS, "boot-space"])]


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
    assert calls == [("run_tool", ("Windows programs", [panel.PACKAGES, "windows", "/home/a/Downloads/setup.exe"]),
                      {})]

