import tarfile

import pytest
from evenkeel_os_packages import app_list, boxes, common, launchers, reading, targets
from package_fakes import FAILED_EXIT, move_files, stub, watch

RPM_BOX = common.BOXES["rpm"]["name"]
DEB_BOX = common.BOXES["deb"]["name"]
IMAGE_MB = 300
APP_COUNT = 2


def test_installing_a_package_name_in_the_fedora_box_is_one_dnf_step():
    assert boxes.install_steps("rpm", "Foo", "foo") == [
        ("Installing Foo", boxes.in_box(RPM_BOX, "sudo", "dnf", "-y", "install", "foo"))]


def test_installing_in_the_ubuntu_box_updates_the_list_first():
    steps = boxes.install_steps("deb", "Foo", "foo")
    assert steps == [
        ("Getting Ubuntu's list of packages", boxes.in_box(DEB_BOX, "sudo", "apt-get", "update")),
        ("Installing Foo", boxes.in_box(DEB_BOX, "sudo", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get",
                                        "install", "-y", "foo"))]


def test_the_step_name_can_be_changed():
    steps = boxes.install_steps("rpm", "Foo", "foo", "Updating {title}")
    assert steps[0][0] == "Updating Foo"


def test_the_package_tools_can_be_given_their_own_words():
    verbs = common.Verbs(dnf="downgrade", apt=("--allow-downgrades", "--reinstall"))
    rpm = boxes.install_steps("rpm", "Foo", "foo", verbs=verbs)
    deb = boxes.install_steps("deb", "Foo", "foo", verbs=verbs)
    assert rpm[0][1][-2:] == ["downgrade", "foo"]
    assert deb[1][1][-3:] == ["--allow-downgrades", "--reinstall", "foo"]


def test_the_plain_install_words_are_dnf_install_and_no_extra_apt_options():
    plain = common.PLAIN_INSTALL
    assert (plain.dnf, plain.apt) == ("install", ())


class Rebuild:
    """The box rebuild: each tool answers as told, and every call is noted."""

    def __init__(self):
        self.calls, self.setup_ok, self.box_install_codes = [], True, {}
        self.read_errors = {}

    def read_package(self, path):
        if path in self.read_errors:
            raise self.read_errors[path]
        return type("Pkg", (), {"path": path})()

    def setup_box(self, kind, size, again=False):
        self.calls.append(("setup", size, again))
        return self.setup_ok

    def box_install(self, pkg, info, title, **options):
        self.calls.append(("install", title, options))
        return self.box_install_codes.get(title, 0)


@pytest.fixture
def rebuild(monkeypatch, tmp_path, commands):
    move_files(monkeypatch, tmp_path)
    state = Rebuild()
    commands.answer("distrobox", "rm", returncode=0)
    stub(monkeypatch, boxes, image_size=IMAGE_MB, setup_box=state.setup_box)
    stub(monkeypatch, launchers, unexport=lambda entry: state.calls.append(("unexport", entry["title"])))
    stub(monkeypatch, reading, read_package=state.read_package, classify=lambda pkg: {"classified": pkg.path})
    stub(monkeypatch, targets, box_install=state.box_install)
    state.screen = watch(monkeypatch, boxes)
    state.tmp_path = tmp_path
    return state


def listed(rebuild, *entries):
    files = []
    for entry in entries:
        record = {"where": RPM_BOX, **entry}
        if entry.get("file") is True:
            record["file"] = str(rebuild.tmp_path / f"{entry['package']}.rpm")
            (rebuild.tmp_path / f"{entry['package']}.rpm").write_text("kept")
        files.append(record)
    app_list.save(files)
    return files


def test_a_repair_asks_with_the_apps_that_will_be_put_back(rebuild):
    listed(rebuild, {"package": "a", "title": "A"}, {"package": "b", "title": "B"})
    rebuild.screen.answers = [None]
    assert boxes.repair("rpm") == FAILED_EXIT
    question = rebuild.screen.asked[0]
    assert question[0] == ("The Fedora box is not working.\n\n"
                                f"Repair: rebuilds it (downloads about {IMAGE_MB} MB) and puts back its apps: A, B.\n\n"
                                "Your files are not touched. Anything added to the box another way is not put back.")
    assert question[1] == "Repair"
    assert rebuild.calls == []


@pytest.mark.parametrize("size", [0, None])
def test_a_repair_with_nothing_to_download_leaves_the_size_out(rebuild, monkeypatch, size):
    stub(monkeypatch, boxes, image_size=size)
    rebuild.screen.answers = [None]
    boxes.repair("rpm", why="Repair the Fedora box?")
    expected = "Repair the Fedora box?\n\nRepair: rebuilds it and puts back its apps: none."
    assert rebuild.screen.asked[0][0].startswith(expected)


def test_a_repair_that_was_confirmed_already_does_not_ask_again(rebuild):
    assert boxes.repair("rpm", confirm=False) == 0
    assert not rebuild.screen.asked


def test_the_box_is_removed_and_made_again_before_anything_is_put_back(rebuild, commands):
    listed(rebuild, {"package": "a", "title": "A", "file": True}, {"package": "b", "title": "B", "file": True})
    rebuild.screen.answers = ["ok"]
    assert boxes.repair("rpm") == 0
    assert commands.ran == [["distrobox", "rm", "--force", RPM_BOX]]
    assert [call[0] for call in rebuild.calls] == ["unexport", "unexport", "setup", "install", "install"]
    assert rebuild.calls[2] == ("setup", IMAGE_MB, True)
    assert rebuild.calls[3:] == [("install", "A", {"quiet": True}), ("install", "B", {"quiet": True})]


def test_a_box_that_cannot_be_made_again_stops_the_repair(rebuild):
    listed(rebuild, {"package": "a", "title": "A", "file": True})
    rebuild.setup_ok = False
    assert boxes.repair("rpm", confirm=False) == FAILED_EXIT
    assert not [call for call in rebuild.calls if call[0] == "install"]
    assert not rebuild.screen.said


def test_every_app_put_back_is_named_in_the_result(rebuild):
    listed(rebuild, {"package": "a", "title": "A", "file": True}, {"package": "b", "title": "B", "file": True})
    assert boxes.repair("rpm", confirm=False) == 0
    assert rebuild.screen.notified == ["The Fedora box is repaired."]
    assert rebuild.screen.texts() == ["The Fedora box is repaired.\n\nPut back: A, B."]


def test_an_app_with_no_kept_file_is_not_put_back_and_comes_off_the_list(rebuild):
    gone = str(rebuild.tmp_path / "gone.rpm")
    listed(rebuild, {"package": "a", "title": "A"}, {"package": "b", "title": "B", "file": gone})
    assert boxes.repair("rpm", confirm=False) == 0
    assert rebuild.screen.texts() == ["The Fedora box is repaired.\n\nNot put back (open their files again to install "
                                      "them): A, B."]
    assert not app_list.load()
    assert not [call for call in rebuild.calls if call[0] == "install"]


@pytest.mark.parametrize("error", [OSError("gone"), ValueError("bad"), tarfile.TarError("tar"), EOFError("cut")])
def test_an_app_whose_file_can_no_longer_be_read_is_not_put_back(rebuild, error):
    entries = listed(rebuild, {"package": "a", "title": "A", "file": True},
                     {"package": "b", "title": "B", "file": True})
    rebuild.read_errors[entries[0]["file"]] = error
    assert boxes.repair("rpm", confirm=False) == 0
    assert rebuild.screen.texts() == ["The Fedora box is repaired.\n\nPut back: B.\n\nNot put back (open their files "
                                      "again to install them): A."]
    assert [entry["package"] for entry in app_list.load()] == ["b"]


def test_an_app_that_will_not_install_is_not_put_back_but_stays_listed(rebuild):
    listed(rebuild, {"package": "a", "title": "A", "file": True}, {"package": "b", "title": "B", "file": True})
    rebuild.box_install_codes["A"] = FAILED_EXIT
    assert boxes.repair("rpm", confirm=False) == 0
    assert "Put back: B.\n\nNot put back (open their files again to install them): A." in rebuild.screen.texts()[0]
    assert len(app_list.load()) == APP_COUNT


def test_an_apps_hardware_rule_stays_listed_after_it_is_put_back(rebuild, monkeypatch):
    entries = listed(rebuild, {"package": "a", "title": "A", "file": True, "rules": True})

    def install_without_the_rule(pkg, info, title, **options):
        app_list.remember({**entries[0], "rules": False})
        return 0
    stub(monkeypatch, targets, box_install=install_without_the_rule)
    assert boxes.repair("rpm", confirm=False) == 0
    assert app_list.load()[0]["rules"] is True


def test_only_the_apps_of_this_box_are_rebuilt(rebuild):
    app_list.save([{"where": DEB_BOX, "package": "d", "title": "D", "file": "/x"},
                   {"where": "flathub", "package": "f", "title": "F"}])
    assert boxes.repair("rpm", confirm=False) == 0
    assert rebuild.calls == [("setup", IMAGE_MB, True)]
    assert rebuild.screen.texts() == ["The Fedora box is repaired."]
