"""The live USB build's checks on the installed installer, run on stand-ins for its files and modules."""
import importlib.util
import runpy
import sys
import types

import pytest
from conftest import ISO_SRC

PROGRAM = ISO_SRC / "check-live-usb.py"
GOOD, LIMITED, BAD = "good", "limited", "bad"
WORKING_FIT_CHECK = {"results": ((GOOD, "Wi-Fi"),), "knows_raid": True, "nvidia": GOOD,
                     "both": "AMD graphics drive the screen", "no_driver": BAD}
RIGHT_LISTS = {"languages": ("de", "en"), "translations": ("de_DE",), "keyboards": 500,
               "keymaps": ("us", "de(nodeadkeys)"), "timezones": 9}
BOTH_CARDS = 2


@pytest.fixture
def live(monkeypatch, tmp_path):
    """The program, its module folders sent to tmp_path, its install engine a stand-in there."""
    monkeypatch.setattr(sys, "path", list(sys.path))      # it adds the module folders: put them back afterwards
    spec = importlib.util.spec_from_file_location("check_live_usb", PROGRAM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = tmp_path / "engine"
    engine.write_text('GUIDE_HIDDEN = ".local/state/evenkeel-os/guide-hidden"\n'
                      "def layout_extensions(deploy, layout):\n"
                      "    return ['arcmenu@arcmenu.com', 'dash-to-panel@jderose9.github.com'] if layout else []\n")
    monkeypatch.setattr(module, "ENGINE", str(engine))
    monkeypatch.setattr(module, "INSTALLER", str(tmp_path / "installer"))
    monkeypatch.setattr(module, "LIB", str(tmp_path / "lib"))
    module.tmp = tmp_path
    return module


def fake_module(monkeypatch, name, **values):
    module = types.ModuleType(name)
    vars(module).update(values)
    monkeypatch.setitem(sys.modules, name, module)
    return module


def test_the_windows_extensions_are_the_install_engines_printed_on_one_line(live, capsys):
    assert live.main(["check-live-usb.py", "windows-extensions"]) == 0
    assert capsys.readouterr().out == "arcmenu@arcmenu.com dash-to-panel@jderose9.github.com\n"


@pytest.mark.parametrize(("hidden", "said"), [
    (".local/state/evenkeel-os/guide-hidden", 0),
    (".local/state/other/guide-hidden", "the installer writes {home}/.local/state/evenkeel-os/guide-hidden, "
                                        "but Wheelhouse looks for {home}/.local/state/other/guide-hidden")])
def test_the_installers_guide_file_must_be_the_one_wheelhouse_looks_for(live, monkeypatch, hidden, said):
    monkeypatch.setenv("HOME", str(live.tmp))
    fake_module(monkeypatch, "evenkeel_os_jobs", GUIDE_HIDDEN=live.tmp / hidden)
    assert live.main(["check-live-usb.py", "guide-hidden"]) == (said if said == 0 else said.format(home=live.tmp))
    assert sys.path[0] == live.LIB


def fitcheck(monkeypatch, broken=None):
    """A stand-in fit check that works, but for what broken changes."""
    say = WORKING_FIT_CHECK | (broken or {})
    reported = []

    def graphics(cards):
        if len(cards) == BOTH_CARDS:
            return (GOOD, "Graphics", "", say["both"])
        return (say["nvidia"] if cards[0]["driver"] else say["no_driver"], "Graphics", "", "")

    module = fake_module(monkeypatch, "fitcheck", GOOD=GOOD, LIMITED=LIMITED, BAD=BAD,
                         check=lambda: list(say["results"]), report=reported.append, graphics=graphics,
                         raid_hidden=lambda line: say["knows_raid"] and "remapped" in line)
    module.reported = reported
    return module


def test_a_working_fit_check_passes_and_shows_its_report(live, monkeypatch):
    module = fitcheck(monkeypatch)
    assert live.main(["check-live-usb.py", "fit-check"]) == 0
    assert module.reported == [[(GOOD, "Wi-Fi")]]
    assert module.read("/sys/anything") == ""
    assert sys.path[0] == live.INSTALLER


@pytest.mark.parametrize(("broken", "said"), [
    ({"results": ()}, "the fit check gave no results or an unknown one: []"),
    ({"results": (("odd", "Disk"),)}, "the fit check gave no results or an unknown one: [('odd', 'Disk')]"),
    ({"knows_raid": False}, "the fit check doesn't know the kernel's message for a disk hidden by the BIOS's RAID "
                            "setting"),
    ({"nvidia": BAD}, "the fit check doesn't take NVIDIA with its open-source driver as fine"),
    ({"both": ""}, "the fit check doesn't say AMD graphics drive the screen next to an NVIDIA chip"),
    ({"no_driver": GOOD}, "the fit check doesn't take a graphics chip with no driver as a problem")])
def test_a_fit_check_that_goes_wrong_fails_with_what_is_wrong(live, monkeypatch, broken, said):
    fitcheck(monkeypatch, broken)
    assert live.main(["check-live-usb.py", "fit-check"]) == said


def test_the_installer_folder_is_added_to_the_path_once(live, monkeypatch):
    fitcheck(monkeypatch)
    live.main(["check-live-usb.py", "fit-check"])
    live.main(["check-live-usb.py", "fit-check"])
    assert sys.path.count(live.INSTALLER) == 1


@pytest.mark.parametrize(("text", "said"), [("print('ok')\n", 0), ("print('ok'\n", "the live welcome window has a "
                                                                                    "syntax error: ")])
def test_the_live_welcome_window_must_parse(live, monkeypatch, text, said):
    welcome = live.tmp / "welcome"
    welcome.write_text(text)
    monkeypatch.setattr(live, "WELCOME", str(welcome))
    result = live.main(["check-live-usb.py", "welcome-syntax"])
    assert result == 0 if said == 0 else result.startswith(said)


def installer(monkeypatch, broken=None):
    """Stand-ins for the installer's toolkit and lists, right but for what broken changes."""
    say = RIGHT_LISTS | (broken or {})
    versions = []
    fake_module(monkeypatch, "gi", require_version=lambda *pair: versions.append(pair))
    for name in ("gi.repository.Adw", "gi.repository.Gtk", "pwquality"):
        fake_module(monkeypatch, name)
    fake_module(monkeypatch, "langtable", parse_locale=lambda t: types.SimpleNamespace(language=t.split("_")[0]))
    fake_module(monkeypatch, "i18n", translations=lambda: list(say["translations"]))
    fake_module(monkeypatch, "data", languages=lambda: [(lang, "name") for lang in say["languages"]],
                keyboards=lambda: ["k"] * say["keyboards"], has_console_keymap=lambda name: name in say["keymaps"],
                timezones=lambda: ["z"] * say["timezones"])
    return versions


def test_the_installer_lists_pass_when_they_come_out_right(live, monkeypatch):
    versions = installer(monkeypatch)
    assert live.main(["check-live-usb.py", "installer-lists"]) == 0
    assert versions == [("Gtk", "4.0"), ("Adw", "1")]


@pytest.mark.parametrize(("broken", "said"), [
    ({"languages": ("de", "en", "fr")}, "the installer's languages are not the ones EvenKeelOS is translated into"),
    ({"keyboards": 499}, "the installer lists too few keyboards"),
    ({"keymaps": ("us",)}, "the keyboards for the disk password are missing"),
    ({"timezones": 8}, "the installer lists too few time zones")])
def test_installer_lists_that_come_out_wrong_fail_with_what_is_wrong(live, monkeypatch, broken, said):
    installer(monkeypatch, broken)
    assert live.main(["check-live-usb.py", "installer-lists"]) == said


@pytest.mark.parametrize("arguments", [["check-live-usb.py"], ["check-live-usb.py", "everything"]])
def test_anything_else_gives_the_usage(live, arguments):
    assert live.main(arguments) == ("usage: check-live-usb.py windows-extensions | guide-hidden | fit-check | "
                                    "welcome-syntax | installer-lists")


def test_it_runs_as_a_program(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["check-live-usb.py"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    assert stopped.value.code.startswith("usage: check-live-usb.py")
