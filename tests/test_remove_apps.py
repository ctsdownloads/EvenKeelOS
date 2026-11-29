import pytest
from evenkeel_os_packages import app_list, boxes, common, installed, launchers, remove_apps, update_notes, vpn, windows
from package_fakes import FAILED_EXIT, Runs, move_files, stub, watch

RPM_BOX = common.BOXES["rpm"]["name"]
DEB_BOX = common.BOXES["deb"]["name"]
BOX_MB = 500


@pytest.fixture
def world(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    steps = Runs()
    stub(monkeypatch, windows, run_steps=steps.run_steps, failed=steps.failed)
    stub(monkeypatch, installed, system_requested=None, flatpak_installed=True, box_version="0:1")
    stub(monkeypatch, boxes, sizes_line="", box_exists=True, box_works=True, box_size=0, delete_box=True)
    stub(monkeypatch, launchers, unexport=None)
    steps.removed_rules = []
    stub(monkeypatch, update_notes, remove_rules=lambda package: steps.removed_rules.append(package) or True)
    steps.screen = watch(monkeypatch, remove_apps)
    return steps


def listed(*entries):
    app_list.save(list(entries))


def remove_first(world, answers=("ok",)):
    world.screen.picks, world.screen.answers = [0], list(answers)
    return remove_apps.remove()


def test_nothing_listed_says_so(world):
    assert remove_apps.remove() == 0
    assert world.screen.texts() == ["Nothing has been installed with Install Package File yet."]
    assert not world.screen.picked


def test_apps_removed_another_way_come_off_the_list_first(world, monkeypatch):
    stub(monkeypatch, installed, system_requested=["kept"], flatpak_installed=lambda app_id: app_id == "org.keep.App")
    world.dropped = []
    stub(monkeypatch, remove_apps.after_restart, drop_pending=world.dropped.append)
    listed({"where": "flathub", "package": "org.gone.App", "title": "Gone"},
           {"where": "flathub", "package": "org.keep.App", "title": "Kept flatpak"},
           {"where": "system", "package": "removed", "title": "Gone system"},
           {"where": "system", "package": "kept", "title": "Kept system"})
    world.screen.picks = [None]
    assert remove_apps.remove() == FAILED_EXIT
    assert [entry["package"] for entry in app_list.load()] == ["org.keep.App", "kept"]
    assert world.dropped == ["org.gone.App", "removed"]
    assert [row[0] for row in world.screen.picked[0][2]] == ["Kept flatpak", "Kept system"]


def test_the_system_list_is_trusted_only_when_it_could_be_read(world):
    listed({"where": "system", "package": "foo", "title": "Foo"})
    world.screen.picks = [None]
    remove_apps.remove()
    assert [entry["package"] for entry in app_list.load()] == ["foo"]


def test_the_list_shows_space_and_where_each_app_is(world, monkeypatch):
    stub(monkeypatch, boxes, sizes_line="Fedora box: 2 GB")
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"}, {"where": "flathub", "package": "a.b", "title": "Bar"},
           {"where": "elsewhere", "package": "x", "title": "Baz"})
    world.screen.picks = [None]
    assert remove_apps.remove() == FAILED_EXIT
    text, columns, rows, _size = world.screen.picked[0]
    assert text == "Which app do you want to remove?\nFedora box: 2 GB"
    assert columns == ["App", "Installed in"]
    assert rows == [["Foo", "Fedora box"], ["Bar", "Flathub"], ["Baz", "elsewhere"]]


def test_no_space_line_leaves_the_question_alone(world):
    listed({"where": "rules", "package": "foo", "title": "Foo"})
    world.screen.picks = [None]
    remove_apps.remove()
    assert world.screen.picked[0][0] == "Which app do you want to remove?"


def test_declining_the_confirmation_removes_nothing(world):
    listed({"where": "rules", "package": "foo", "title": "Foo"})
    assert remove_first(world, [None]) == FAILED_EXIT
    assert world.screen.asked[0][0] == "Remove Foo?"
    assert len(app_list.load()) == 1
    assert not world.removed_rules


@pytest.mark.parametrize(("where", "scope"), [("flathub", "--system"), ("artcraft", "--user")])
def test_a_flatpak_is_uninstalled_in_its_own_scope(world, commands, where, scope):
    commands.answer("flatpak", "override", returncode=0)
    listed({"where": where, "package": "org.foo.Foo", "title": "Foo"})
    assert remove_first(world) == 0
    command = ["flatpak", "uninstall", scope, "-y", "--noninteractive", "org.foo.Foo"]
    assert world.runs == [("Removing Foo.", [command])]
    reset = [["flatpak", "override", "--user", "--reset", "org.foo.Foo"]]
    assert commands.ran == (reset if where == "artcraft" else [])
    assert world.screen.texts() == ["Foo is removed."]
    assert world.screen.notified == ["Foo is removed."]
    assert not app_list.load()


def test_a_flatpak_already_gone_just_comes_off_the_list(world, monkeypatch):
    stub(monkeypatch, installed, flatpak_installed=lambda app_id: not world.screen.asked)
    listed({"where": "flathub", "package": "org.foo.Foo", "title": "Foo"})
    world.screen.picks = [0]
    world.screen.answers = ["ok"]
    assert remove_apps.remove() == 0
    assert not world.runs
    assert not app_list.load()


def test_a_failed_removal_keeps_the_app_listed_and_says_why(world):
    world.run_results = [False]
    listed({"where": "flathub", "package": "org.foo.Foo", "title": "Foo"})
    assert remove_first(world) == FAILED_EXIT
    assert world.failed_names() == ["Removing Foo"]
    assert len(app_list.load()) == 1
    assert not world.screen.notified


def test_a_flatpak_override_is_reset_only_after_the_removal_worked(world, commands):
    world.run_results = [False]
    listed({"where": "artcraft", "package": "org.foo.Foo", "title": "Foo"})
    assert remove_first(world) == FAILED_EXIT
    assert not commands.ran


def test_a_vpn_is_removed_by_its_helper_and_needs_a_restart(world):
    listed({"where": "system", "package": "mullvad-vpn", "title": "Mullvad", "vpn": "mullvad"})
    assert remove_first(world) == 0
    assert world.runs == [("Removing Mullvad from the system.", [["pkexec", vpn.HELPER, "remove", "mullvad"]])]
    assert world.screen.restarts == [("Mullvad is removed. Restart to finish.", "")]
    assert not world.screen.texts()
    assert world.screen.notified == ["Mullvad is removed."]


def test_a_system_package_is_uninstalled_and_needs_a_restart(world):
    listed({"where": "system", "package": "foo", "title": "Foo", "nevra": "foo-1.0.x86_64"})
    assert remove_first(world) == 0
    assert world.runs == [("Removing Foo from the system.", [["rpm-ostree", "uninstall", "foo"]])]
    assert world.screen.restarts == [("Foo is removed. Restart to finish.", "")]


def test_a_system_package_is_tried_again_by_its_full_name_when_the_short_name_fails(world, monkeypatch):
    answers = iter([False, True])
    stub(monkeypatch, windows, run_steps=lambda text, steps, **_o: world.runs.append(steps) or next(answers))
    listed({"where": "system", "package": "foo", "title": "Foo", "nevra": "foo-1.0.x86_64"})
    assert remove_first(world) == 0
    assert world.runs == [[["rpm-ostree", "uninstall", "foo"]], [["rpm-ostree", "uninstall", "foo-1.0.x86_64"]]]


def test_a_system_package_without_a_full_name_is_not_tried_twice(world):
    world.run_results = [False]
    listed({"where": "system", "package": "foo", "title": "Foo"})
    assert remove_first(world) == FAILED_EXIT
    assert len(world.runs) == 1
    assert world.failed_names() == ["Removing Foo"]


def test_a_hardware_rule_is_removed_by_its_package(world):
    listed({"where": "rules", "package": "solaar-udev", "title": "Solaar rules"})
    assert remove_first(world) == 0
    assert world.removed_rules == ["solaar-udev"]
    assert not world.runs
    assert world.screen.texts() == ["Solaar rules is removed."]


def test_a_hardware_rule_that_cannot_be_removed_is_a_failure(world, monkeypatch):
    stub(monkeypatch, update_notes, remove_rules=False)
    listed({"where": "rules", "package": "solaar-udev", "title": "Solaar rules"})
    assert remove_first(world) == FAILED_EXIT
    assert world.failed_names() == ["Removing Solaar rules"]


@pytest.mark.parametrize(("box", "command"), [
    (RPM_BOX, ["sudo", "dnf", "-y", "remove", "foo"]),
    (DEB_BOX, ["sudo", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "remove", "-y", "foo"]),
])
def test_an_app_is_removed_from_its_box_with_that_boxes_tool(world, box, command):
    listed({"where": box, "package": "foo", "title": "Foo", "apps": ["a.desktop"]},
           {"where": box, "package": "bar", "title": "Bar"})
    assert remove_first(world) == 0
    assert world.runs == [("Removing Foo.", [boxes.in_box(box, *command)])]
    assert [entry["package"] for entry in app_list.load()] == ["bar"]
    assert world.screen.texts() == ["Foo is removed."]
    assert not world.screen.asked[1:]


def test_a_download_source_package_is_purged_from_the_ubuntu_box(world):
    listed({"where": DEB_BOX, "package": "foo", "title": "Foo", "source": True},
           {"where": DEB_BOX, "package": "bar", "title": "Bar"})
    assert remove_first(world) == 0
    expected = ["sudo", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "remove", "-y", "--purge", "foo"]
    assert world.runs == [("Removing Foo.", [boxes.in_box(DEB_BOX, *expected)])]


def test_an_fedora_box_app_is_never_purged(world):
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo", "source": True},
           {"where": RPM_BOX, "package": "bar", "title": "Bar"})
    assert remove_first(world) == 0
    assert "--purge" not in world.runs[0][1][0]


def test_the_exports_are_removed_before_the_package(world, monkeypatch):
    order = []
    stub(monkeypatch, launchers, unexport=lambda entry: order.append("unexport"))
    stub(monkeypatch, windows, run_steps=lambda text, steps, **_o: order.append("run") or True)
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"}, {"where": RPM_BOX, "package": "bar", "title": "Bar"})
    remove_first(world)
    assert order == ["unexport", "run"]


@pytest.mark.parametrize(("exists", "works", "version"), [(False, True, "0:1"), (True, False, "0:1"), (True, True, "")])
def test_an_app_already_gone_from_its_box_only_comes_off_the_list(world, monkeypatch, exists, works, version):
    stub(monkeypatch, boxes, box_exists=exists, box_works=works)
    stub(monkeypatch, installed, box_version=version)
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"}, {"where": RPM_BOX, "package": "bar", "title": "Bar"})
    assert remove_first(world) == 0
    assert not world.runs
    assert [entry["package"] for entry in app_list.load()] == ["bar"]


def test_an_app_with_a_hardware_rule_loses_the_rule_with_the_app(world):
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo", "rules": True},
           {"where": RPM_BOX, "package": "bar", "title": "Bar"})
    assert remove_first(world) == 0
    assert world.removed_rules == ["foo"]


def test_a_box_that_failed_to_remove_keeps_the_rule(world):
    world.run_results = [False]
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo", "rules": True})
    assert remove_first(world) == FAILED_EXIT
    assert not world.removed_rules


@pytest.mark.parametrize(("kind", "words"), [
    ("rpm", ("Fedora box", "an .rpm app", ".rpm")),
    ("deb", ("Ubuntu box", "a .deb app", ".deb")),
])
def test_removing_the_last_app_offers_to_delete_the_empty_box(world, monkeypatch, kind, words):
    label, apps, ext = words
    stub(monkeypatch, boxes, box_size=BOX_MB, delete_box=lambda which: world.deleted.append(which) or True)
    world.deleted = []
    listed({"where": common.BOXES[kind]["name"], "package": "foo", "title": "Foo"})
    assert remove_first(world, ["ok", "ok"]) == 0
    question = world.screen.asked[1]
    assert question[0].startswith(f"Foo is removed, and the {label} is now empty.\n\nRecommended: Delete the box.")
    assert f"next time you install {apps}." in question[0]
    assert "Deleting it frees about 500 MB." in question[0]
    assert question[0].endswith(f"Or Keep it: saves setup time if you'll install another {ext} app soon.")
    assert (question[1], question[2]) == ("Delete the box", "Keep it")
    assert world.deleted == [kind]
    assert world.screen.texts() == [f"The {label} is deleted."]
    assert world.screen.notified == ["Foo is removed.", f"The {label} is deleted."]


def test_an_empty_box_of_unknown_size_is_offered_without_a_size(world):
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"})
    remove_first(world, ["ok", None])
    assert "frees about" not in world.screen.asked[1][0]


def test_keeping_the_empty_box_deletes_nothing(world, monkeypatch):
    world.deleted = []
    stub(monkeypatch, boxes, delete_box=world.deleted.append)
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"})
    assert remove_first(world, ["ok", None]) == 0
    assert not world.deleted
    assert not world.screen.texts()


def test_a_box_that_cannot_be_deleted_says_so(world, monkeypatch):
    stub(monkeypatch, boxes, delete_box=False)
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"})
    assert remove_first(world, ["ok", "ok"]) == 0
    assert world.failed_names() == ["Deleting the Fedora box"]


def test_a_box_that_is_gone_is_not_offered_for_deletion(world, monkeypatch):
    stub(monkeypatch, boxes, box_exists=False)
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"})
    assert remove_first(world) == 0
    assert len(world.screen.asked) == 1
    assert world.screen.texts() == ["Foo is removed."]


def test_apps_elsewhere_do_not_stop_the_empty_box_offer_for_another_box(world):
    listed({"where": RPM_BOX, "package": "foo", "title": "Foo"}, {"where": DEB_BOX, "package": "bar", "title": "Bar"})
    remove_first(world, ["ok", None])
    assert "the Fedora box is now empty" in world.screen.asked[1][0]
