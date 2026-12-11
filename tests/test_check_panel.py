import importlib
import runpy
import shutil
import sys
from pathlib import Path

import evenkeel_os_guide as guide
import pytest
from panel_fakes import install_toolkit

CHECK = "build_files/check-panel.py"
REAL_EXISTS, REAL_RGLOB = Path.exists, Path.rglob


IN_IMAGE = ("/usr/share/applications/gnome-", "/usr/share/evenkeel-os/layout-")


def run_check(monkeypatch, extra_tool=None, missing=None):
    """The build check on this code, as in a built image: every icon, program, picture and Settings page is there."""
    install_toolkit(monkeypatch)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    monkeypatch.setattr(Path, "rglob", lambda folder, pattern: iter([folder / pattern]) if str(folder).startswith(
        "/usr/share/icons") else REAL_RGLOB(folder, pattern))
    monkeypatch.setattr(Path, "exists", lambda path: str(path) != missing and (str(path).startswith(IN_IMAGE) or
                                                                               REAL_EXISTS(path)))
    monkeypatch.delitem(sys.modules, "evenkeel_os_panel", raising=False)
    importlib.import_module("evenkeel_os_panel")        # the whole window loads, as the check makes sure
    listed = sys.modules["evenkeel_os_window_tools"]
    if extra_tool:
        tools = listed.tool_list()
        monkeypatch.setattr(listed, "tool_list", lambda: [*tools, extra_tool(listed)])
    runpy.run_path(CHECK, run_name="__main__")


def test_every_tool_is_on_a_tab_and_every_guide_link_names_a_tab(monkeypatch, capsys):
    run_check(monkeypatch)
    out = capsys.readouterr().out
    assert out.startswith("Wheelhouse window: ")
    assert out.endswith(" rows on 7 tabs, every icon and command present\n")


def test_a_guide_link_to_a_page_that_is_no_tab_fails_the_check(monkeypatch, capsys):
    key, title, icon, about, articles = guide.TOPICS[0]
    heading, _steps = articles[0]
    broken = (key, title, icon, about, [(heading, [("Open the old page.", "page:overview")]), *articles[1:]])
    monkeypatch.setattr(guide, "TOPICS", [broken, *guide.TOPICS[1:]])
    with pytest.raises(SystemExit) as stopped:
        run_check(monkeypatch)
    assert stopped.value.code == 1
    assert "shows something that isn't there: page:overview" in capsys.readouterr().out


def test_a_tool_on_a_part_no_tab_shows_fails_the_check(monkeypatch, capsys):
    with pytest.raises(SystemExit) as stopped:
        run_check(monkeypatch, lambda listed: listed.Tool("nowhere", "Group", "Lost tool", "", "go-next-symbolic",
                                                           "zoom"))
    assert stopped.value.code == 1
    assert "Lost tool is on a part of the window no tab shows: nowhere" in capsys.readouterr().out


def test_a_missing_layout_picture_fails_the_check(monkeypatch, capsys):
    with pytest.raises(SystemExit) as stopped:
        run_check(monkeypatch, missing="/usr/share/evenkeel-os/layout-windows.png")
    assert stopped.value.code == 1
    assert "/usr/share/evenkeel-os/layout-windows.png is not in this image" in capsys.readouterr().out
