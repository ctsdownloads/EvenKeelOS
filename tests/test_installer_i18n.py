"""The installer's words in the chosen language, read from real translation files."""
import gettext
import locale

import pytest
from shell_stand_ins import REAL_POPEN

GERMAN = "de_DE.UTF-8"
ENGLISH = "en_US.UTF-8"
GERMAN_NAME_OF_KEYBOARD = "Deutsch (ohne Akzenttasten)"


def translation_file(path, words):
    """A compiled translation (.mo) of the given words, made by msgfmt as the build makes them."""
    source = path.with_suffix(".po")
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text('msgid ""\nmsgstr "Content-Type: text/plain; charset=UTF-8\\n"\n' +
                      "".join(f'\nmsgid "{english}"\nmsgstr "{said}"\n' for english, said in words.items()))
    with REAL_POPEN(["msgfmt", "-o", str(path), str(source)]) as msgfmt:
        assert msgfmt.wait() == 0


@pytest.fixture
def words(installer, monkeypatch, tmp_path):
    """German translations of the installer's own words and of the keyboard layout names, in a made-up folder."""
    translation_file(tmp_path / "de_DE.UTF-8/LC_MESSAGES/evenkeel-os.mo", {"Welcome": "Willkommen"})
    translation_file(tmp_path / "de_DE.UTF-8/LC_MESSAGES/xkeyboard-config.mo",
                     {"German (no dead keys)": GERMAN_NAME_OF_KEYBOARD})
    monkeypatch.setattr(gettext, "_default_localedir", str(tmp_path))
    installer.i18n._xkb.cache_clear()
    yield installer.i18n
    installer.i18n._xkb.cache_clear()


def test_the_installer_speaks_the_chosen_language(words):
    assert words._("Welcome") == "Welcome"
    words.use(GERMAN)
    assert words._("Welcome") == "Willkommen"


def test_a_language_with_no_translation_stays_in_english(words):
    words.use(GERMAN)
    words.use("xx_XX.UTF-8")
    assert words._("Welcome") == "Welcome"


def test_a_keyboard_layout_is_named_in_the_installers_language(words):
    assert words.keyboard("German (no dead keys)") == "German (no dead keys)"
    words.use(GERMAN)
    assert words.keyboard("German (no dead keys)") == GERMAN_NAME_OF_KEYBOARD
    assert words.keyboard("Layout with no translation") == "Layout with no translation"


def test_a_place_is_named_in_the_installers_language_without_underscores(words):
    german_names = {"America/Argentina/Buenos_Aires": "Amerika/Buenos_Aires"}
    words.langtable.timezone_name = lambda **ask: (
        german_names.get(ask["timezoneId"], "") if ask["languageIdQuery"] == GERMAN else "")
    words.use(GERMAN)
    assert words.place("America/Argentina/Buenos_Aires") == "Amerika/Buenos Aires"
    assert words.place("Nowhere/Made_Up") == "Nowhere/Made Up"


def test_a_place_in_english_is_the_zone_with_spaces(words):
    words.use(ENGLISH)
    assert words.place("America/New_York") == "America/New York"


def test_a_number_uses_the_decimal_mark_of_the_installers_language(words):
    before = locale.setlocale(locale.LC_NUMERIC)
    try:
        locale.setlocale(locale.LC_NUMERIC, GERMAN)
    except locale.Error:
        pytest.skip("German is not installed on this computer")
    finally:
        locale.setlocale(locale.LC_NUMERIC, before)
    words.use(GERMAN)
    assert words.number(1.5, 1) == "1,5"
    assert locale.setlocale(locale.LC_NUMERIC) == before


def test_a_number_in_a_language_this_computer_lacks_keeps_the_plain_decimal_point(words):
    words.use("xx_XX.UTF-8")
    assert words.number(1.5, 2) == "1.50"
