import pytest
from evenkeel_os_packages import app_list, flathub, reading, windows
from package_fakes import FAILED_EXIT, Runs, move_files, stub, watch

APP_ID_LIMIT = 4
SEARCH_HIT_LIMIT = 10


class Flathub:
    """The Flathub web service: answers by address, and notes every request."""

    def __init__(self):
        self.appstream, self.hits, self.asked = {}, {}, []

    def get(self, url, data=None):
        self.asked.append((url, data))
        answer = self.hits[data["query"]] if url.endswith("/search") else self.appstream[url.rsplit("/", 1)[-1]]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def web(monkeypatch):
    service = Flathub()
    monkeypatch.setattr(flathub, "flathub_get", service.get)
    monkeypatch.setattr(flathub.shutil, "which", lambda name: "/usr/bin/flatpak")
    return service


def package(name="brave-browser", ids=()):
    pkg = reading.Package("/x/pkg.rpm")
    pkg.name = name
    pkg.files = [f"/usr/share/applications/{app_id}.desktop" for app_id in ids]
    return pkg


def hit(app_id, name, verified=False):
    return {"app_id": app_id, "name": name, "verification_verified": verified}


def test_without_flatpak_nothing_is_asked(web, monkeypatch):
    monkeypatch.setattr(flathub.shutil, "which", lambda name: None)
    assert flathub.flathub_match(package(ids=["com.brave.Browser"]), {"title": "Brave"}) is None
    assert not web.asked


def test_an_app_id_the_package_names_itself_by_is_looked_up_first(web):
    web.appstream["com.brave.Browser"] = {"id": "com.brave.Browser", "name": "Brave Browser"}
    found = flathub.flathub_match(package(ids=["com.brave.Browser"]), {"title": "Brave"})
    assert found == ("com.brave.Browser", "Brave Browser")
    assert web.asked == [("https://flathub.org/api/v2/appstream/com.brave.Browser", None)]


def test_an_app_id_without_a_name_uses_the_title(web):
    web.appstream["com.brave.Browser"] = {"id": "com.brave.Browser"}
    found = flathub.flathub_match(package(ids=["com.brave.Browser"]), {"title": "Brave"})
    assert found == ("com.brave.Browser", "Brave")


@pytest.mark.parametrize("answer", [None, {}, {"name": "no id"}, OSError("down"), ValueError("not json")])
def test_an_app_id_that_gives_nothing_usable_is_skipped(web, answer):
    web.appstream["com.brave.Browser"] = answer
    web.appstream["org.other.App"] = {"id": "org.other.App", "name": "Other"}
    found = flathub.flathub_match(package(ids=["com.brave.Browser", "org.other.App"]), {"title": "Brave"})
    assert found == ("org.other.App", "Other")
    assert [url for url, _data in web.asked] == ["https://flathub.org/api/v2/appstream/com.brave.Browser",
                                                 "https://flathub.org/api/v2/appstream/org.other.App"]


def test_only_the_first_four_app_ids_are_looked_up(web):
    ids = [f"a.b.App{n}" for n in range(APP_ID_LIMIT + 2)]
    web.appstream = {app_id: {} for app_id in ids}
    web.hits = {"Brave": {"hits": []}, "brave-browser": {"hits": []}}
    assert flathub.flathub_match(package(ids=ids), {"title": "Brave"}) is None
    appstream = [url for url, _data in web.asked if "appstream" in url]
    assert len(appstream) == APP_ID_LIMIT


def test_search_finds_an_app_with_the_same_name(web):
    web.hits = {"Foo": {"hits": [hit("org.x.Other", "Other"), hit("org.foo.Foo", "Foo")]}, "foo": {"hits": []}}
    assert flathub.flathub_match(package("foo"), {"title": "Foo"}) == ("org.foo.Foo", "Foo")


def test_search_finds_an_app_by_the_last_part_of_its_id(web):
    web.hits = {"Foo App": {"hits": [hit("org.foo.FooApp", "Something else")]}, "foo": {"hits": []}}
    assert flathub.flathub_match(package("foo"), {"title": "Foo App"}) == ("org.foo.FooApp", "Something else")


def test_search_asks_for_the_title_and_the_package_name_once_each(web):
    web.hits = {"Brave Web Browser": {"hits": []}, "brave-browser": {"hits": []}}
    assert flathub.flathub_match(package(), {"title": "Brave Web Browser"}) is None
    assert web.asked == [("https://flathub.org/api/v2/search", {"query": "Brave Web Browser"}),
                         ("https://flathub.org/api/v2/search", {"query": "brave-browser"})]


def test_search_asks_once_when_the_title_is_the_package_name(web):
    web.hits = {"foo": {"hits": []}}
    flathub.flathub_match(package("foo"), {"title": "foo"})
    assert len(web.asked) == 1


def test_search_keeps_the_first_ten_hits_of_each_query(web):
    many = [hit(f"org.x.App{n}", f"App {n}") for n in range(SEARCH_HIT_LIMIT)] + [hit("org.foo.Foo", "Foo")]
    web.hits = {"Foo": {"hits": many}, "foo": {"hits": []}}
    assert flathub.flathub_match(package("foo"), {"title": "Foo"}) is None


def test_a_hit_seen_in_both_searches_counts_once(web):
    web.hits = {"Brave": {"hits": [hit("com.brave.Browser", "Brave Web Browser", verified=True)]},
                "brave-browser": {"hits": [hit("com.brave.Browser", "Brave Web Browser", verified=True)]}}
    assert flathub.flathub_match(package(), {"title": "Brave"}) == ("com.brave.Browser", "Brave Web Browser")


@pytest.mark.parametrize("answer", [OSError("down"), ValueError("not json")])
def test_a_search_that_fails_is_skipped_and_the_other_one_still_counts(web, answer):
    web.hits = {"Foo": answer, "foo": {"hits": [hit("org.foo.Foo", "Foo")]}}
    assert flathub.flathub_match(package("foo"), {"title": "Foo"}) == ("org.foo.Foo", "Foo")


def test_a_search_answer_with_no_hits_gives_no_match(web):
    web.hits = {"Foo": {}, "foo": {"hits": []}}
    assert flathub.flathub_match(package("foo"), {"title": "Foo"}) is None


def test_a_looser_name_matches_only_a_verified_app(web):
    web.hits = {"Brave Web Browser": {"hits": [hit("io.y.Brave", "Brave")]}, "brave-browser": {"hits": []}}
    assert flathub.flathub_match(package(), {"title": "Brave Web Browser"}) is None
    web.hits["Brave Web Browser"] = {"hits": [hit("io.y.Brave", "Brave", verified=True)]}
    assert flathub.flathub_match(package(), {"title": "Brave Web Browser"}) == ("io.y.Brave", "Brave")


def test_a_looser_match_by_the_id_ending_needs_a_verified_app(web):
    web.hits = {"Foo Client": {"hits": [hit("org.x.Foo", "Different", verified=True)]}, "foo-client": {"hits": []}}
    assert flathub.flathub_match(package("foo-client"), {"title": "Foo Client"}) == ("org.x.Foo", "Different")


def test_an_exact_name_wins_over_an_earlier_verified_loose_one(web):
    web.hits = {"Brave Web Browser": {"hits": [hit("io.y.Brave", "Brave", verified=True),
                                               hit("com.brave.Browser", "Brave Web Browser")]},
                "brave-browser": {"hits": []}}
    found = flathub.flathub_match(package(), {"title": "Brave Web Browser"})
    assert found == ("com.brave.Browser", "Brave Web Browser")


def test_a_hit_without_an_id_or_name_matches_nothing(web):
    web.hits = {"Foo": {"hits": [{"name": ""}, {}]}, "foo": {"hits": []}}
    assert flathub.flathub_match(package("foo"), {"title": "Foo"}) is None


@pytest.fixture
def installs(monkeypatch, tmp_path):
    """Installing from Flathub: the progress runs are noted, and a run works unless it is told to fail."""
    move_files(monkeypatch, tmp_path)
    state = Runs()
    stub(monkeypatch, windows, run_steps=state.run_steps, failed=state.failed)
    state.screen = watch(monkeypatch, flathub)
    return state


def test_an_app_is_installed_from_flathub_and_listed_with_a_note_of_how_it_updates(installs):
    assert flathub.install("org.x.Foo", "Foo") == 0
    assert installs.runs == [("Installing Foo from Flathub.",
                              [["flatpak", "install", "--system", "-y", "--noninteractive", "flathub", "org.x.Foo"]])]
    assert app_list.load() == [{"title": "Foo", "package": "org.x.Foo", "where": "flathub"}]
    assert installs.screen.notified == ["Foo is installed."]
    assert installs.screen.texts()[0].startswith("Foo is installed. Find it in Show Apps.\n\n")


def test_an_app_installed_without_a_summary_is_listed_and_noted_but_not_announced_in_a_window(installs):
    assert flathub.install_without_summary("org.x.Foo", "Foo") == 0
    assert app_list.load() == [{"title": "Foo", "package": "org.x.Foo", "where": "flathub"}]
    assert installs.screen.notified == ["Foo is installed."]
    assert not installs.screen.said


@pytest.mark.parametrize("install", [flathub.install, flathub.install_without_summary])
def test_an_install_that_fails_says_what_failed_and_lists_nothing(installs, install):
    installs.run_results = [False]
    assert install("org.x.Foo", "Foo") == FAILED_EXIT
    assert installs.failed_names() == ["Installing Foo"]
    assert not app_list.load()
    assert not installs.screen.said
