"""evenkeel-os-requested: which of the given packages the newest system version has in a request list."""
import runpy
import sys

import evenkeel_os_health as health
import evenkeel_os_ui
import pytest
from shell_stand_ins import BUILD_FILES

requested = evenkeel_os_ui.load_program("build_files/evenkeel-os-requested", "evenkeel_os_requested")
USAGE = "usage: evenkeel-os-requested requested-packages|requested-base-removals PACKAGE..."


def test_only_the_packages_asked_about_that_the_newest_version_requests_are_named(monkeypatch, capsys):
    monkeypatch.setattr(health, "deployments", lambda timeout: timeout is None and [
        {"requested-base-removals": ["noopenh264", "ffmpeg-free", "other"]}, {"requested-base-removals": ["x265"]}])
    asked = ["evenkeel-os-requested", "requested-base-removals", "x265", "ffmpeg-free", "noopenh264"]
    assert requested.main(asked) == 0
    assert capsys.readouterr().out == "ffmpeg-free noopenh264\n"


def test_a_list_the_version_lacks_names_nothing(monkeypatch, capsys):
    monkeypatch.setattr(health, "deployments", lambda timeout: [{}])
    assert requested.main(["evenkeel-os-requested", "requested-packages", "ffmpeg"]) == 0
    assert capsys.readouterr().out == "\n"


def test_no_answer_from_rpm_ostree_fails_and_names_nothing(monkeypatch, capsys):
    monkeypatch.setattr(health, "deployments", lambda timeout: None)
    assert requested.main(["evenkeel-os-requested", "requested-packages", "ffmpeg"]) == (
        "rpm-ostree status gave no system versions")
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("arguments", [["evenkeel-os-requested"], ["evenkeel-os-requested", "requested-packages"],
                                       ["evenkeel-os-requested", "anything", "ffmpeg"]])
def test_anything_else_gives_the_usage(arguments):
    assert requested.main(arguments) == USAGE


def test_it_runs_as_a_program(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["evenkeel-os-requested"])
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(BUILD_FILES / "evenkeel-os-requested"), run_name="__main__")
    assert stopped.value.code == USAGE
