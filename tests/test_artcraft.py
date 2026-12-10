import pytest
from evenkeel_os_packages import app_list, artcraft, windows
from package_fakes import Runs, move_files, stub, watch

BUNDLE_WITH_RUNTIME = b"header\nruntime=org.gnome.Platform/x86_64/48\nrest"


class Downloads(Runs):
    """The progress runs: the first one 'downloads' the bundle and its signature, as told; every run is noted."""

    def __init__(self, tmp_path):
        super().__init__()
        self.bundle, self.signed = BUNDLE_WITH_RUNTIME, True
        self.folder = tmp_path / "cache" / "artcraft"

    def run_steps(self, text, steps, **options):
        if text.startswith("Downloading"):
            for name in ("photocraft-1.2-linux-x86_64.flatpak", "photocraft-1.2-linux-x86_64.flatpak.asc"):
                (self.folder / name).write_bytes(self.bundle)
        return super().run_steps(text, steps, **options)


@pytest.fixture
def downloads(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    state = Downloads(tmp_path)
    stub(monkeypatch, artcraft, signed_by_artcraft=lambda signature, path: state.signed)
    stub(monkeypatch, windows, run_steps=state.run_steps, failed=state.failed)
    return state


def test_a_signed_release_is_downloaded_installed_and_listed(downloads):
    assert artcraft.fetch_and_install("photocraft", "1.2", windows.run_steps) == "ok"
    assert [text for text, _steps in downloads.runs] == ["Downloading PhotoCraft from ArtCraft.",
                                                         "Installing PhotoCraft."]
    assert app_list.load() == [{"title": "PhotoCraft", "package": "ai.storyteller.photocraft", "where": "artcraft",
                                "version": "1.2"}]
    assert not list(downloads.folder.iterdir())


def test_every_step_goes_through_the_runner_it_is_given(downloads):
    ran = []

    def run_steps(text, steps):
        ran.append(text)
        return downloads.run_steps(text, steps)

    assert artcraft.fetch_and_install("photocraft", "1.2", run_steps) == "ok"
    assert ran == ["Downloading PhotoCraft from ArtCraft.", "Installing PhotoCraft."]


def test_a_download_that_fails_installs_nothing(downloads):
    downloads.run_results = [False]
    assert artcraft.fetch_and_install("photocraft", "1.2", windows.run_steps) == "failed"
    assert len(downloads.runs) == 1
    assert not app_list.load()


def test_a_release_not_signed_by_artcraft_is_refused(downloads):
    downloads.signed = False
    assert artcraft.fetch_and_install("photocraft", "1.2", windows.run_steps) == "unsigned"
    assert len(downloads.runs) == 1
    assert not list(downloads.folder.iterdir())


def test_a_bundle_that_names_no_runtime_fails(downloads):
    downloads.bundle = b"no runtime here"
    assert artcraft.fetch_and_install("photocraft", "1.2", windows.run_steps) == "failed"
    assert len(downloads.runs) == 1


def test_an_install_step_that_fails_is_a_failure(downloads):
    downloads.run_results = [True, False]
    assert artcraft.fetch_and_install("photocraft", "1.2", windows.run_steps) == "failed"
    assert not app_list.load()


def test_the_install_command_installs_with_a_progress_window_and_says_so(downloads, monkeypatch):
    stub(monkeypatch, artcraft, latest="1.2")
    stub(monkeypatch, artcraft.boxes, room_for=True)
    screen = watch(monkeypatch, artcraft)
    assert artcraft.install("photocraft") == 0
    assert [text for text, _steps in downloads.runs] == ["Downloading PhotoCraft from ArtCraft.",
                                                         "Installing PhotoCraft."]
    assert screen.notified == ["PhotoCraft is installed."]


def test_an_update_installs_the_newer_release_with_no_window(downloads, monkeypatch, tmp_path):
    quiet = []

    def run_quietly(text, steps):
        quiet.append(text)
        return downloads.run_steps(text, steps)

    stub(monkeypatch, artcraft, latest="1.2")
    monkeypatch.setattr(artcraft, "CHECKED", tmp_path / "checked")
    monkeypatch.setattr(windows, "run_steps_quietly", run_quietly)
    monkeypatch.setattr(windows, "run_steps", lambda *args: pytest.fail("a progress window was used"))
    screen = watch(monkeypatch, artcraft)
    older = {"title": "PhotoCraft", "package": "ai.storyteller.photocraft", "where": "artcraft", "version": "1.0"}
    assert artcraft.update([older]) == 0
    assert quiet == ["Downloading PhotoCraft from ArtCraft.", "Installing PhotoCraft."]
    assert screen.notified == ["PhotoCraft is updated to version 1.2."]
    assert (tmp_path / "checked").exists()
