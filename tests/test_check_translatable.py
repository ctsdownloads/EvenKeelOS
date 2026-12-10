"""The check that screen text goes through translation: here, its shell part."""
import evenkeel_os_ui
import pytest

translatable = evenkeel_os_ui.load_program("build_files/check-translatable.py", "check_translatable")


@pytest.fixture
def script(tmp_path, monkeypatch):
    """A shell program in a stand-in repository, and what the check says about it."""
    monkeypatch.setattr(translatable, "ROOT", tmp_path)

    def checked(text):
        path = tmp_path / "tool"
        path.write_text(text)
        return translatable.shell(path)
    return checked


@pytest.mark.parametrize("line", ['[ -d x ] || { gettext "Not found."; echo; exit 1; }',
                                  'if x; then gettext "Done."; fi', 'if x; then :; else gettext "Done."; fi'])
def test_a_gettext_the_translators_never_see_is_found(script, line):
    assert script(line + "\n") == ["tool:1: the translators never see this gettext; "
                                   "write printf '%s\\n' \"$(gettext \"...\")\" instead"]


@pytest.mark.parametrize("line", ['[ -d x ] || { printf \'%s\\n\' "$(gettext "Not found.")"; exit 1; }',
                                  'gettext "Updating the system."; echo', 'x && gettext "Done."'])
def test_a_gettext_the_translators_see_passes(script, line):
    assert script(line + "\n") == []


def test_words_for_a_window_without_gettext_are_found(script):
    assert script('zenity --info --text="Hello there."\n') == ["tool:1: text on screen without _() or gettext"]
