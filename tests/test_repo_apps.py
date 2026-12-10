import pytest
from evenkeel_os_packages import app_list, boxes, installed, launchers, repo_apps, update_notes, windows
from package_fakes import FAILED_EXIT, Runs, move_files, stub, watch


@pytest.fixture
def world(monkeypatch, tmp_path):
    """The box tools and the progress runs, each answering as told; what the install asked of the box is noted."""
    move_files(monkeypatch, tmp_path)
    state = Runs()
    state.helpers, state.setups, state.room = [], [], True
    stub(monkeypatch, windows, run_steps=state.run_steps, failed=state.failed)
    stub(monkeypatch, boxes, box_exists=True, first_time=("First time.", 40), setup_need=lambda size: size,
         room_for=lambda need: state.room,
         ensure_helpers=lambda kind, run_steps: state.helpers.append((kind, run_steps)),
         setup_box=lambda kind, size: state.setups.append((kind, size)) or True)
    stub(monkeypatch, repo_apps, package_files=lambda box, kind, name: ["/usr/share/applications/foo.desktop"])
    stub(monkeypatch, launchers, export=lambda box, info: (["foo.desktop"], []))
    stub(monkeypatch, installed, box_version="1.0")
    stub(monkeypatch, update_notes, where_to_find="WHERE", updates_line="UPDATES")
    state.screen = watch(monkeypatch, repo_apps)
    return state


def test_an_app_is_installed_in_the_box_after_its_helpers_are_made_with_a_progress_window(world):
    assert repo_apps.install("rpm", "foo", "Foo") == 0
    assert world.helpers == [("rpm", world.run_steps)]
    assert world.runs[0][0] == "Installing Foo in the Fedora box."
    assert app_list.load()[0]["package"] == "foo"
    assert world.screen.notified == ["Foo is installed."]


def test_a_box_that_does_not_exist_is_set_up_first(world, monkeypatch):
    stub(monkeypatch, boxes, box_exists=False)
    assert repo_apps.install("rpm", "foo", "Foo") == 0
    assert world.setups == [("rpm", 40)]


def test_with_no_room_nothing_is_installed(world):
    world.room = False
    assert repo_apps.install("rpm", "foo", "Foo") == 1
    assert not world.runs


def test_an_install_that_fails_says_what_failed(world):
    world.run_results = [False]
    assert repo_apps.install("rpm", "foo", "Foo") == FAILED_EXIT
    assert world.failed_names() == ["Installing Foo"]
    assert not app_list.load()
