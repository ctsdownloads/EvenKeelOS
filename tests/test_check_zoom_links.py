import dataclasses

import pytest

import evenkeel_os_ui
from evenkeel_os_packages import zoom

PAGE = "https://zoom.us/wc/join/123456789?pwd=p"
CHROME = ["flatpak", "run", "com.google.Chrome"]
FAILED = "ERROR: Zoom links don't open the right way:"
WRONG_ADDRESS = "https://example.invalid/wrong"


@pytest.fixture
def load_check(monkeypatch):
    """Loads the Zoom check, which runs it; the Zoom code it changes is put back after the test."""
    for name in ("CHOICE", "ZOOM_APP", "chrome_command", "ask", "flathub", "launch"):
        monkeypatch.setattr(zoom, name, getattr(zoom, name))
    return lambda: evenkeel_os_ui.load_program("build_files/check-zoom-links.py", "check_zoom_links")


def test_the_check_passes_and_says_how_many_links_and_situations_it_covered(load_check, capsys):
    check = load_check()
    assert capsys.readouterr().out == (f"Zoom links open the right web address ({len(check.CASES)} kinds of link) "
                                       f"the right way ({len(check.FLOWS)} situations)\n")


def test_a_situation_with_nothing_given_is_no_chrome_no_choice_and_an_install_offer(load_check):
    assert dataclasses.asdict(load_check().Situation()) == {"chrome": None, "choice": None, "answer": None,
                                                     "may_install": True, "zoom_app": False}


def test_a_situation_cannot_be_changed_after_it_is_made(load_check):
    situation = load_check().Situation()
    with pytest.raises(dataclasses.FrozenInstanceError):
        situation.chrome = CHROME


def test_a_link_that_becomes_the_wrong_web_address_fails_the_check_and_names_the_link(load_check, monkeypatch):
    monkeypatch.setattr(zoom, "web_address", lambda link: WRONG_ADDRESS)
    with pytest.raises(SystemExit) as stopped:
        load_check()
    message = stopped.value.code
    assert message.startswith(FAILED)
    assert f"  gave {WRONG_ADDRESS}\n  want https://zoom.us/wc/join/9876543210?pwd=abcDEF123" in message


def test_a_situation_that_opens_nothing_fails_the_check_and_names_the_situation(load_check, monkeypatch):
    monkeypatch.setattr(zoom, "open_link", lambda link, may_install: None)
    with pytest.raises(SystemExit) as stopped:
        load_check()
    assert f"Chrome installed: gave (None, False, ''), want ({CHROME + [PAGE]}, False, '')" in stopped.value.code
