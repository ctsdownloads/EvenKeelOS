"""Matching a Windows program to the same program's Linux app (build_files/make-windows-list.py)."""
import importlib.util
import json

import pytest
from evenkeel_os_packages import windows_file
from shell_stand_ins import BUILD_FILES

SPEC = importlib.util.spec_from_file_location(
    "make_windows_list", BUILD_FILES / "make-windows-list.py")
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


@pytest.mark.parametrize(("file_name", "name", "maker", "site"), [
    ("MSTeamsSetup.exe", "Microsoft Teams", "Microsoft Corporation", "https://teams.microsoft.com"),
    ("setup.msi", "Microsoft Teams classic", "Microsoft Corporation", "https://teams.microsoft.com"),
    ("teamsbootstrapper.exe", "Microsoft Teams Direct Installer", "Microsoft Corporation",
     "https://teams.microsoft.com"),
    ("Webex.msi", "Webex", "Cisco Systems, Inc", "https://web.webex.com"),
    ("Webex.msi", "", "", "https://web.webex.com")])
def test_teams_and_webex_installers_offer_their_website_even_over_a_linux_app(file_name, name, maker, site):
    listed = json.loads((BUILD_FILES / "windows-replacements.json").read_text(encoding="utf-8"))
    programs = {"Microsoft.Teams": make_windows_list.program(
        ["Microsoft Teams"], [], ["microsoft"], [], {"flatpak": "com.github.IsmaelMartinez.teams_for_linux"})}
    for e in listed["programs"]:
        offer = make_windows_list.replacement_offer(e["use"], e["job"], {})
        if offer:
            programs["list:" + e["names"][0]] = make_windows_list.program(
                e["names"], e["files"], [windows_file.norm_maker(m) for m in e["makers"]], [], offer)
    info = {"name": name, "maker": maker, "code": "", "about": ""}
    key, _how = windows_file.identify(file_name, programs, info)
    assert programs[key]["offer"]["web"] == site
