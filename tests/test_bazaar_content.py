"""Bazaar's Curated tab (build_files/bazaar-content.yaml): every language, app IDs, and the banner; its hidden apps."""
import re
from pathlib import Path

import pytest
import yaml
from shell_stand_ins import BUILD_FILES

ROOT = Path(__file__).resolve().parent.parent
CONTENT = BUILD_FILES / "bazaar-content.yaml"
BUILD = (BUILD_FILES / "build.sh").read_text(encoding="utf-8")
LANGUAGES = set((ROOT / "po" / "LINGUAS").read_text(encoding="utf-8").split())
ROWS = yaml.safe_load(CONTENT.read_text(encoding="utf-8"))["rows"]
SECTIONS = [row["section"] for row in ROWS if "section" in row]
BANNERS = [row["banner"] for row in ROWS if "banner" in row]
# A Flatpak app ID: at least three dot-separated parts of letters, digits, _ and -, not starting with a digit.
APP_ID = re.compile(r"[A-Za-z_][\w-]*(\.[A-Za-z_][\w-]*){2,}")


def fallbacks(code):
    """The other codes a person with this language matches too, sr_RS@latin -> sr_RS, sr@latin, sr."""
    language, _, modifier = code.partition("@")
    short = language.split("_")[0]
    found = [language, f"{short}@{modifier}", short] if modifier else [short]
    return [c for c in dict.fromkeys(found) if c != code]


def test_the_banner_comes_first_and_there_is_one():
    assert "banner" in ROWS[0]
    assert len(BANNERS) == 1


@pytest.mark.parametrize("section", SECTIONS, ids=lambda s: s["title"]["en"])
def test_every_section_title_is_in_every_language_and_in_english(section):
    assert not LANGUAGES - set(section["title"]), "add these languages to the title"
    assert section["title"]["en"]


@pytest.mark.parametrize("section", SECTIONS, ids=lambda s: s["title"]["en"])
def test_a_regional_title_comes_before_the_titles_it_falls_back_to(section):
    """Bazaar takes the first key in the file the person's language matches, so sr would hide sr@latin if first."""
    order = list(section["title"])
    hidden = [(code, other) for code in order for other in fallbacks(code)
              if other in order and order.index(other) < order.index(code)]
    assert not hidden


def test_every_app_is_a_real_looking_app_id_and_listed_once():
    apps = [app for section in SECTIONS for app in section["appids"]["list"]]
    assert all(section["appids"]["list"] for section in SECTIONS)
    assert [app for app in apps if not APP_ID.fullmatch(app)] == []
    assert len(apps) == len(set(apps))


def test_the_list_settings_and_hidden_apps_go_where_this_bazaar_reads_them():
    assert ('for f in content main blocklist; do install -Dm644 "/ctx/bazaar-$f.yaml" '
            '"/usr/share/ublue-os/bazaar/$f.yaml"; done') in BUILD
    assert "/usr/share/ublue-os/bazaar/{content,main,blocklist}.yaml" in BUILD


def test_bazaar_hides_the_unofficial_teams_app():
    main = yaml.safe_load((BUILD_FILES / "bazaar-main.yaml").read_text())
    assert main == {"yaml-blocklist-paths": ["/usr/share/ublue-os/bazaar/blocklist.yaml"]}
    hidden = yaml.safe_load((BUILD_FILES / "bazaar-blocklist.yaml").read_text())
    assert hidden == {"blocklists": [{"priority": 0, "block": ["com.github.IsmaelMartinez.teams_for_linux"]}]}


@pytest.mark.parametrize("style", ["light", "dark"])
def test_each_banner_picture_is_in_the_repo_and_the_build_installs_it_where_the_list_points(style):
    image = BANNERS[0]["image"]
    shown = image[f"{style}-uri"].removeprefix("file://")
    picture = BUILD_FILES / "branding" / f"bazaar-banner-{style}.png"
    assert picture.read_bytes().startswith(b"\x89PNG")
    assert f"install -Dm644 /ctx/branding/{picture.name} {shown}" in BUILD
    assert image["alt"]


@pytest.mark.parametrize(("code", "others"), [("sr_RS@latin", ["sr_RS", "sr@latin", "sr"]), ("sr@latin", ["sr"]),
                                              ("pt_BR", ["pt"]), ("de", [])])
def test_a_language_falls_back_to_the_codes_glib_also_lists(code, others):
    assert fallbacks(code) == others
