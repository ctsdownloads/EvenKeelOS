import base64
import hashlib
import json
import os
import runpy
import stat

import evenkeel_os_ui
import evenkeel_os_webcam as webcam
import pytest
from conftest import BUILD_FILES

pack = evenkeel_os_ui.load_program("build_files/pack-webcam-control.py", "pack_webcam_control")
FILE_MODE, FOLDER_MODE = 0o644, 0o755


@pytest.fixture
def folders(open_folder):
    """Brave's and Chrome's policy folders, neither there yet."""
    return (open_folder / "brave" / "managed", open_folder / "chrome" / "managed")


def test_the_policy_makes_each_browser_install_the_shipped_extension_from_the_copy_in_etc():
    pem = (BUILD_FILES / "webcam-control-public.pem").read_text().split("-----")[2]
    digest = hashlib.sha256(base64.b64decode("".join(pem.split()))).hexdigest()[:32]
    assert "".join(chr(ord("a") + int(c, 16)) for c in digest) == webcam.EXTENSION_ID
    assert f"{pack.SITE}/{pack.UPDATE}" == webcam.UPDATE_URL
    assert json.loads(webcam.policy_text()) == {
        "ExtensionInstallForcelist": [f"{webcam.EXTENSION_ID};{webcam.UPDATE_URL}"]}


def test_the_switch_writes_the_brave_and_chrome_policy_folders():
    assert [str(f) for f in webcam.POLICY_FOLDERS] == ["/etc/brave/policies/managed",
                                                       "/etc/opt/chrome/policies/managed"]


def test_on_writes_both_files_readable_by_everyone_and_makes_the_folders(folders):
    old = os.umask(0o077)       # a strict umask for root still leaves both readable to the browsers
    try:
        webcam.turn(True, folders)
    finally:
        os.umask(old)
    for folder in folders:
        assert (folder / webcam.POLICY_NAME).read_text() == webcam.policy_text()
        assert stat.S_IMODE((folder / webcam.POLICY_NAME).stat().st_mode) == FILE_MODE
        assert [stat.S_IMODE(f.stat().st_mode) for f in (folder, folder.parent)] == [FOLDER_MODE] * 2
        assert [p.name for p in folder.iterdir()] == [webcam.POLICY_NAME]       # no part-written file left
    assert webcam.is_on(folders)


def test_on_again_rewrites_a_changed_file_and_leaves_other_policies_alone(folders):
    folders[0].mkdir(parents=True)
    (folders[0] / "other.json").write_text("{}")
    (folders[0] / webcam.POLICY_NAME).write_text("{}")
    assert not webcam.is_on(folders)
    webcam.turn(True, folders)
    assert webcam.is_on(folders)
    assert (folders[0] / "other.json").read_text() == "{}"


def test_off_takes_out_both_files_and_only_them_and_off_twice_is_fine(folders):
    webcam.turn(True, folders)
    (folders[1] / "other.json").write_text("{}")
    webcam.turn(False, folders)
    webcam.turn(False, folders)
    assert [p.name for f in folders for p in f.iterdir()] == ["other.json"]
    assert not webcam.is_on(folders)


def test_it_is_off_with_neither_file_and_mixed_with_one_or_a_changed_one(folders):
    assert webcam.state(folders) == "off"
    webcam.turn(True, folders[:1])
    assert webcam.state(folders) == "mixed"
    webcam.turn(True, folders)
    (folders[1] / webcam.POLICY_NAME).write_text("{}")
    assert webcam.state(folders) == "mixed"
    assert not webcam.is_on(folders)


def test_a_file_or_folder_the_browsers_cant_read_is_not_on(folders):
    webcam.turn(True, folders)
    os.chmod(folders[0] / webcam.POLICY_NAME, 0o600)
    assert webcam.state(folders) == "mixed"
    os.chmod(folders[0] / webcam.POLICY_NAME, FILE_MODE)
    os.chmod(folders[1], 0o700)
    assert webcam.state(folders) == "mixed"
    os.chmod(folders[1], FOLDER_MODE)
    assert webcam.state(folders) == "on"


def test_when_the_second_browser_cant_be_written_the_first_is_taken_out_again(folders):
    folders[1].parent.mkdir(parents=True)
    folders[1].write_text("not a folder")
    with pytest.raises(NotADirectoryError):      # the write's own error, not one from undoing it
        webcam.turn(True, folders)
    assert not (folders[0] / webcam.POLICY_NAME).exists()
    assert webcam.state(folders) == "off"


def test_a_write_that_fails_leaves_no_part_written_file_and_says_so(folders, monkeypatch):
    def refuse(_part, _name):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="disk full"):
        webcam.write_policy(folders[0])
    assert list(folders[0].iterdir()) == []


@pytest.mark.parametrize(("installed", "found"), [
    ((0, 0), ["com.brave.Browser", "com.google.Chrome"]), ((1, 0), ["com.google.Chrome"]), ((1, 1), [])])
def test_the_browsers_installed_are_the_flathub_ones_that_answer(commands, installed, found):
    for (app, _name), code in zip(webcam.BROWSERS.values(), installed, strict=True):
        commands.answer("flatpak", "info", app, returncode=code)
    assert webcam.browsers_installed() == found


OLD_POLICY = '{"ExtensionInstallForcelist": ["khikbgmfilohijbdfaiekgkfifhalmip;' + webcam.UPDATE_URL + '"]}\n'


def test_at_start_a_policy_for_the_old_extension_is_moved_to_the_shipped_one_in_both_browsers(folders):
    for folder in folders:
        folder.mkdir(parents=True)
        (folder / webcam.POLICY_NAME).write_text(OLD_POLICY)
    webcam.refresh(folders)
    assert webcam.state(folders) == "on"
    assert all(webcam.EXTENSION_ID in (f / webcam.POLICY_NAME).read_text() for f in folders)


def test_at_start_a_browser_without_the_policy_is_not_given_it(folders):
    webcam.turn(True, folders)
    (folders[1] / webcam.POLICY_NAME).unlink()
    webcam.refresh(folders)
    assert webcam.written(folders[0] / webcam.POLICY_NAME)
    assert not (folders[1] / webcam.POLICY_NAME).exists()


def test_at_start_off_stays_off_and_on_is_left_as_it_is(folders):
    webcam.refresh(folders)
    assert webcam.state(folders) == "off"
    assert not any(f.exists() for f in folders)
    webcam.turn(True, folders)
    before = [(f / webcam.POLICY_NAME).stat().st_mtime_ns for f in folders]
    webcam.refresh(folders)
    assert [(f / webcam.POLICY_NAME).stat().st_mtime_ns for f in folders] == before


def test_the_start_job_runs_the_refresh_with_the_image_s_own_copy():
    service = (BUILD_FILES / "evenkeel-os-webcam-control.service").read_text()
    assert "ExecStart=/usr/bin/python3 -I /usr/lib/evenkeel-os/evenkeel_os_webcam.py\n" in service
    assert (BUILD_FILES / "evenkeel_os_webcam.py").read_text().endswith('if __name__ == "__main__":\n    refresh()\n')


def test_run_as_a_program_it_refreshes_and_leaves_a_computer_without_the_policy_alone():
    policies = [f / webcam.POLICY_NAME for f in webcam.POLICY_FOLDERS]
    if any(p.exists() for p in policies):
        pytest.skip("this computer has the browser policy; the test never touches the real one")
    runpy.run_path(webcam.__file__, run_name="__main__")
    assert not any(p.exists() for p in policies)
