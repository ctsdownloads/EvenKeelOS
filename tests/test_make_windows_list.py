"""Matching a Windows program to the same program's Linux app (build_files/make-windows-list.py)."""
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "make_windows_list", Path(__file__).resolve().parent.parent / "build_files" / "make-windows-list.py")
make_windows_list = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(make_windows_list)


def app(package, name, dev):
    return {"id": package, "package": package, "name": name, "dev": dev}


def program(name, maker):
    return {"name": name, "pub": [maker], "moniker": "", "codes": [], "tags": set()}


def test_a_linux_name_that_adds_password_manager_is_still_the_same_program():
    bitwarden = app("com.bitwarden.desktop", "Bitwarden Password Manager", "Bitwarden Inc.")
    found = make_windows_list.find({"Bitwarden.Bitwarden": program("Bitwarden", "bitwarden")}, [bitwarden])
    assert found == {"Bitwarden.Bitwarden": bitwarden}


def test_the_plain_name_still_needs_the_same_maker():
    other = app("org.example.Bitwarden", "Bitwarden Password Manager", "Someone Else")
    assert make_windows_list.find({"Bitwarden.Bitwarden": program("Bitwarden", "bitwarden")}, [other]) == {}


def test_a_name_without_added_words_matches_as_before():
    gimp = app("org.gimp.GIMP", "GIMP", "The GIMP team")
    assert make_windows_list.find({"GIMP.GIMP": program("GIMP", "gimp")}, [gimp]) == {"GIMP.GIMP": gimp}
