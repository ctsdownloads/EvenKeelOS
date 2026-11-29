import pytest
from evenkeel_os_packages import windows_file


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
