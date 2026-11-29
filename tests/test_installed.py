import functools

import pytest
from evenkeel_os_packages import app_list, common, installed
from package_fakes import Pkg, move_files, stub, watch

RPM_BOX = common.BOXES["rpm"]["name"]
DEB_BOX = common.BOXES["deb"]["name"]
STOP_OK = (False, "", 0)
STOP_CANCELLED = (False, "", 1)
INSTALL = (True, "install", 0)
package = functools.partial(Pkg, evr="0:2")


@pytest.fixture
def screen(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    stub(monkeypatch, installed, host_version="", box_version="", flatpak_installed=False)
    stub(monkeypatch, installed.update_notes, second_copy=lambda pkg, info, text: f"[{text}]")
    return watch(monkeypatch, installed)


def ask_installed(pkg, records=(), title="Foo"):
    app_list.save(list(records))
    return installed.already_installed(pkg, {"apps": {"/a.desktop": "A"}}, title)


def test_nothing_found_goes_on_to_install(screen):
    assert ask_installed(package()) == INSTALL
    assert not screen.asked
    assert not screen.said


def test_system_part_not_in_the_list_says_nothing_to_install(screen, monkeypatch):
    stub(monkeypatch, installed, host_version="0:2")
    assert ask_installed(package()) == STOP_OK
    assert screen.texts() == ["Foo is already part of EvenKeelOS. Nothing to install."]


def test_system_part_from_fedora_says_the_file_is_not_needed(screen, monkeypatch):
    stub(monkeypatch, installed, host_version="0:2")
    record = {"where": "system", "package": "foo", "title": "Foo", "from_fedora": True}
    assert ask_installed(package(), [record]) == STOP_OK
    assert screen.texts() == ["Foo is already installed from Fedora and stays up to date. You don't need this file."]


@pytest.mark.parametrize(("compared", "words"), [(0, "the same version"), (-1, "older than the one installed")])
def test_system_part_same_or_older_file_is_left_alone(screen, monkeypatch, compared, words):
    stub(monkeypatch, installed, host_version="0:2", compare=compared)
    record = {"where": "system", "package": "foo", "title": "Foo"}
    assert ask_installed(package(), [record]) == STOP_OK
    assert screen.texts() == [f"Foo is already installed. This file is {words}."]


@pytest.mark.parametrize(("answer", "expected"), [("ok", (True, "system-update", 0)), (None, STOP_CANCELLED)])
def test_system_part_newer_file_asks_before_updating(screen, monkeypatch, answer, expected):
    stub(monkeypatch, installed, host_version="0:1", compare=1)
    screen.answers = [answer]
    record = {"where": "system", "package": "foo", "title": "Foo"}
    assert ask_installed(package(), [record]) == expected
    assert screen.asked[0][1] == "Update"
    assert "Needs your password and a restart." in screen.asked[0][0]


def test_a_deb_never_looks_at_the_system(screen, monkeypatch):
    def refuse(name):
        raise AssertionError("a .deb is not looked up on the system")
    stub(monkeypatch, installed, host_version=refuse)
    assert ask_installed(package("deb")) == INSTALL


def test_same_version_in_the_box_opens_the_listed_app(screen, monkeypatch):
    opened = []
    stub(monkeypatch, installed, box_version="0:2", compare=0, open_app=lambda entry: opened.append(entry) or True)
    record = {"where": RPM_BOX, "package": "foo", "title": "Listed", "apps": ["x.desktop"]}
    screen.answers = ["ok"]
    assert ask_installed(package(), [record]) == STOP_OK
    assert opened == [record]
    assert screen.asked[0][3] == "Reinstall"
    assert not screen.said


def test_same_version_in_the_box_without_a_listing_opens_the_file_apps(screen, monkeypatch):
    opened = []
    stub(monkeypatch, installed, box_version="0:2", compare=0, open_app=lambda entry: opened.append(entry) or False)
    screen.answers = ["ok"]
    assert ask_installed(package("deb")) == STOP_OK
    assert opened == [{"title": "Foo", "where": DEB_BOX, "apps": ["/a.desktop"]}]
    assert screen.texts() == ["Foo has no window to open. It is a tool other apps use."]


@pytest.mark.parametrize(("answer", "expected"), [("extra", (True, "reinstall", 0)), (None, STOP_CANCELLED)])
def test_same_version_in_the_box_can_be_reinstalled_or_cancelled(screen, monkeypatch, answer, expected):
    stub(monkeypatch, installed, box_version="0:2", compare=0)
    screen.answers = [answer]
    assert ask_installed(package()) == expected


@pytest.mark.parametrize(("case", "button"), [
    ((1, "ok", (True, "update", 0)), "Update"),
    ((1, None, STOP_CANCELLED), "Update"),
    ((-1, "ok", (True, "older", 0)), "Install the older version"),
    ((-1, None, STOP_CANCELLED), "Install the older version"),
])
def test_different_version_in_the_box_asks_before_changing_it(screen, monkeypatch, case, button):
    compared, answer, expected = case
    stub(monkeypatch, installed, box_version="0:1", compare=compared)
    screen.answers = [answer]
    assert ask_installed(package()) == expected
    assert [ask[1] for ask in screen.asked] == [button]


def test_box_version_is_checked_only_when_the_system_has_none(screen, monkeypatch):
    seen = []
    stub(monkeypatch, installed, box_version=lambda kind, name: seen.append((kind, name)) or "")
    assert ask_installed(package("deb", "bar")) == INSTALL
    assert seen == [("deb", "bar")]


@pytest.mark.parametrize(("answer", "expected"), [("ok", STOP_OK), ("extra", INSTALL), (None, STOP_CANCELLED)])
def test_app_from_flathub_can_be_opened_or_the_file_installed_too(screen, monkeypatch, answer, expected):
    opened = []
    stub(monkeypatch, installed, flatpak_installed=True, open_app=lambda entry: opened.append(entry) or True)
    screen.answers = [answer]
    record = {"where": "flathub", "package": "org.foo.Foo", "title": "FOO app"}
    assert ask_installed(package(), [record], title="Foo App") == expected
    assert "already installed from Bazaar" in screen.asked[0][0]
    assert opened == ([record] if answer == "ok" else [])


def test_flathub_record_that_is_no_longer_installed_is_ignored(screen):
    record = {"where": "flathub", "package": "org.foo.Foo", "title": "Foo"}
    assert ask_installed(package(), [record]) == INSTALL
    assert not screen.asked


@pytest.mark.parametrize("copy", [(DEB_BOX, "rpm", "from a .deb file"), (RPM_BOX, "deb", "from an .rpm file")])
@pytest.mark.parametrize(("answer", "expected"), [("ok", STOP_OK), ("extra", INSTALL), (None, STOP_CANCELLED)])
def test_same_app_in_the_other_box_can_be_opened_or_installed_here_too(screen, monkeypatch, copy, answer, expected):
    where, kind, words = copy
    opened = []
    stub(monkeypatch, installed, open_app=lambda entry: opened.append(entry) or True)
    screen.answers = [answer]
    record = {"where": where, "package": "foo", "title": "Foo"}
    assert ask_installed(package(kind), [record]) == expected
    assert words in screen.asked[0][0]
    assert screen.asked[0][3] == "Install it here too"
    assert opened == ([record] if answer == "ok" else [])


def test_record_in_the_same_box_or_with_another_name_is_not_a_copy_elsewhere(screen):
    records = [{"where": RPM_BOX, "package": "other", "title": "Foo"},
               {"where": DEB_BOX, "package": "bar", "title": "Unrelated"},
               {"where": "system", "package": "foo", "title": "Foo"}]
    assert ask_installed(package(), records) == INSTALL
    assert not screen.asked


def test_a_copy_matches_by_the_package_name_as_well_as_the_title(screen):
    screen.answers = [None]
    record = {"where": DEB_BOX, "package": "other", "title": "Foo-Package"}
    assert ask_installed(package(name="foo_package"), [record], title="Something else") == STOP_CANCELLED
