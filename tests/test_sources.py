import itertools

import pytest
from evenkeel_os_packages import app_list, boxes, common, sources, targets, windows
from package_fakes import FAILED_EXIT, Pkg, Runs, move_files, stub, watch

RPM_BOX = common.BOXES["rpm"]["name"]
DEB_BOX = common.BOXES["deb"]["name"]
INSTALLED_EXIT = 77
MAX_SHOWN_SOURCES = 6
SETUP_MB = 40


class World(Runs):
    """The box, the progress runs and the download: each answers as told, and every call is noted."""

    def __init__(self, tmp_path):
        super().__init__()
        self.new_box, self.room, self.setup_ok, self.box_install_code = False, True, True, 0
        self.downloads = []
        self.box_installs, self.installed_files, self.setups = [], [], []
        self.apps = [("tool", "A tool"), ("other", "Another")]
        self.folder = tmp_path / "from-source"

    def run_steps(self, text, steps, **options):
        if text.startswith("Downloading"):
            for name, kind in itertools.product(self.downloads, ("rpm", "deb")):
                (self.folder / kind).mkdir(parents=True, exist_ok=True)
                (self.folder / kind / name).write_text("file")
        return super().run_steps(text, steps, **options)

    def box_install(self, pkg, info, title, **options):
        self.box_installs.append((title, options))
        return self.box_install_code

    def setup_box(self, kind, size):
        self.setups.append((kind, size))
        return self.setup_ok


@pytest.fixture
def world(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    monkeypatch.setattr(sources, "FROM_SOURCE", tmp_path / "from-source")
    state = World(tmp_path)
    stub(monkeypatch, windows, run_steps=state.run_steps, failed=state.failed)
    stub(monkeypatch, targets, box_install=state.box_install)
    stub(monkeypatch, boxes, box_exists=lambda name: not state.new_box, first_time=("First time text.", SETUP_MB),
         room_for=lambda need: state.room and need, setup_need=lambda size: size, setup_box=state.setup_box)
    stub(monkeypatch, sources, source_packages=lambda kind, box, found: state.apps)
    state.screen = watch(monkeypatch, sources)
    return state


def install_with(world, tmp_path, kind="rpm", found=(("id1", "Name 1", True), ("id2", "Name 2", False))):
    pkg = Pkg(kind, "repo-pkg", path=tmp_path / "repo-pkg.rpm")
    info = {"sources": list(found)}
    world.screen.answers = world.screen.answers or ["ok"]
    world.screen.picks = world.screen.picks or [None]
    return sources.install_source(pkg, info, lambda path: world.installed_files.append(path) or INSTALLED_EXIT)


def test_declining_to_add_the_source_does_nothing_more(world, tmp_path):
    world.screen.answers = [None]
    assert install_with(world, tmp_path) == FAILED_EXIT
    assert not world.runs
    assert not world.box_installs


def test_the_question_names_the_file_the_enabled_sources_and_the_box(world, tmp_path):
    world.screen.answers = [None]
    install_with(world, tmp_path, found=[(f"s{n}", f"Source {n}", n != 1) for n in range(MAX_SHOWN_SOURCES + 3)])
    question = world.screen.asked[0]
    assert question[0].startswith("repo-pkg.rpm has no app in it. It adds a place to download apps from:\n")
    listed = [line for line in question[0].splitlines() if line.startswith("  - ")]
    assert listed == [f"  - Source {n}" for n in (0, 2, 3, 4, 5, 6)]
    assert "adds it to the Fedora box, then you pick an app from it." in question[0]
    assert question[1] == "Add it"


def test_with_no_enabled_source_the_package_name_is_shown(world, tmp_path):
    world.screen.answers = [None]
    install_with(world, tmp_path, found=[("id", "Off", False)])
    assert "\n  - repo-pkg\n" in world.screen.asked[0][0]


def test_a_new_box_is_explained_and_made_before_anything_is_added(world, tmp_path):
    world.new_box = True
    install_with(world, tmp_path)
    question = world.screen.asked[0]
    assert question[0].endswith("\n\nFirst time text.")
    assert question[1] == "Set up and add it"
    assert world.setups == [("rpm", SETUP_MB)]


def test_a_new_box_that_has_no_room_is_not_made(world, tmp_path):
    world.new_box, world.room = True, False
    assert install_with(world, tmp_path) == FAILED_EXIT
    assert not world.setups
    assert not world.box_installs


def test_a_new_box_that_fails_to_set_up_stops_the_install(world, tmp_path):
    world.new_box, world.setup_ok = True, False
    assert install_with(world, tmp_path) == FAILED_EXIT
    assert not world.box_installs


def test_an_existing_box_is_not_set_up_again(world, tmp_path):
    install_with(world, tmp_path)
    assert not world.setups
    assert world.screen.asked[0][1] == "Add it"


def test_the_source_package_is_installed_quietly_in_the_box_with_a_title_naming_it(world, tmp_path):
    install_with(world, tmp_path)
    assert world.box_installs == [("repo-pkg (download source)", {"quiet": True})]


def test_a_source_package_already_in_the_box_is_not_installed_again(world, tmp_path):
    app_list.save([{"where": RPM_BOX, "package": "repo-pkg", "title": "x"}])
    install_with(world, tmp_path)
    assert not world.box_installs


@pytest.mark.parametrize("record", [{"where": DEB_BOX, "package": "repo-pkg"}, {"where": RPM_BOX, "package": "other"}])
def test_a_record_of_another_box_or_package_does_not_count(world, tmp_path, record):
    app_list.save([{**record, "title": "x"}])
    install_with(world, tmp_path)
    assert len(world.box_installs) == 1


def test_a_source_package_that_will_not_install_says_what_failed(world, tmp_path):
    world.box_install_code = FAILED_EXIT
    assert install_with(world, tmp_path) == FAILED_EXIT
    assert world.failed_names() == ["Adding the download source repo-pkg"]
    assert not world.runs


def test_an_ubuntu_source_gets_its_package_list_updated_first(world, tmp_path):
    install_with(world, tmp_path, kind="deb")
    text, steps = world.runs[0]
    assert text == "Getting the list of apps from the new download source."
    assert steps == [boxes.in_box(DEB_BOX, "sudo", "apt-get", "update")]


def test_a_fedora_source_has_no_list_update(world, tmp_path):
    install_with(world, tmp_path)
    assert not [text for text, _steps in world.runs if "Getting the list" in text]


def test_an_ubuntu_list_update_that_fails_says_what_failed(world, tmp_path):
    world.run_results = [False]
    assert install_with(world, tmp_path, kind="deb") == FAILED_EXIT
    assert world.failed_names() == ["Reading the download source repo-pkg"]
    assert not world.screen.picked


def test_the_new_list_of_apps_is_noted_as_the_current_job(world, tmp_path):
    world.screen.picks = [None]
    install_with(world, tmp_path)
    assert windows.BUSY.read_text() == "Reading the list of apps from the new download source"


def test_with_no_apps_in_the_source_the_person_is_told_to_check_the_connection(world, tmp_path):
    world.apps = []
    assert install_with(world, tmp_path) == 0
    kind, text, _title = world.screen.said[0]
    assert kind == "warning"
    assert text.startswith("The download source was added, but it has no apps to show right now.")
    assert text.endswith("open repo-pkg.rpm again.")
    assert not world.screen.picked


def test_the_apps_are_listed_with_what_they_are_for(world, tmp_path):
    world.screen.picks = [None]
    install_with(world, tmp_path)
    text, columns, rows, _size = world.screen.picked[0]
    assert (text, columns, rows) == ("Which app do you want? Start typing its name.", ["App", "About it"],
                                     [["tool", "A tool"], ["other", "Another"]])


def test_closing_the_list_keeps_the_source_and_says_how_to_pick_later(world, tmp_path):
    world.screen.picks = [None]
    assert install_with(world, tmp_path) == 0
    assert world.screen.texts() == ["The download source stays. Open repo-pkg.rpm again to pick an app, or remove it "
                                    "in Wheelhouse, Apps, Remove apps."]
    assert not [text for text, _steps in world.runs if text.startswith("Downloading")]


def test_a_fedora_app_is_downloaded_from_the_box_then_installed_from_the_cache(world, tmp_path):
    world.screen.picks, world.downloads = [1], ["other-1.rpm"]
    assert install_with(world, tmp_path) == INSTALLED_EXIT
    text, steps = world.runs[0]
    folder = tmp_path / "from-source" / "rpm"
    download = boxes.in_box(RPM_BOX, "dnf", "-q", "download", f"--destdir={folder}", "other")
    assert (text, steps) == ("Downloading other.", [download])
    kept = tmp_path / "cache" / "other-1.rpm"
    assert world.installed_files == [str(kept)]
    assert kept.read_text() == "file"
    assert not (folder / "other-1.rpm").exists()
    assert sorted(common.SOURCED) == ["other"]


def test_an_ubuntu_app_is_downloaded_with_apt_get_in_its_folder(world, tmp_path):
    world.screen.picks, world.downloads = [0], ["tool.deb"]
    assert install_with(world, tmp_path, kind="deb") == INSTALLED_EXIT
    text, steps = world.runs[1]
    folder = tmp_path / "from-source" / "deb"
    assert text == "Downloading tool."
    assert steps == [boxes.in_box(DEB_BOX, "sh", "-c", f"cd {folder} && apt-get download tool")]
    assert world.installed_files == [str(tmp_path / "cache" / "tool.deb")]


def test_an_old_download_is_cleared_and_only_the_first_file_is_kept(world, tmp_path):
    folder = tmp_path / "from-source" / "rpm"
    folder.mkdir(parents=True)
    (folder / "stale-0.rpm").write_text("old")
    world.screen.picks, world.downloads = [0], ["b-2.rpm", "a-1.rpm"]
    assert install_with(world, tmp_path) == INSTALLED_EXIT
    assert world.installed_files == [str(tmp_path / "cache" / "a-1.rpm")]
    assert not (tmp_path / "cache" / "stale-0.rpm").exists()
    assert not (folder / "stale-0.rpm").exists()


def test_a_download_that_fails_says_what_failed_and_installs_nothing(world, tmp_path):
    world.screen.picks, world.run_results = [0], [False]
    assert install_with(world, tmp_path) == FAILED_EXIT
    assert world.failed_names() == ["Downloading tool"]
    assert not world.installed_files
    assert not common.SOURCED


def test_a_download_that_leaves_no_file_gives_its_own_reason(world, tmp_path):
    world.screen.picks = [0]
    assert install_with(world, tmp_path) == FAILED_EXIT
    assert world.failures == [("Downloading tool", None, "tool could not be downloaded from the source.")]
    assert not world.installed_files
    assert not common.SOURCED


def test_a_deb_download_ignores_a_file_of_the_other_kind(world, tmp_path):
    world.screen.picks, world.downloads = [0], ["tool.rpm"]
    assert install_with(world, tmp_path, kind="deb") == FAILED_EXIT
    assert world.failures[-1][0] == "Downloading tool"
    assert not world.installed_files
