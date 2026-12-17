import importlib.util
import runpy
import sys

import pytest
from shell_stand_ins import BUILD_FILES

PROGRAM = BUILD_FILES / "patch-extensions.py"
spec = importlib.util.spec_from_file_location("patch_extensions", PROGRAM)
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)
LOGO_MENU = f"before\n{patch.LOGO_MENU_AFTER}after\n"
ARCMENU = f"a {patch.ARCMENU_AVATAR[0]}\nb {patch.ARCMENU_AVATAR[0]}\n{patch.ARCMENU_BACK[0]}\n"


def patched(tmp_path, kind, text):
    """The patch run on a file with this text: its result, and the file's text afterwards."""
    js = tmp_path / "extension.js"
    js.write_text(text, encoding="utf-8")
    return patch.main(["patch-extensions.py", kind, str(js)]), js.read_text(encoding="utf-8")


def test_logo_menu_gets_wheelhouse_right_under_extensions(tmp_path):
    assert patched(tmp_path, "logo-menu", LOGO_MENU) == (
        0, f"before\n{patch.LOGO_MENU_AFTER}{patch.LOGO_MENU_ENTRY}after\n")


@pytest.mark.parametrize("text", ["no Extensions entry\n", LOGO_MENU * 2, LOGO_MENU + patch.LOGO_MENU_ENTRY])
def test_logo_menu_code_that_changed_or_was_patched_stops_the_build_untouched(tmp_path, text):
    assert patched(tmp_path, "logo-menu", text) == (
        "ERROR: Logo Menu's menu code changed, so Wheelhouse can't be added to it", text)


def test_arcmenu_sizes_its_picture_and_back_arrow_from_the_setting(tmp_path):
    assert patched(tmp_path, "arcmenu", ARCMENU) == (
        0, f"a {patch.ARCMENU_AVATAR[1]}\nb {patch.ARCMENU_AVATAR[1]}\n{patch.ARCMENU_BACK[1]}\n")


@pytest.mark.parametrize("text", [ARCMENU.replace("b ", "", 1).split("\n", 1)[1], ARCMENU + patch.ARCMENU_BACK[0]])
def test_arcmenu_code_that_changed_stops_the_build_untouched(tmp_path, text):
    assert patched(tmp_path, "arcmenu", text) == ("ERROR: ArcMenu's icon size code changed, so its picture and Back "
                                                  "arrow can't follow the text size", text)


@pytest.mark.parametrize("arguments", [["patch-extensions.py"], ["patch-extensions.py", "other", "x.js"]])
def test_anything_else_gives_the_usage(arguments):
    assert patch.main(arguments) == "usage: patch-extensions.py logo-menu | arcmenu <the extension's file>"


def test_it_runs_as_a_program(monkeypatch, tmp_path):
    js = tmp_path / "extension.js"
    js.write_text(LOGO_MENU, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [str(PROGRAM), "logo-menu", str(js)])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    assert stopped.value.code == 0
    assert patch.LOGO_MENU_ENTRY in js.read_text(encoding="utf-8")
