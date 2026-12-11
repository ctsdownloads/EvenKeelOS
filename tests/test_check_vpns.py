import json
import re
import runpy
import shutil
import subprocess
import sys

import evenkeel_os_ui
import pytest
import shell_stand_ins

CHECK = "build_files/check-vpns.py"
HELPER = "/usr/libexec/evenkeel-os-vpn"
BUILD_FILES = shell_stand_ins.BUILD_FILES
# The image's own Fedora version, from the base image the Containerfile builds on.
FEDORA = re.search(r"^ARG BASE_IMAGE=.*:(\d+)$", (BUILD_FILES.parent / "Containerfile").read_text(), re.M)[1]
VPNS = len(json.loads((BUILD_FILES / "vpns.json").read_text()))


@pytest.fixture
def run_check(monkeypatch, capsys, tmp_path):
    """Runs the build check with the VPN helper and lists taken from this repository; gives its exit code and output."""
    if not shutil.which("gpg"):
        pytest.skip("the signing keys are read with gpg")
    real_load = evenkeel_os_ui.load_program

    def load_repo_helper(path, name):
        vpn_tool = real_load(BUILD_FILES / "evenkeel-os-vpn" if str(path) == HELPER else path, name)
        vpn_tool.LIST, vpn_tool.KEYS = BUILD_FILES / "vpns.json", BUILD_FILES / "vpn-keys"
        return vpn_tool

    monkeypatch.setattr(evenkeel_os_ui, "load_program", load_repo_helper)
    monkeypatch.setattr(sys, "argv", [CHECK])
    monkeypatch.setattr(subprocess, "run", shell_stand_ins.REAL)        # the signing keys are read by the real gpg
    monkeypatch.setattr(subprocess, "Popen", shell_stand_ins.REAL_POPEN)
    monkeypatch.setenv("GNUPGHOME", str(tmp_path))
    monkeypatch.setattr("platform.freedesktop_os_release", lambda: {"VERSION_ID": FEDORA})

    def checked():
        try:
            runpy.run_path(CHECK, run_name="__main__")
            code = 0
        except SystemExit as stopped:
            code = stopped.code
        return code, capsys.readouterr().out
    return checked


def test_the_vpns_of_this_image_pass_the_build_check(run_check):
    code, out = run_check()
    assert code == 0
    assert out.startswith(f"Get a VPN: {VPNS} VPNs, every signing key is the pinned one")


def test_removing_a_vpn_that_leaves_its_folder_behind_fails_the_build(monkeypatch, run_check):
    real_load = evenkeel_os_ui.load_program

    def load_forgetful_helper(path, name):
        vpn_tool = real_load(path, name)
        vpn_tool.remove = lambda name, vpn: None
        return vpn_tool

    monkeypatch.setattr(evenkeel_os_ui, "load_program", load_forgetful_helper)
    code, out = run_check()
    assert code == 1
    assert "ERROR: Get a VPN check failed:\n  - removing a VPN leaves the folder it made\n" in out
