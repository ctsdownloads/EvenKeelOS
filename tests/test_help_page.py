import sys
import types

from panel_fakes import Widget, recorder, window


def page_module():
    """The Help page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_help_page"]


def test_help_starts_with_its_banner_and_ends_with_prefer_the_terminal_which_opens_the_commands(panel):
    opened = []
    shown = page_module().HelpPage(window(panel, last_cards={}, go=opened.append))
    page = Widget()
    shown.fill(page)
    assert len(page.told("add")) == 1
    (card,) = shown.window.last_cards["help"]
    assert card.name.kwargs["label"] == "Prefer the terminal?"
    card.press.handlers[0][1](card.press)
    assert opened == ["terminal"]


def test_each_command_is_listed_once_with_its_tool_and_a_copy_button(panel):
    tools = [types.SimpleNamespace(command="evenkeel-os-tools setup", title="Setup checklist"),
             types.SimpleNamespace(command="", title="No command"),
             types.SimpleNamespace(command="evenkeel-os-tools setup", title="Setup checklist")]
    calls = []
    shown = page_module().HelpPage(window(panel, tools=tools, toast=recorder(calls, "toast")))
    copied = []
    shown.window.get_clipboard = lambda: types.SimpleNamespace(set=copied.append)
    listed = shown.terminal_list()
    ((row,),) = listed.told("add")
    assert (row.kwargs["title"], row.kwargs["subtitle"]) == ("evenkeel-os-tools setup", "Setup checklist")
    assert row.told("set_subtitle_selectable") == [(True,)]
    ((button,),) = row.told("add_suffix")
    button.handlers[0][1](button)
    assert copied == ["evenkeel-os-tools setup"]
    assert calls == [("toast", ("Copied: evenkeel-os-tools setup",), {})]
