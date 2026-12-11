import sys
import types

import pytest
from panel_fakes import Widget, page_of, recorder, window

PACKAGES = "/usr/bin/evenkeel-os-packages"


def page_module():
    """The Apps page's module, as the window loaded it."""
    return sys.modules["evenkeel_os_apps_page"]


def apps_page(panel, **attributes):
    """The Apps page in a window that notes its toasts, refreshes and tools run."""
    calls = []
    made = window(panel, first_cards={}, toast=recorder(calls, "toast"), refresh=recorder(calls, "refresh"),
                  run_tool=recorder(calls, "run_tool"))
    shown = page_of(page_module().AppsPage, made, **{"usual": False, **attributes})
    shown.calls = calls
    return shown


def test_the_apps_page_starts_with_its_banner_and_puts_the_drop_zone_first(panel, monkeypatch):
    made = []
    monkeypatch.setattr(page_module().tiles, "Banner", lambda *args: made.append(args) or types.SimpleNamespace(
        root="the banner"))
    shown = page_module().AppsPage(window(panel, first_cards={}))
    assert shown.usual is False
    page = Widget()
    shown.fill(page)
    assert page.told("add") == [("the banner",)]
    assert made[0][2:] == ("Apps", "Get new apps, manage the ones you have, and add extras.")
    (zone,) = shown.window.first_cards["apps"]
    assert "ek-dashed" in zone.kwargs["css_classes"]
    ((target,),) = zone.told("add_controller")
    assert [signal for signal, _handler, _extra in target.handlers] == ["enter", "leave", "drop"]


def test_a_file_dragged_over_the_drop_zone_lights_it_until_it_leaves(panel):
    zone = page_module().AppsPage(window(panel)).drop_zone()
    ((target,),) = zone.told("add_controller")
    (_enter, entered, _e), (_leave, left, _l), (_drop, dropped, extra) = target.handlers
    entered(target, 0, 0)
    left(target)
    assert zone.told("add_css_class") == [("ek-over",)]
    assert zone.told("remove_css_class") == [("ek-over",)]
    assert extra == (zone,)


def dropped(*paths):
    return types.SimpleNamespace(get_files=lambda: [types.SimpleNamespace(get_path=lambda p=p: p) for p in paths])


@pytest.mark.parametrize(("path", "opens"), [
    ("/home/a/app.rpm", ("Install a package file", [PACKAGES, "install", "/home/a/app.rpm"])),
    ("/home/a/app.DEB", ("Install a package file", [PACKAGES, "install", "/home/a/app.DEB"])),
    ("/home/a/setup.EXE", ("Windows programs", [PACKAGES, "windows", "/home/a/setup.EXE"])),
    ("/home/a/setup.msi", ("Windows programs", [PACKAGES, "windows", "/home/a/setup.msi"]))])
def test_a_file_dropped_on_wheelhouse_opens_the_tool_for_its_kind(panel, path, opens):
    shown = apps_page(panel)
    box = Widget()
    assert shown.on_drop(None, dropped(path), 0, 0, box) is True
    assert shown.calls == [("run_tool", opens, {})]
    assert box.told("remove_css_class") == [("ek-over",)]


def test_only_the_first_of_several_files_opens_and_it_says_so(panel):
    shown = apps_page(panel)
    assert shown.on_drop(None, dropped("/a/one.rpm", "/a/two.rpm"), 0, 0, Widget()) is True
    assert shown.calls == [("toast", ("One file at a time: the first one is opening.",), {}),
                           ("run_tool", ("Install a package file", [PACKAGES, "install", "/a/one.rpm"]), {})]


@pytest.mark.parametrize(("paths", "toast"), [
    ((None,), "Save the file to your computer first, then drop it here."),
    (("/a/notes.txt",), "Drop an .rpm, .deb, .exe or .msi file.")])
def test_a_drop_that_cannot_open_says_why(panel, paths, toast):
    shown = apps_page(panel)
    assert shown.on_drop(None, dropped(*paths), 0, 0, Widget()) is False
    assert shown.calls == [("toast", (toast,), {})]


def test_picking_a_windows_program_opens_a_file_window_for_exe_and_msi_and_runs_the_pick(panel, monkeypatch):
    shown = apps_page(panel)
    opened = []
    monkeypatch.setattr(page_module(), "open_file", lambda *args: opened.append(args))
    shown.pick_windows_file()
    (parent, title, (name, patterns), picked), = opened
    assert (parent, title, name, patterns) == (shown.window, "Pick a Windows program", "Windows programs (.exe, .msi)",
                                               ["*.exe", "*.msi", "*.EXE", "*.MSI"])
    picked(None)
    assert shown.calls == []
    picked("/home/a/Downloads/setup.exe")
    assert shown.calls == [("run_tool", ("Windows programs", [PACKAGES, "windows", "/home/a/Downloads/setup.exe"]),
                            {})]


def test_zoom_meetings_that_open_in_the_usual_browser_ask_about_chrome_again(panel, monkeypatch, tmp_path):
    choice = tmp_path / "zoom-choice"
    choice.write_text("usual\n")
    monkeypatch.setattr(page_module().zoom, "CHOICE", choice)
    shown = apps_page(panel, usual=True)
    shown.zoom_choice()
    assert not choice.exists()
    assert shown.calls == [("toast", ("Done. The next Zoom meeting asks about Chrome again.",), {}),
                           ("refresh", (), {})]


def test_zoom_meetings_with_nothing_to_change_say_so(panel, monkeypatch, tmp_path):
    choice = tmp_path / "zoom-choice"
    choice.write_text("chrome\n")
    monkeypatch.setattr(page_module().zoom, "CHOICE", choice)
    shown = apps_page(panel)
    shown.zoom_choice()
    assert choice.exists()
    assert shown.calls == [("toast", ("Nothing to change: Zoom meetings open in Chrome, or the first one asks.",),
                            {})]


def removal(panel, monkeypatch):
    """The Remove the media codecs? question, as it was asked, in a window that notes what it runs."""
    asked = Widget()
    monkeypatch.setattr(page_module().Adw, "AlertDialog", lambda **kwargs: asked.__dict__.update(kwargs=kwargs)
                        or asked)
    shown = apps_page(panel)
    shown.remove_codecs()
    return shown, asked


def test_removing_the_codecs_asks_first_and_the_remove_answer_is_marked_as_destructive(panel, monkeypatch):
    shown, asked = removal(panel, monkeypatch)
    assert asked.kwargs["heading"] == "Remove the media codecs?"
    assert asked.told("add_response") == [("cancel", "Cancel"), ("remove", "Remove")]
    assert asked.told("set_response_appearance") == [("remove", page_module().Adw.ResponseAppearance.DESTRUCTIVE)]
    assert asked.told("present") == [(shown.window,)]
    (_signal, answered, _extra), = asked.handlers
    answered(asked, "cancel")
    assert shown.calls == []


@pytest.mark.parametrize(("rc", "toast"), [(0, "The codecs are removed. Restart to finish."),
                                           (1, "The codecs weren't removed.")])
def test_removing_the_codecs_runs_the_codecs_tool_and_says_how_it_went(panel, monkeypatch, rc, toast):
    shown, asked = removal(panel, monkeypatch)
    (_signal, answered, _extra), = asked.handlers
    answered(asked, "remove")
    ((name, (title, argv, after), _kwargs),) = shown.calls
    assert (name, title, argv) == ("run_tool", "Remove media codecs", ["/usr/bin/evenkeel-os-codecs", "remove"])
    after(rc)
    assert shown.calls[-1] == ("toast", (toast,), {})
