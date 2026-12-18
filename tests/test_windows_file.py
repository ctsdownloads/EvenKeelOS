import types

import pytest
from evenkeel_os_packages import artcraft, boxes, common, flathub, installed, repo_apps, vpn, windows_file, zoom
from package_fakes import move_files, stub, watch
from panel_fakes import recorder

RPM_BOX = common.BOXES["rpm"]["name"]
CLOSED_EXIT = 1
INSTALL_CODES = {"zoom": 31, "vpn": 32, "artcraft": 33, "repo": 34, "flathub": 35}


@pytest.mark.parametrize(("file", "name"), [
    ("winrar-x64-701.exe", "winrar"),
    ("Git-2.47.1-64-bit.exe", "git"),
    ("putty-64bit-0.85-installer.msi", "putty"),
    ("ZoomInstallerFull.exe", "zoom"),
    ("Firefox Setup 133.0.exe", "firefox"),
    ("npp.8.7.Installer.x64.exe", "npp"),
    ("HandBrake-1.9.0-x86_64-Win_GUI.exe", "handbrake"),
    ("node-v22.12.0-x64.msi", "node"),
    ("vscodeusersetup-x64-1.96.exe", "vscode"),
    ("OBS-Studio-31.0-Windows.exe", "obsstudio"),
])
def test_file_stem(file, name):
    assert windows_file.file_stem(file) == name


def test_norm_drops_edition_and_language():
    assert windows_file.norm("Mozilla Firefox (x64 en-US)") == "mozillafirefox"
    assert windows_file.norm("VLC media player 3.0.21") == "vlcmediaplayer"


def test_maker_names():
    assert windows_file.norm_maker("The GIMP Team") == "gimp"
    assert windows_file.trim("thegimpteam") == "gimp"


class Offer:
    """What the Windows file turns into: the match, the installed app and the installs each answer as told."""

    def __init__(self):
        self.program, self.record, self.opened, self.installs, self.box_exists = None, None, [], [], True

    def match(self, path):
        return self.program, "how", {}

    def installed_record(self, where, package):
        return self.record


@pytest.fixture
def offer(monkeypatch):
    state = Offer()
    stub(monkeypatch, windows_file, match=state.match, installed_record=state.installed_record)
    stub(monkeypatch, zoom, zoom_host=lambda host: host == "zoom.us",
         open_page=recorder(state.installs, "zoom", INSTALL_CODES))
    stub(monkeypatch, vpn, install=recorder(state.installs, "vpn", INSTALL_CODES))
    stub(monkeypatch, artcraft, install=recorder(state.installs, "artcraft", INSTALL_CODES))
    stub(monkeypatch, repo_apps, install=recorder(state.installs, "repo", INSTALL_CODES))
    stub(monkeypatch, flathub, install=recorder(state.installs, "flathub", INSTALL_CODES))
    stub(monkeypatch, installed, open_app=lambda entry: state.opened.append(entry) or True)
    stub(monkeypatch, boxes, box_exists=lambda name: state.box_exists, first_time=("Setup first.", 0))
    state.screen = watch(monkeypatch, windows_file)
    return state


def test_a_file_with_no_linux_match_says_so_by_its_file_name(offer):
    assert windows_file.open_file("/home/me/Downloads/setup.exe") == CLOSED_EXIT
    assert offer.screen.texts() == [
        "setup.exe is a Windows program. Windows programs can't run here.\n\n"
        "Look for a Linux version on the maker's website, or search Bazaar, the app store."]
    assert not offer.screen.asked


def test_a_web_version_that_is_declined_opens_nothing(offer):
    offer.program = {"title": "Zoom", "web": "https://zoom.us/join"}
    offer.screen.answers = [None]
    assert windows_file.open_file("zoom.exe") == CLOSED_EXIT
    assert not offer.installs
    assert not offer.screen.launched


def test_a_web_version_of_zoom_opens_through_zoom(offer):
    offer.program = {"title": "Zoom", "web": "https://zoom.us/join"}
    offer.screen.answers = ["ok"]
    assert windows_file.open_file("zoom.exe") == INSTALL_CODES["zoom"]
    assert offer.installs == [("zoom", ("https://zoom.us/join",), {})]
    question = offer.screen.asked[0]
    assert question[0] == ("zoom.exe is the Windows version of Zoom. Here, Zoom runs in the web browser "
                                "instead of its own app.\n\nRecommended: Open Zoom in the browser.")
    assert (question[1], question[2]) == ("Open Zoom", "Close")


def test_another_web_version_opens_in_the_browser(offer):
    offer.program = {"title": "Docs", "web": "https://example.com/docs"}
    offer.screen.answers = ["ok"]
    assert windows_file.open_file("docs.exe") == 0
    assert offer.screen.launched == [["gio", "open", "https://example.com/docs"]]
    assert not offer.installs


def test_a_vpn_already_installed_is_pointed_to_in_show_apps(offer):
    offer.program = {"title": "Mullvad", "vpn": "mullvad"}
    offer.record = {"where": "system", "package": "mullvad-vpn"}
    assert windows_file.open_file("mullvad.exe") == 0
    assert offer.screen.texts() == ["mullvad.exe is the Windows version of Mullvad. Its Linux version is already "
                                    "installed. Find it in Show Apps."]
    assert not offer.installs


def test_a_vpn_not_installed_is_offered_with_an_introduction(offer):
    offer.program = {"title": "Mullvad", "vpn": "mullvad"}
    assert windows_file.open_file("mullvad.exe") == INSTALL_CODES["vpn"]
    intro = ("mullvad.exe is the Windows version of Mullvad. Windows programs can't run here, but Mullvad has a Linux "
             "version.\n\n")
    assert offer.installs == [("vpn", ("mullvad",), {"intro": intro})]


@pytest.mark.parametrize(("program", "text"), [
    ({"title": "GIMP", "flatpak": "org.gimp.GIMP"},
     "app.exe is the Windows version of GIMP. Windows programs can't run here, but GIMP has a Linux version, and it is "
     "already installed."),
    ({"title": "GIMP", "flatpak": "org.gimp.GIMP", "job": "editing photos"},
     "app.exe is a Windows program, and Windows programs can't run here. For editing photos, GIMP does the same job on "
     "Linux, and it is already installed."),
])
def test_a_linux_app_already_installed_is_offered_to_open(offer, program, text):
    offer.program, offer.record = program, {"where": "flathub", "package": "org.gimp.GIMP"}
    offer.screen.answers = ["ok"]
    assert windows_file.open_file("app.exe") == 0
    question = offer.screen.asked[0]
    assert question[0] == text + "\n\nRecommended: Open it."
    assert (question[1], question[2]) == ("Open GIMP", "Close")
    assert offer.opened == [{"where": "flathub", "package": "org.gimp.GIMP", "title": "GIMP"}]


def test_an_installed_linux_app_that_is_not_opened_ends_the_run(offer):
    offer.program, offer.record = {"title": "GIMP", "flatpak": "org.gimp.GIMP"}, {"where": "flathub", "package": "x"}
    offer.screen.answers = [None]
    assert windows_file.open_file("app.exe") == CLOSED_EXIT
    assert not offer.opened
    assert not offer.installs


@pytest.mark.parametrize(("program", "source", "how"), [
    ({"title": "GIMP", "flatpak": "org.gimp.GIMP"}, "Bazaar, the app store (Flathub)", "It updates by itself."),
    ({"title": "Art", "artcraft": "art"}, "ArtCraft",
     "ArtCraft's signature is checked first, and it updates once a day."),
])
def test_a_linux_app_to_install_names_where_it_comes_from(offer, program, source, how):
    offer.program = program
    offer.screen.answers = [None]
    assert windows_file.open_file("app.exe") == CLOSED_EXIT
    question = offer.screen.asked[0]
    name = program["title"]
    assert question[0] == (f"app.exe is the Windows version of {name}. Windows programs can't run here, but "
                                f"{name} has a Linux version. It comes from {source}.\n\n"
                                f"Recommended: Install {name}. {how}")
    assert (question[1], question[2]) == (f"Install {name}", "Cancel")


def test_a_linux_app_with_a_job_to_install_says_what_it_is_for(offer):
    offer.program = {"title": "GIMP", "flatpak": "org.gimp.GIMP", "job": "editing photos"}
    offer.screen.answers = [None]
    windows_file.open_file("app.exe")
    assert offer.screen.asked[0][0].startswith(
        "app.exe is a Windows program, and Windows programs can't run here. For editing photos, GIMP does the same "
        "job on Linux. It comes from Bazaar, the app store (Flathub).")


@pytest.mark.parametrize(("box", "box_exists"), [
    (("fedora", "Fedora", "Fedora box"), True),
    (("ubuntu", "Ubuntu", "Ubuntu box"), True),
    (("fedora", "Fedora", "Fedora box"), False),
])
def test_a_box_app_to_install_says_which_box_and_that_a_new_box_is_set_up_first(offer, box, box_exists):
    key, source, label = box
    offer.program, offer.box_exists = {"title": "Tool", key: "tool"}, box_exists
    offer.screen.answers = [None]
    windows_file.open_file("tool.exe")
    text = offer.screen.asked[0][0]
    assert f"It comes from {source}." in text
    goes = f"It goes in the {label} and updates with System Update."
    assert text.endswith(goes + ("" if box_exists else " Setup first."))


@pytest.mark.parametrize(("program", "code", "args"), [
    ({"title": "GIMP", "flatpak": "org.gimp.GIMP"}, "flathub", ("org.gimp.GIMP", "GIMP")),
    ({"title": "Art", "artcraft": "art"}, "artcraft", ("art",)),
    ({"title": "Tool", "fedora": "tool"}, "repo", ("rpm", "tool", "Tool")),
    ({"title": "Tool", "ubuntu": "tool-deb"}, "repo", ("deb", "tool-deb", "Tool")),
])
def test_the_chosen_install_is_the_one_for_where_the_app_comes_from(offer, program, code, args):
    offer.program = program
    offer.screen.answers = ["ok"]
    assert windows_file.open_file("app.exe") == INSTALL_CODES[code]
    assert offer.installs == [(code, args, {})]


def test_an_exe_gives_the_name_maker_and_words_its_version_block_carries(monkeypatch):
    entries = {b"ProductName": b" Zoom ", b"CompanyName": b"Zoom Video", b"FileDescription": b"Meetings",
               b"Comments": b"Chat\xff"}

    closed = []

    class FakePE:
        FileInfo = [[types.SimpleNamespace(StringTable=[types.SimpleNamespace(entries=entries)]),
                     types.SimpleNamespace()]]

        def __init__(self, path, fast_load):
            assert (path, fast_load) == ("/tmp/zoom.exe", True)

        def parse_data_directories(self, directories):
            assert directories == [windows_file.pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]

        def close(self):
            closed.append(True)

    monkeypatch.setattr(windows_file.pefile, "PE", FakePE)
    assert windows_file.read_exe("/tmp/zoom.exe") == {"name": "Zoom", "maker": "Zoom Video", "code": "",
                                                      "about": "Meetings Chat"}
    assert closed == [True]


def test_an_installer_that_cant_be_read_is_matched_by_its_file_name_and_the_reason_is_logged(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    broken = tmp_path / "setup.exe"
    broken.write_bytes(b"MZ and then nothing")

    def unreadable(path, fast_load):
        raise windows_file.pefile.PEFormatError("no PE header")

    monkeypatch.setattr(windows_file.pefile, "PE", unreadable)
    assert windows_file.read_installer(str(broken)) == {"name": "", "maker": "", "code": "", "about": ""}
    logged = common.LOG.read_text()
    assert f"Couldn't read the details inside {broken}, so it is matched by its file name: " in logged
    assert "no PE header" in logged
