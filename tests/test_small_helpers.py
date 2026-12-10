"""Small helpers: accent-icons, appearance, flatpak-languages, language-follow and updates-pause-check."""
import datetime
import os
import runpy
import sys
import types

import pytest
from shell_stand_ins import BUILD_FILES

ACCENT_ICONS = BUILD_FILES / "evenkeel-os-accent-icons"
APPEARANCE = BUILD_FILES / "evenkeel-os-appearance"
FLATPAK_LANGUAGES = BUILD_FILES / "evenkeel-os-flatpak-languages"
LANGUAGE_FOLLOW = BUILD_FILES / "evenkeel-os-language-follow"
PAUSE_CHECK = BUILD_FILES / "evenkeel-os-updates-pause-check"
SCHEMA = "org.gnome.desktop.interface"


@pytest.fixture
def icons(box):
    """Runs accent-icons with a gsettings that keeps its values in files; gives set_accent(theme, accent, *args)."""
    box.stand_in("gsettings", """
case $1 in
  get) printf "'%s'\\n" "$(cat "$FAKE/$3")" ;;
  set) printf '%s' "$4" > "$FAKE/$3" ;;
  monitor) [ ! -e "$FAKE/later-accent" ] || mv "$FAKE/later-accent" "$FAKE/accent-color"; echo "accent-color: x" ;;
esac""")
    (box.root / "themes").mkdir()
    program = box.program(ACCENT_ICONS, {"/usr/share/icons": box.root / "themes"})

    def set_accent(theme, accent, *args, installed=("Adwaita-red", "Adwaita-teal"), later=None):
        (box.root / "icon-theme").write_text(theme)
        (box.root / "accent-color").write_text(accent)
        for name in installed:
            (box.root / "themes" / name).mkdir(exist_ok=True)
            (box.root / "themes" / name / "index.theme").touch()
        if later:
            (box.root / "later-accent").write_text(later)
        done = box.execute(program, *args, FAKE=str(box.root))
        return done, [call for call in box.calls() if call.startswith("gsettings set")]
    return set_accent


@pytest.mark.parametrize(("theme", "accent", "expected"), [
    ("Adwaita", "red", "Adwaita-red"),
    ("Adwaita-red", "teal", "Adwaita-teal"),
    ("Adwaita-teal", "blue", "Adwaita"),
    ("Adwaita-red", "orange", "Adwaita"),
])
def test_the_folder_icons_follow_the_accent_color(icons, theme, accent, expected):
    done, sets = icons(theme, accent, "--once")
    assert done.returncode == 0
    assert sets == [f"gsettings set {SCHEMA} icon-theme {expected}"]


@pytest.mark.parametrize(("theme", "expected"), [("Adwaita-red", [f"gsettings set {SCHEMA} icon-theme Adwaita"]),
                                                  ("Adwaita", [])])
def test_blue_is_the_plain_icons_even_when_a_blue_folder_is_installed(icons, theme, expected):
    done, sets = icons(theme, "blue", "--once", installed=("Adwaita-blue", "Adwaita-red"))
    assert done.returncode == 0
    assert sets == expected


@pytest.mark.parametrize(("theme", "accent"), [("Adwaita-red", "red"), ("Adwaita", "blue"), ("Papirus", "red")])
def test_icons_that_already_match_or_were_chosen_by_the_person_are_left_alone(icons, theme, accent):
    assert icons(theme, accent, "--once")[1] == []


def test_a_new_accent_color_changes_the_icons_while_watching(icons):
    done, sets = icons("Adwaita-red", "red", later="teal")
    assert done.returncode == 0
    assert sets == [f"gsettings set {SCHEMA} icon-theme Adwaita-teal"]


@pytest.fixture
def appearance(monkeypatch):
    """Runs the appearance program on a stand-in module; gives apply_appearance(arguments)."""
    def apply_appearance(arguments, applied=True):
        calls = []

        def apply(state, login):
            calls.append(f"apply {state} login={login}")
            return applied
        module = types.SimpleNamespace(load=lambda: calls.append("load") or "state", apply=apply,
                                       save=lambda state: calls.append(f"save {state}"))
        monkeypatch.setitem(sys.modules, "evenkeel_os_appearance", module)
        monkeypatch.setattr(sys, "path", list(sys.path))
        main = runpy.run_path(str(APPEARANCE), run_name="program")["main"]
        return main(["evenkeel-os-appearance", *arguments]), calls
    return apply_appearance


def test_apply_changes_the_look_and_remembers_it(appearance):
    assert appearance(["apply"]) == (0, ["load", "apply state login=False", "save state"])


def test_apply_at_login_says_so(appearance):
    assert appearance(["apply", "--login"]) == (0, ["load", "apply state login=True", "save state"])


def test_nothing_is_saved_when_nothing_changed(appearance):
    assert appearance(["apply"], applied=False) == (0, ["load", "apply state login=False"])


@pytest.mark.parametrize("arguments", [[], ["apply", "now"], ["apply", "--login", "x"], ["login"], ["--login"]])
def test_other_arguments_get_the_usage_line_and_change_nothing(appearance, capsys, arguments):
    assert appearance(arguments) == (2, [])
    assert capsys.readouterr().err == "usage: evenkeel-os-appearance apply [--login]\n"


@pytest.fixture
def languages(box):
    """Runs flatpak-languages with the languages given; gives collect_languages(accounts, locale, refs)."""
    box.stand_in("flatpak", '[ "$1" = list ] && { [ -z "$LIST_FAILS" ] && printf "%s" "$REFS"; exit; }; '
                 '[ -z "$UPDATE_FAILS" ]')
    (box.root / "users").mkdir()
    swaps = {"/var/lib/AccountsService/users": box.root / "users", "/etc/locale.conf": box.root / "locale.conf",
             "/var/lib/evenkeel-os/flatpak-languages": box.root / "state" / "languages"}
    program = box.program(FLATPAK_LANGUAGES, swaps)

    def collect_languages(accounts=(), locale=None, refs="", **env):
        for number, text in enumerate(accounts):
            (box.root / "users" / f"user{number}").write_text(f"[User]\nLanguage={text}\nXSession=gnome\n")
        if locale:
            (box.root / "locale.conf").write_text(f"LANG={locale}\n")
        return box.execute(program, REFS=refs, **env)
    return collect_languages


REFS = ("runtime/org.gnome.Platform.Locale/x86_64/48\napp/org.example.App/x86_64/stable\n"
        "runtime/org.example.App.Locale/x86_64/stable\napp/org.example.NoLocale/x86_64/stable\n")
UPDATE = ("flatpak update --system --noninteractive runtime/org.gnome.Platform.Locale/x86_64/48 "
          "runtime/org.example.App.Locale/x86_64/stable")


def test_a_newly_picked_language_updates_only_the_translation_packages(box, languages):
    done = languages(["de_DE.UTF-8", "en_US.UTF-8"], "de_DE.UTF-8", REFS)
    assert done.returncode == 0
    assert box.calls() == ["flatpak list --system --columns=ref", UPDATE]
    assert (box.root / "state" / "languages").read_text() == "de_DE.UTF-8 en_US.UTF-8 \n"


def test_the_same_languages_are_not_fetched_twice(box, languages):
    languages(["de_DE.UTF-8"], refs=REFS)
    box.log.unlink()
    assert languages(["de_DE.UTF-8"], refs=REFS).returncode == 0
    assert box.calls() == []
    languages(["fr_FR.UTF-8"], refs=REFS)
    assert box.calls() == ["flatpak list --system --columns=ref", UPDATE]


def test_no_translation_packages_means_no_update_but_the_language_is_still_noted(box, languages):
    assert languages(["de_DE.UTF-8"], refs="app/org.example.App/x86_64/stable\n").returncode == 0
    assert box.calls() == ["flatpak list --system --columns=ref"]
    assert (box.root / "state" / "languages").read_text() == "de_DE.UTF-8 \n"


def test_a_computer_with_no_language_files_is_noted_as_such(box, languages):
    assert languages().returncode == 0
    assert (box.root / "state" / "languages").read_text() == "\n"


@pytest.mark.parametrize("failing", ["LIST_FAILS", "UPDATE_FAILS"])
def test_a_failed_fetch_is_not_remembered_so_it_is_tried_again(box, languages, failing):
    done = languages(["de_DE.UTF-8"], refs=REFS, **{failing: "yes"})
    assert done.returncode != 0
    assert not (box.root / "state" / "languages").exists()


@pytest.fixture
def follow(box):
    """Runs language-follow; gives follow_language(*args, language=..., **env)."""
    box.stand_in("gdbus", """
case $1 in
  call) cat "$REPLY" 2>/dev/null ;;
  monitor) [ ! -e "$LATER" ] || mv "$LATER" "$REPLY"; echo "changed" ;;
esac""")
    box.stand_in("gsettings")
    box.stand_in("pgrep", '[ -n "$BAZAAR_RUNNING" ]')
    program = box.program(LANGUAGE_FOLLOW, {"/etc/locale.conf": box.root / "locale.conf"})
    (box.root / "state").mkdir()
    (box.root / "cache" / "io.github.kolunmi.Bazaar").mkdir(parents=True)

    def follow_language(*args, language="en_US.UTF-8", later=None, **env):
        if language:
            (box.root / "reply").write_text(f"(<'{language}'>,)\n")
        if later:
            (box.root / "later").write_text(f"(<'{later}'>,)\n")
        return box.execute(program, *args, XDG_STATE_HOME=str(box.root / "state"),
                           XDG_CACHE_HOME=str(box.root / "cache"), REPLY=str(box.root / "reply"),
                           LATER=str(box.root / "later"), **env)
    return follow_language


RESET = "gsettings reset org.gnome.system.locale region"
START_AND_CHANGE = 2
MARKS = "state/evenkeel-os"
BAZAAR = "cache/io.github.kolunmi.Bazaar"


def reset_count(box):
    return box.calls().count(RESET)


def test_a_new_language_resets_the_formats_once_and_is_remembered(box, follow):
    assert follow().returncode == 0
    assert reset_count(box) == 1
    assert (box.root / MARKS / "language").read_text() == "en_US.UTF-8\n"


def test_a_language_change_while_watching_resets_the_formats_again(box, follow):
    follow(later="de_DE.UTF-8")
    assert reset_count(box) == START_AND_CHANGE
    assert (box.root / MARKS / "language").read_text() == "de_DE.UTF-8\n"


def test_the_language_already_followed_is_not_reset_again(box, follow):
    (box.root / MARKS).mkdir()
    (box.root / MARKS / "language").write_text("en_US.UTF-8\n")
    assert follow().returncode == 0
    assert reset_count(box) == 0


def test_an_unreadable_language_resets_nothing(box, follow):
    follow(language=None)
    assert reset_count(box) == 0
    assert not (box.root / MARKS).exists()


def test_a_new_language_clears_bazaars_old_copy_at_login(box, follow):
    assert follow("bazaar").returncode == 0
    assert not (box.root / BAZAAR).exists()
    assert (box.root / MARKS / "bazaar-language").read_text() == "en_US.UTF-8\n"


def test_bazaars_copy_is_kept_while_the_language_is_the_same(box, follow):
    (box.root / MARKS).mkdir()
    (box.root / MARKS / "bazaar-language").write_text("en_US.UTF-8\n")
    follow("bazaar")
    assert (box.root / BAZAAR).exists()


def test_bazaars_copy_is_kept_while_another_session_is_using_it(box, follow):
    follow("bazaar", BAZAAR_RUNNING="yes")
    assert (box.root / BAZAAR).exists()
    assert not (box.root / MARKS / "bazaar-language").exists()
    assert box.calls()[-1] == f"pgrep -u {os.getuid()} -x bazaar-daemon"


@pytest.mark.parametrize("line", ['LANG="de_DE.UTF-8"', "LANG=de_DE.UTF-8"])
def test_the_computers_language_is_used_when_the_account_has_none(box, follow, line):
    (box.root / "locale.conf").write_text(f"LC_X=1\n{line}\n")
    follow("bazaar", language=None)
    assert (box.root / MARKS / "bazaar-language").read_text() == "de_DE.UTF-8\n"


def test_no_language_anywhere_leaves_bazaar_alone(box, follow):
    follow("bazaar", language=None)
    assert (box.root / BAZAAR).exists()


@pytest.fixture
def pause(box):
    """Runs updates-pause-check with the pause file holding the text given; gives check_pause(text) -> process."""
    file = box.root / "paused-until"
    program = box.program(PAUSE_CHECK, {"/var/lib/evenkeel-os/updates-paused-until": file})

    def check_pause(text=None):
        file.unlink(missing_ok=True)
        if text is not None:
            file.write_text(text)
        return box.execute(program), file
    return check_pause


NOW = int(datetime.datetime.now(datetime.UTC).timestamp())
HOUR = 3600
CLOCK = 1_800_000_000     # the time the pause check sees in the boundary test


def test_no_pause_lets_the_update_run(pause):
    done, file = pause()
    assert (done.returncode, done.stdout, file.exists()) == (0, "", False)


def test_a_pause_still_on_skips_the_update_and_says_until_when(pause):
    until = NOW + 3 * 24 * HOUR
    day = datetime.datetime.fromtimestamp(until, datetime.UTC)
    done, file = pause(f"{until}\n")
    assert done.returncode == 1
    assert done.stdout == f"Automatic updates are paused until {day:%A}, {day:%B} {day.day} after an undo.\n"
    assert file.read_text() == f"{until}\n"


@pytest.mark.parametrize(("offset", "code", "kept"), [(0, 0, False), (1, 1, True)])
def test_a_pause_ends_at_the_second_it_names(box, pause, offset, code, kept):
    box.stand_in("date", f'[ "$1" = "+%s" ] && echo {CLOCK} || PATH=/usr/bin:/bin exec date "$@"')
    done, file = pause(str(CLOCK + offset))
    assert (done.returncode, file.exists()) == (code, kept)


@pytest.mark.parametrize("text", [str(NOW - HOUR), str(NOW - 1), "", "soon", "12abc"])
def test_a_pause_that_ended_or_is_unreadable_is_dropped_and_the_update_runs(pause, text):
    done, file = pause(text)
    assert (done.returncode, done.stdout, file.exists()) == (0, "", False)
