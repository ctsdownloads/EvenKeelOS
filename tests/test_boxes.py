import tarfile
import types

import pytest
from evenkeel_os_packages import app_list, boxes, common, launchers, reading, targets, windows
from package_fakes import FAILED_EXIT, Runs, move_files, stub, watch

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

    def setup_box_again(self, kind, size):
        self.calls.append(("setup again", size))
        return self.setup_ok

    def box_install_quietly(self, pkg, info, title):
        self.calls.append(("install quietly", title))
        return self.box_install_codes.get(title, 0)


@pytest.fixture
def rebuild(monkeypatch, tmp_path, commands):
    move_files(monkeypatch, tmp_path)
    state = Rebuild()
    commands.answer("distrobox", "rm", returncode=0)
    stub(monkeypatch, boxes, image_size=IMAGE_MB, setup_box_again=state.setup_box_again)
    stub(monkeypatch, launchers, unexport=lambda entry: state.calls.append(("unexport", entry["title"])))
    stub(monkeypatch, reading, read_package=state.read_package, classify=lambda pkg: {"classified": pkg.path})
    stub(monkeypatch, targets, box_install_quietly=state.box_install_quietly)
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


def test_a_repair_without_asking_does_not_ask(rebuild):
    assert boxes.repair_without_asking("rpm") == 0
    assert not rebuild.screen.asked


def test_the_box_is_removed_and_made_again_before_anything_is_put_back(rebuild, commands):
    listed(rebuild, {"package": "a", "title": "A", "file": True}, {"package": "b", "title": "B", "file": True})
    rebuild.screen.answers = ["ok"]
    assert boxes.repair("rpm") == 0
    assert commands.ran == [["distrobox", "rm", "--force", RPM_BOX]]
    assert [call[0] for call in rebuild.calls] == ["unexport", "unexport", "setup again", "install quietly",
                                                          "install quietly"]
    assert rebuild.calls[2] == ("setup again", IMAGE_MB)
    assert rebuild.calls[3:] == [("install quietly", "A"), ("install quietly", "B")]


def test_a_box_that_cannot_be_made_again_stops_the_repair(rebuild):
    listed(rebuild, {"package": "a", "title": "A", "file": True})
    rebuild.setup_ok = False
    assert boxes.repair_without_asking("rpm") == FAILED_EXIT
    assert not [call for call in rebuild.calls if call[0] == "install quietly"]
    assert not rebuild.screen.said


def test_every_app_put_back_is_named_in_the_result(rebuild):
    listed(rebuild, {"package": "a", "title": "A", "file": True}, {"package": "b", "title": "B", "file": True})
    assert boxes.repair_without_asking("rpm") == 0
    assert rebuild.screen.notified == ["The Fedora box is repaired."]
    assert rebuild.screen.texts() == ["The Fedora box is repaired.\n\nPut back: A, B."]


def test_an_app_with_no_kept_file_is_not_put_back_and_comes_off_the_list(rebuild):
    gone = str(rebuild.tmp_path / "gone.rpm")
    listed(rebuild, {"package": "a", "title": "A"}, {"package": "b", "title": "B", "file": gone})
    assert boxes.repair_without_asking("rpm") == 0
    assert rebuild.screen.texts() == ["The Fedora box is repaired.\n\nNot put back (open their files again to install "
                                      "them): A, B."]
    assert not app_list.load()
    assert not [call for call in rebuild.calls if call[0] == "install quietly"]


@pytest.mark.parametrize("error", [OSError("gone"), ValueError("bad"), tarfile.TarError("tar"), EOFError("cut")])
def test_an_app_whose_file_can_no_longer_be_read_is_not_put_back(rebuild, error):
    entries = listed(rebuild, {"package": "a", "title": "A", "file": True},
                     {"package": "b", "title": "B", "file": True})
    rebuild.read_errors[entries[0]["file"]] = error
    assert boxes.repair_without_asking("rpm") == 0
    assert rebuild.screen.texts() == ["The Fedora box is repaired.\n\nPut back: B.\n\nNot put back (open their files "
                                      "again to install them): A."]
    assert [entry["package"] for entry in app_list.load()] == ["b"]


def test_an_app_that_will_not_install_is_not_put_back_but_stays_listed(rebuild):
    listed(rebuild, {"package": "a", "title": "A", "file": True}, {"package": "b", "title": "B", "file": True})
    rebuild.box_install_codes["A"] = FAILED_EXIT
    assert boxes.repair_without_asking("rpm") == 0
    assert "Put back: B.\n\nNot put back (open their files again to install them): A." in rebuild.screen.texts()[0]
    assert len(app_list.load()) == APP_COUNT


def test_an_apps_hardware_rule_stays_listed_after_it_is_put_back(rebuild, monkeypatch):
    entries = listed(rebuild, {"package": "a", "title": "A", "file": True, "rules": True})

    def install_without_the_rule(pkg, info, title):
        app_list.remember({**entries[0], "rules": False})
        return 0
    stub(monkeypatch, targets, box_install_quietly=install_without_the_rule)
    assert boxes.repair_without_asking("rpm") == 0
    assert app_list.load()[0]["rules"] is True


def test_only_the_apps_of_this_box_are_rebuilt(rebuild):
    app_list.save([{"where": DEB_BOX, "package": "d", "title": "D", "file": "/x"},
                   {"where": "flathub", "package": "f", "title": "F"}])
    assert boxes.repair_without_asking("rpm") == 0
    assert rebuild.calls == [("setup again", IMAGE_MB)]
    assert rebuild.screen.texts() == ["The Fedora box is repaired."]


@pytest.fixture
def made(monkeypatch, tmp_path, commands):
    """The box tools for making a box: the progress runs are noted, and a run works unless it is told to fail."""
    move_files(monkeypatch, tmp_path)
    state = Runs()
    commands.answer("distrobox", "rm")
    stub(monkeypatch, windows, run_steps=state.run_steps, run_steps_or_stop=state.run_steps_or_stop,
         failed=state.failed)
    state.screen = watch(monkeypatch, boxes)
    return state


def test_a_new_box_is_set_up_with_the_wording_for_the_first_time(made):
    assert boxes.setup_box("rpm", IMAGE_MB) is True
    heading, steps = made.runs[0]
    assert heading == "Setting up the Fedora box. This happens only once."
    assert steps[0][0] == f"Downloading the Fedora box (about {IMAGE_MB} MB)"
    assert steps[0][1][:2] == ["podman", "pull"]
    assert boxes.helpers_mark("rpm").exists()


def test_a_box_made_again_says_so_in_its_heading(made):
    assert boxes.setup_box_again("rpm", IMAGE_MB) is True
    assert made.runs[0][0] == "Setting up the Fedora box again."


def test_an_image_already_on_the_computer_is_not_downloaded_again(made):
    boxes.setup_box("deb", 0)
    labels = [label for label, _command in made.runs[0][1]]
    assert labels[0] == "Creating the Ubuntu box"


def test_an_image_of_unknown_size_is_downloaded_without_a_size(made):
    boxes.setup_box("rpm")
    assert made.runs[0][1][0][0] == "Downloading the Fedora box"


def test_a_box_that_cannot_be_made_is_removed_and_the_failure_is_said(made, commands):
    made.run_results = [windows.FAILED]
    assert boxes.setup_box("rpm", IMAGE_MB) is False
    assert commands.ran == [["distrobox", "rm", "--force", RPM_BOX]]
    assert made.failed_names() == ["Setting up the Fedora box"]
    assert not boxes.helpers_mark("rpm").exists()


def test_a_box_stopped_with_cancel_says_nothing_was_installed(made, commands):
    made.run_results = [windows.STOPPED]
    assert boxes.setup_box("rpm", IMAGE_MB) is False
    assert commands.ran == [["distrobox", "rm", "--force", RPM_BOX]]
    assert made.screen.texts() == ["Setting up the Fedora box was stopped. Nothing was installed."]
    assert not made.failures


def test_helpers_are_added_once_with_the_steps_runner_it_is_given(made, monkeypatch, commands):
    stub(monkeypatch, boxes, box_exists=True)
    commands.answer("distrobox", "enter", returncode=1)
    assert boxes.ensure_helpers("rpm", made.run_steps) is True
    assert [text for text, _steps in made.runs] == ["Preparing the Fedora box."]
    assert boxes.helpers_mark("rpm").exists()
    assert boxes.ensure_helpers("rpm", made.run_steps) is True
    assert len(made.runs) == 1


def test_helpers_already_in_the_box_are_only_noted(made, monkeypatch, commands):
    stub(monkeypatch, boxes, box_exists=True)
    commands.answer("distrobox", "enter")
    assert boxes.ensure_helpers("rpm", made.run_steps) is True
    assert not made.runs
    assert boxes.helpers_mark("rpm").exists()


def test_helpers_that_cannot_be_added_are_not_noted(made, monkeypatch, commands):
    stub(monkeypatch, boxes, box_exists=True)
    commands.answer("distrobox", "enter", returncode=1)
    made.run_results = [False]
    assert boxes.ensure_helpers("rpm", made.run_steps) is False
    assert not boxes.helpers_mark("rpm").exists()


def test_a_box_that_does_not_exist_gets_no_helpers(made, monkeypatch):
    stub(monkeypatch, boxes, box_exists=False)
    assert boxes.ensure_helpers("rpm", made.run_steps) is True
    assert not made.runs


@pytest.fixture
def repairs(monkeypatch, tmp_path):
    """The boxes that exist and work, and the box repairs asked for."""
    move_files(monkeypatch, tmp_path)
    state = types.SimpleNamespace(existing={RPM_BOX, DEB_BOX}, working={RPM_BOX, DEB_BOX}, repaired=[])
    stub(monkeypatch, boxes, box_exists=lambda name: name in state.existing,
         box_works=lambda name: name in state.working,
         repair=lambda kind, why="": state.repaired.append((kind, why)) or 0)
    state.screen = watch(monkeypatch, boxes)
    return state


def test_with_no_boxes_there_is_nothing_to_repair(repairs):
    repairs.existing = set()
    assert boxes.repair_command() == 0
    assert boxes.repair_broken_command() == 0
    assert repairs.screen.texts() == ["There are no app boxes to repair."] * 2


def test_the_only_box_is_repaired_without_a_question(repairs):
    repairs.existing = {DEB_BOX}
    assert boxes.repair_command() == 0
    assert [kind for kind, _why in repairs.repaired] == ["deb"]
    assert repairs.repaired[0][1] == "Repair the Ubuntu box? Use this if apps in it no longer open or update."
    assert not repairs.screen.picked


def test_a_box_with_apps_listed_counts_even_when_it_is_gone(repairs):
    repairs.existing = set()
    app_list.save([{"where": DEB_BOX, "package": "a", "title": "A"}])
    assert boxes.repair_command() == 0
    assert [kind for kind, _why in repairs.repaired] == ["deb"]


def test_with_two_boxes_the_person_picks_which_to_repair(repairs):
    repairs.screen.picks = [1]
    assert boxes.repair_command() == 0
    assert repairs.screen.picked[0][:3] == ("Which box do you want to repair?", ["Box"],
                                            [["Fedora box"], ["Ubuntu box"]])
    assert [kind for kind, _why in repairs.repaired] == ["deb"]


def test_closing_the_choice_repairs_nothing(repairs):
    repairs.screen.picks = [None]
    assert boxes.repair_command() == 1
    assert not repairs.repaired


def test_a_repair_for_a_box_that_does_not_work_leaves_the_working_ones_alone(repairs):
    repairs.working = {RPM_BOX}
    assert boxes.repair_broken_command() == 0
    assert [kind for kind, _why in repairs.repaired] == ["deb"]
    assert not repairs.screen.picked


def test_a_missing_box_counts_as_one_that_does_not_work(repairs):
    repairs.existing = {DEB_BOX}
    app_list.save([{"where": RPM_BOX, "package": "a", "title": "A"}])
    repairs.screen.picks = [0]
    assert boxes.repair_broken_command() == 0
    assert [kind for kind, _why in repairs.repaired] == ["rpm"]


def test_when_every_box_works_a_repair_for_broken_ones_says_so(repairs):
    assert boxes.repair_broken_command() == 0
    assert not repairs.repaired
    assert repairs.screen.texts() == ["Your app boxes are working. The box that did not update was made outside "
                                      "Install Package File, so Repair cannot fix it."]
