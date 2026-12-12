import os
import tarfile

import pytest
from evenkeel_os_packages import (
    app_list,
    boxes,
    common,
    flathub,
    install_file,
    installed,
    printers,
    reading,
    sources,
    targets,
    update_notes,
    vpn,
)
from package_fakes import Pkg, move_files, stub, watch
from panel_fakes import recorder

NEEDS = reading.NEEDS
EXIT_STOPPED = 1
CODES = {"vpn": 41, "source": 42, "system": 43, "box": 44, "flathub": 45, "system update": 46}
SMALL_FILE_BYTES = 5_000_000
SMALL_FILE_MB = 5
DEVICE_ONLY_RULE = {"/r.rules": "text"}


class World:
    """Everything the install reaches for: each answers as told, and every call is noted."""

    def __init__(self, tmp_path):
        self.file = tmp_path / "foo.rpm"
        self.file.write_bytes(b"x" * SMALL_FILE_BYTES)
        self.pkg = Pkg(path=self.file)
        self.info = {"title": "Foo", "apps": {}, "blocking": [], "notes": [], "safe_rules": {}, "rules_only": False,
                     "source_only": False, "needs_root": False, "turns_on": False}
        self.calls, self.read_error, self.machine = [], None, "x86_64"
        self.company, self.already, self.match = None, (True, "install", 0), None
        self.flatpak_installed, self.bazaar, self.rules = False, "ok", (True, "")
        self.driverless, self.box_exists, self.room, self.setup_ok = "driver", True, True, True

    def read_package(self, path):
        self.calls.append(("read", path))
        if self.read_error:
            raise self.read_error
        return self.pkg


@pytest.fixture
def world(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    state = World(tmp_path)
    stub(monkeypatch, reading, read_package=state.read_package, classify=lambda pkg: state.info)
    stub(monkeypatch, install_file.platform, machine=lambda: state.machine)
    stub(monkeypatch, vpn, for_package=lambda name: state.company, offer_for_file=recorder(state.calls, "vpn", CODES))
    stub(monkeypatch, sources, install_source=recorder(state.calls, "source", CODES))
    stub(monkeypatch, installed, already_installed=lambda pkg, info, title: state.already,
         flatpak_installed=lambda app_id: state.flatpak_installed, from_bazaar=lambda *args: state.bazaar)
    stub(monkeypatch, targets, install_system=recorder(state.calls, "system", CODES),
         update_system=recorder(state.calls, "system update", CODES),
         box_install=recorder(state.calls, "box", CODES))
    stub(monkeypatch, flathub, flathub_match=lambda pkg, info: state.match,
         install=recorder(state.calls, "flathub", CODES))
    stub(monkeypatch, update_notes, file_note="FILE NOTE", add_rules=lambda pkg, info: state.rules)
    stub(monkeypatch, printers, try_driverless=lambda title, kind: state.driverless, maker="",
         open_printers=recorder(state.calls, "printers"))
    stub(monkeypatch, boxes, box_exists=lambda name: state.box_exists, first_time=("FIRST", 0),
         setup_need=lambda size: size, room_for=lambda need: state.room, setup_box=lambda kind, size: state.setup_ok)
    stub(monkeypatch, common, fedora_version="44")
    state.screen = watch(monkeypatch, install_file)
    return state


def go(world, path="foo.rpm"):
    world.screen.answers = world.screen.answers or ["ok"]
    return install_file.install(path)


def test_the_path_is_made_absolute_before_it_is_read(world):
    go(world, "foo.rpm")
    assert world.calls[0] == ("read", os.path.abspath("foo.rpm"))


def test_no_path_lets_the_person_pick_a_file(world, monkeypatch):
    stub(monkeypatch, install_file, pick_file="/picked/foo.rpm")
    go(world, None)
    assert world.calls[0] == ("read", "/picked/foo.rpm")


@pytest.mark.parametrize("path", [None, ""])
def test_nothing_picked_means_nothing_installed(world, monkeypatch, path):
    stub(monkeypatch, install_file, pick_file=None)
    assert go(world, path) == EXIT_STOPPED
    assert not world.calls


@pytest.mark.parametrize("error", [OSError("disk"), ValueError("bad"), tarfile.TarError("tar"), EOFError("cut")])
def test_a_file_that_cannot_be_read_says_so_with_the_details(world, error):
    world.read_error = error
    assert go(world) == EXIT_STOPPED
    assert world.screen.said == [("error", "This file can't be installed. It may be damaged or not fully downloaded. "
                                           f"Download it again and retry.\n\n(Details: {error})", None)]


@pytest.mark.parametrize(("machine", "kind", "arch"), [
    ("x86_64", "rpm", "x86_64"), ("x86_64", "rpm", "noarch"), ("x86_64", "rpm", "i686"), ("x86_64", "deb", "amd64"),
    ("x86_64", "deb", "all"), ("aarch64", "rpm", "aarch64"), ("aarch64", "deb", "arm64"), ("riscv64", "rpm", "s390x"),
])
def test_a_file_made_for_this_computer_goes_on(world, machine, kind, arch):
    world.machine, world.pkg.kind, world.pkg.arch = machine, kind, arch
    assert go(world) == CODES["box"]
    assert not world.screen.said


@pytest.mark.parametrize(("machine", "arch"), [("x86_64", "i386"), ("aarch64", "i686")])
def test_a_32_bit_file_is_turned_away_with_what_to_look_for(world, machine, arch):
    world.machine, world.pkg.arch = machine, arch
    assert go(world) == EXIT_STOPPED
    assert world.screen.said == [("warning", "This is the 32-bit version of Foo, for older computers. Download the "
                                             "64-bit version instead (often called amd64 or x86_64).", None)]
    assert not [call for call in world.calls if call[0] != "read"]


@pytest.mark.parametrize(("machine", "arch", "named"), [
    ("x86_64", "aarch64", "amd64 or x86_64"), ("aarch64", "x86_64", "aarch64"), ("x86_64", "s390x", "amd64 or x86_64"),
])
def test_a_file_for_another_kind_of_computer_is_turned_away(world, machine, arch, named):
    world.machine, world.pkg.arch = machine, arch
    assert go(world) == EXIT_STOPPED
    assert world.screen.said == [("warning", "This Foo file is for a different kind of computer. Download the version "
                                             f"for this one (often called {named}).", None)]


def test_a_deb_is_checked_against_the_deb_names_for_the_computer(world):
    world.pkg.kind, world.pkg.arch = "deb", "x86_64"
    assert go(world) == EXIT_STOPPED
    assert world.screen.said[0][0] == "warning"


def test_a_vpn_file_is_handed_to_the_vpn_offer(world):
    world.company = "mullvad"
    assert go(world) == CODES["vpn"]
    assert world.calls[-1] == ("vpn", ("mullvad", world.pkg), {})
    assert not world.screen.asked


def test_the_wrong_computer_is_refused_before_a_vpn_is_offered(world):
    world.company, world.machine, world.pkg.arch = "mullvad", "x86_64", "aarch64"
    assert go(world) == EXIT_STOPPED
    assert world.screen.said[0][1].startswith("This Foo file is for a different kind of computer.")
    assert not [call for call in world.calls if call[0] == "vpn"]


def test_an_app_that_needs_full_control_of_the_system_is_refused(world):
    world.info["needs_root"] = True
    assert go(world) == EXIT_STOPPED
    assert world.screen.said == [("warning", "Foo can't be installed. It needs full control of the system to run, "
                                             "which downloaded apps don't get here.\n\nNothing was installed.", None)]


def test_a_package_that_only_adds_a_download_source_goes_to_the_source_install(world):
    world.info["source_only"] = True
    assert go(world) == CODES["source"]
    assert world.calls[-1] == ("source", (world.pkg, world.info, install_file.install), {})


def test_a_vpn_comes_before_the_other_checks(world):
    world.company = "mullvad"
    world.info.update(needs_root=True, source_only=True)
    assert go(world) == CODES["vpn"]


def test_the_root_check_comes_before_the_source_install(world):
    world.info.update(needs_root=True, source_only=True)
    assert go(world) == EXIT_STOPPED
    assert not [call for call in world.calls if call[0] == "source"]


@pytest.mark.parametrize("already", [(False, "", 0), (False, "", EXIT_STOPPED)])
def test_an_app_that_needs_nothing_more_gives_its_exit_code(world, already):
    world.already = already
    assert go(world) == already[2]
    assert not [call for call in world.calls if call[0] in ("box", "system", "system update")]


def test_a_newer_file_for_a_system_package_is_installed_as_an_update(world):
    world.already = (True, "system-update", 0)
    assert go(world) == CODES["system update"]
    assert world.calls[-1] == ("system update", (world.pkg, "Foo"), {})


@pytest.mark.parametrize("mode", ["update", "reinstall", "older"])
def test_a_box_update_reinstall_or_older_file_goes_straight_to_the_box(world, mode):
    world.already = (True, mode, 0)
    assert go(world) == CODES["box"]
    assert world.calls[-1] == ("box", (world.pkg, world.info, "Foo"), {"mode": mode})
    assert not world.screen.asked


def test_an_app_found_on_flathub_is_offered_in_place_of_the_file(world):
    world.match = ("org.foo.Foo", "Foo App")
    world.screen.answers = ["ok"]
    assert go(world) == CODES["flathub"]
    assert world.calls[-1] == ("flathub", ("org.foo.Foo", "Foo App"), {})
    question = world.screen.asked[0]
    assert question[0] == ("Foo App is in Bazaar, the app store (Flathub).\n\nRecommended: Use Flathub. It "
                                "updates by itself and is made for this kind of system.\n\nOr Use the file: installs "
                                "your download. FILE NOTE")
    assert (question[1], question[2], question[3]) == ("Use Flathub", "Cancel", "Use the file")


def test_choosing_the_file_over_flathub_goes_on_to_the_box(world):
    world.match = ("org.foo.Foo", "Foo App")
    world.screen.answers = ["extra", "ok"]
    assert go(world) == CODES["box"]
    assert [ask[1] for ask in world.screen.asked] == ["Use Flathub", "Install"]


def test_closing_the_flathub_question_stops_the_install(world):
    world.match = ("org.foo.Foo", "Foo App")
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED
    assert not [call for call in world.calls if call[0] in ("flathub", "box")]


@pytest.mark.parametrize("flag", ["rules_only", "sourced"])
def test_flathub_is_not_offered_for_a_rules_only_package_or_one_picked_from_a_source(world, monkeypatch, flag):
    asked = []
    stub(monkeypatch, flathub, flathub_match=lambda pkg, info: asked.append(pkg) or ("org.foo.Foo", "Foo"))
    world.screen.answers = ["ok"]
    if flag == "rules_only":
        world.info["rules_only"] = True
    else:
        common.SOURCED.add("foo")
    go(world)
    assert not asked


@pytest.mark.parametrize(("answer", "code"), [
    ("ok", 0), ("extra", CODES["box"]), (None, EXIT_STOPPED), ("other", EXIT_STOPPED)])
def test_an_app_already_installed_from_flathub_can_be_opened_or_the_file_installed_too(world, answer, code):
    world.match, world.flatpak_installed, world.bazaar = ("org.foo.Foo", "Foo App"), True, answer
    world.screen.answers = ["ok"]
    assert go(world) == code
    assert not [call for call in world.calls if call[0] == "flathub"]
    if answer == "extra":
        assert len(world.screen.asked) == 1


def test_an_app_already_on_flathub_asks_nothing_about_flathub_again(world):
    world.match, world.flatpak_installed, world.bazaar = ("org.foo.Foo", "Foo App"), True, "extra"
    world.screen.answers = ["ok"]
    go(world)
    assert "is in Bazaar" not in world.screen.asked[0][0]


def test_a_rules_only_package_asks_before_adding_its_rule(world):
    world.info.update(rules_only=True, safe_rules=DEVICE_ONLY_RULE)
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED
    assert world.screen.asked[0][0] == "Foo only lets your account use a device.\n\nAdd it: needs your password."
    assert world.screen.asked[0][1] == "Add it"
    assert not app_list.load()


def test_a_rules_only_package_adds_its_rule_and_says_to_replug_the_device(world):
    world.info.update(rules_only=True, safe_rules=DEVICE_ONLY_RULE)
    world.screen.answers = ["ok"]
    assert go(world) == 0
    assert app_list.load() == [{"title": "Foo", "package": "foo", "where": "rules", "rules": True}]
    assert world.screen.notified == ["Foo is installed."]
    assert world.screen.texts() == ["Foo is installed. Unplug the device and plug it back in."]


def test_a_rule_that_could_not_be_added_says_why_and_lists_nothing(world):
    world.info.update(rules_only=True, safe_rules=DEVICE_ONLY_RULE)
    world.screen.answers, world.rules = ["ok"], (False, "no permission")
    assert go(world) == EXIT_STOPPED
    assert world.screen.said == [("error", "The device rule wasn't added, so the device may not work.\n\n"
                                           "no permission", None)]
    assert not app_list.load()
    assert not world.screen.notified


def blocked(world, kind="rpm", parts=(NEEDS["driver"],)):
    world.pkg.kind = kind
    world.pkg.arch = "x86_64" if kind == "rpm" else "amd64"
    world.info["blocking"] = list(parts)


def test_parts_a_box_cannot_give_are_listed_and_the_system_is_offered(world):
    blocked(world, parts=(NEEDS["driver"], NEEDS["firmware"]))
    world.screen.answers = ["ok"]
    assert go(world) == CODES["system"]
    assert world.calls[-1] == ("system", (world.pkg, "Foo", False), {"services": False})
    question = world.screen.asked[0]
    assert question[0].startswith("Foo has to go on the system. It has:\n  - a driver (kernel module)\n"
                                       "  - device firmware\nThese can't work in a box.")
    assert question[1] == "Add to the system"


def test_a_system_install_passes_on_that_the_script_turns_services_on(world):
    blocked(world)
    world.info["turns_on"] = True
    world.screen.answers = ["ok"]
    go(world)
    assert world.calls[-1][2] == {"services": True}


def test_declining_the_system_offer_stops_the_install(world):
    blocked(world)
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED
    assert not [call for call in world.calls if call[0] == "system"]


def test_a_deb_with_parts_a_box_cannot_give_is_turned_away_with_the_reasons(world):
    blocked(world, "deb")
    assert go(world) == EXIT_STOPPED
    assert world.screen.said == [("warning", "Foo can't be installed from this file. It has:\n"
                                             "  - a driver (kernel module)\n\n"
                                             "These have to go on the system, and the system only takes .rpm files. "
                                             "Look for Foo as an .rpm for Fedora 44, or in Bazaar, the app store.",
                                  None)]
    assert not world.screen.asked


@pytest.mark.parametrize(("choice", "code"), [("printers", 0), (None, EXIT_STOPPED)])
def test_a_printer_driver_first_offers_a_printer_that_needs_no_driver(world, choice, code):
    blocked(world, parts=(NEEDS["printer"],))
    world.driverless = choice
    assert go(world) == code
    assert not world.screen.asked


def test_a_printer_driver_the_person_still_wants_goes_on_to_the_system_offer(world):
    blocked(world, parts=(NEEDS["printer"],))
    world.screen.answers = ["ok"]
    assert go(world) == CODES["system"]
    assert world.calls[-1] == ("system", (world.pkg, "Foo", True), {"services": False})


@pytest.mark.parametrize(("maker", "site"), [
    ("", "the printer maker's support site"), ("Epson", "Epson's support site")])
@pytest.mark.parametrize("answer_opens", [("ok", 1), (None, 0)])
def test_a_deb_printer_driver_says_where_to_find_the_rpm_version(world, monkeypatch, maker, site, answer_opens):
    answer, opens = answer_opens
    blocked(world, "deb", parts=(NEEDS["printer"],))
    stub(monkeypatch, printers, maker=maker)
    world.screen.answers = [answer]
    assert go(world) == EXIT_STOPPED
    question = world.screen.asked[0]
    assert f"1. Go to {site} and find the driver for your printer." in question[0]
    assert question[0].startswith("Foo is a printer driver made for Ubuntu and Debian (.deb).")
    assert (question[1], question[2]) == ("Open Printers", "Close")
    assert len([call for call in world.calls if call[0] == "printers"]) == opens


def test_a_new_box_asks_to_set_up_and_install_then_installs(world):
    world.box_exists = False
    world.screen.answers = ["ok"]
    assert go(world) == CODES["box"]
    question = world.screen.asked[0]
    assert question[0] == ("Install Foo\n\nSet up and install: puts it in a separate box. Your system isn't "
                                "changed, and Remove Apps takes it out cleanly. FIRST")
    assert question[1] == "Set up and install"
    assert world.calls[-1] == ("box", (world.pkg, world.info, "Foo"), {})


def test_an_existing_box_asks_to_install_and_says_nothing_about_a_first_time(world):
    world.screen.answers = ["ok"]
    go(world)
    question = world.screen.asked[0]
    assert question[0] == ("Install Foo\n\nInstall: puts it in a separate box. Your system isn't changed, and "
                                "Remove Apps takes it out cleanly.")
    assert question[1] == "Install"


def test_declining_the_box_question_stops_the_install(world):
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED
    assert not [call for call in world.calls if call[0] == "box"]


def test_a_device_rule_with_the_app_is_mentioned_in_the_question(world):
    world.info["safe_rules"] = DEVICE_ONLY_RULE
    world.screen.answers = ["ok"]
    go(world)
    assert world.screen.asked[0][0].endswith("\n\nIt also has a device rule. That goes on the system, so you will "
                                                  "be asked for your password.")


def test_an_rpm_with_parts_that_would_not_work_in_a_box_recommends_the_system(world):
    world.info["notes"] = ["system settings (these will not apply)"]
    world.screen.answers = ["ok"]
    assert go(world) == CODES["system"]
    assert world.calls[-1] == ("system", (world.pkg, "Foo"), {"services": False})
    question = world.screen.asked[0]
    assert question[0].startswith("Install Foo\n\nRecommended: Add to the system. In a box, these parts of Foo "
                                       "won't work:\n  - system settings (these will not apply)\n")
    assert (question[1], question[3]) == ("Add to the system", "Install")


def test_an_rpm_with_such_parts_can_still_be_put_in_a_box(world):
    world.info["notes"] = ["system settings (these will not apply)"]
    world.box_exists = False
    world.screen.answers = ["extra"]
    assert go(world) == CODES["box"]
    question = world.screen.asked[0]
    assert question[3] == "Set up and install"
    assert question[0].endswith("won't work. FIRST")


def test_closing_the_rpm_system_or_box_question_stops_the_install(world):
    world.info["notes"] = ["system settings (these will not apply)"]
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED


def test_a_deb_with_such_parts_can_only_go_in_a_box_and_says_so(world):
    world.pkg.kind, world.pkg.arch = "deb", "amd64"
    world.info["notes"] = ["system settings (these will not apply)"]
    world.screen.answers = ["ok"]
    assert go(world) == CODES["box"]
    question = world.screen.asked[0]
    assert question[0].startswith("Install Foo\n\nIn a box, these parts of Foo won't work:\n"
                                       "  - system settings")
    assert "A .deb file can't go on the system." in question[0]
    assert question[1] == "Install"


def test_declining_the_deb_box_question_stops_the_install(world):
    world.pkg.kind, world.pkg.arch = "deb", "amd64"
    world.info["notes"] = ["system settings (these will not apply)"]
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED


def test_an_existing_box_needs_room_for_three_times_the_file_and_extra(world, monkeypatch):
    needed = []
    stub(monkeypatch, boxes, room_for=lambda need: needed.append(need) or True)
    world.screen.answers = ["ok"]
    go(world)
    assert needed == [3 * SMALL_FILE_MB + 500]


def test_an_existing_box_without_room_stops_the_install(world):
    world.room = False
    world.screen.answers = ["ok"]
    assert go(world) == EXIT_STOPPED
    assert not [call for call in world.calls if call[0] == "box"]


def test_a_new_box_needs_room_for_its_setup_and_three_times_the_file(world, monkeypatch):
    needed = []
    stub(monkeypatch, boxes, room_for=lambda need: needed.append(need) or True, first_time=("FIRST", 100))
    world.box_exists = False
    world.screen.answers = ["ok"]
    go(world)
    assert needed == [100 + 3 * SMALL_FILE_MB]


def test_a_new_box_without_room_is_not_made(world, monkeypatch):
    setups = []
    world.box_exists, world.room = False, False
    stub(monkeypatch, boxes, setup_box=lambda kind, size: setups.append(kind) or True)
    world.screen.answers = ["ok"]
    assert go(world) == EXIT_STOPPED
    assert not setups


def test_a_new_box_that_cannot_be_made_stops_the_install(world):
    world.box_exists, world.setup_ok = False, False
    world.screen.answers = ["ok"]
    assert go(world) == EXIT_STOPPED
    assert not [call for call in world.calls if call[0] == "box"]


@pytest.mark.parametrize(("package", "name", "site"), [
    ("teams", "Microsoft Teams", "https://teams.microsoft.com"),
    ("teams-insiders", "Microsoft Teams", "https://teams.microsoft.com"),
    ("teams-for-linux", "Microsoft Teams", "https://teams.microsoft.com"),
    ("Webex", "Webex", "https://web.webex.com")])
def test_teams_and_webex_files_are_never_installed_and_their_website_is_offered(world, monkeypatch, package, name,
                                                                               site):
    opened = []
    monkeypatch.setattr(install_file, "launch", opened.append)
    world.pkg.name = package
    world.screen.answers = ["ok"]
    assert go(world) == 0
    assert world.screen.asked[0][:3] == (f"{name} runs in the web browser here, so this file can't be installed. "
                                         "Meeting links open in the browser too.\n\nNothing was installed.",
                                         f"Open {name}", "Close")
    assert opened == [["gio", "open", site]]
    assert not [call for call in world.calls if call[0] != "read"]


def test_closing_the_teams_or_webex_window_installs_and_opens_nothing(world, monkeypatch):
    opened = []
    monkeypatch.setattr(install_file, "launch", opened.append)
    world.pkg.name, world.match = "webex", ("org.foo.Foo", "Foo App")
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED
    assert opened == []
    assert len(world.screen.asked) == 1
    assert not [call for call in world.calls if call[0] != "read"]


def test_teams_is_refused_before_the_other_checks(world, monkeypatch):
    monkeypatch.setattr(install_file, "launch", lambda cmd: None)
    world.pkg.name, world.company, world.machine, world.pkg.arch = "teams", "mullvad", "x86_64", "aarch64"
    world.info.update(needs_root=True, source_only=True)
    world.screen.answers = [None]
    assert go(world) == EXIT_STOPPED
    assert not world.screen.said
    assert not [call for call in world.calls if call[0] != "read"]
