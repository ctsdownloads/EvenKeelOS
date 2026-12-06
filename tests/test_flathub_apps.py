"""The default Flathub apps: evenkeel-os-flathub-apps, run with a stand-in flatpak that keeps its apps in a file."""
import os
import subprocess
from pathlib import Path

import pytest

REAL, REAL_POPEN = subprocess.run, subprocess.Popen  # taken before any test: conftest replaces both
SCRIPT = Path(__file__).resolve().parent.parent / "build_files" / "evenkeel-os-flathub-apps"
# flatpak as the script uses it: info answers from the installed file, install and uninstall change it
STAND_IN = """#!/usr/bin/bash
echo "$*" >> "$FAKE/calls"
case $1 in
  info) grep -qx "$3" "$FAKE/installed" ;;
  install) [ ! -e "$FAKE/offline" ] || exit 1; shift 5; printf '%s\\n' "$@" >> "$FAKE/installed" ;;
  uninstall) grep -vx "$5" "$FAKE/installed" > "$FAKE/left"; mv "$FAKE/left" "$FAKE/installed" ;;
esac
"""
CHANGES = "# changes\n-de.haeckerfelix.Shortwave\n-org.gnome.Podcasts\n+org.onlyoffice.desktopeditors\n"


@pytest.fixture
def box(tmp_path, monkeypatch):
    """The app lists, the folder that remembers, and the stand-in flatpak, each in its own folder."""
    monkeypatch.setattr(subprocess, "run", REAL)
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    for folder in ("share", "state", "fake", "bin"):
        (tmp_path / folder).mkdir()
    apps = "# apps\nio.github.mrvladus.List\norg.onlyoffice.desktopeditors\n"
    (tmp_path / "share" / "flathub-apps.txt").write_text(apps)
    (tmp_path / "share" / "flathub-app-changes.txt").write_text(CHANGES)
    (tmp_path / "fake" / "installed").write_text("")
    flatpak = tmp_path / "bin" / "flatpak"
    flatpak.write_text(STAND_IN)
    flatpak.chmod(0o755)
    return tmp_path


def run_script(box):
    """Runs the script once; its exit code."""
    env = {**os.environ, "PATH": f"{box / 'bin'}:{os.environ['PATH']}", "FAKE": str(box / "fake")}
    done = REAL(["bash", str(SCRIPT), str(box / "share"), str(box / "state")], env=env, capture_output=True,
                text=True, check=False)
    return done.returncode


def calls(box):
    """What was asked of flatpak, then forgotten."""
    log = box / "fake" / "calls"
    asked = log.read_text().splitlines() if log.exists() else []
    log.unlink(missing_ok=True)
    return asked


def test_a_new_computer_gets_the_list_and_counts_every_change_as_made(box):
    assert run_script(box) == 0
    assert calls(box) == ["install --system --noninteractive -y flathub io.github.mrvladus.List "
                          "org.onlyoffice.desktopeditors"]
    assert (box / "state" / "flathub-app-changes-done").read_text() == "".join(CHANGES.splitlines(True)[1:])
    assert run_script(box) == 0
    assert calls(box) == []


def test_a_computer_installed_earlier_makes_each_change_once(box):
    (box / "state" / "flathub-apps-installed").touch()
    (box / "fake" / "installed").write_text("de.haeckerfelix.Shortwave\nio.github.mrvladus.List\n")
    assert run_script(box) == 0
    assert calls(box) == [
        "info --system de.haeckerfelix.Shortwave", "uninstall --system --noninteractive -y de.haeckerfelix.Shortwave",
        "info --system org.gnome.Podcasts",
        "info --system org.onlyoffice.desktopeditors",
        "install --system --noninteractive -y flathub org.onlyoffice.desktopeditors"]
    assert (box / "fake" / "installed").read_text() == "io.github.mrvladus.List\norg.onlyoffice.desktopeditors\n"
    assert run_script(box) == 0
    assert calls(box) == []


def test_an_app_already_there_is_not_installed_again(box):
    (box / "state" / "flathub-apps-installed").touch()
    (box / "state" / "flathub-app-changes-done").write_text("-de.haeckerfelix.Shortwave\n-org.gnome.Podcasts\n")
    (box / "fake" / "installed").write_text("org.onlyoffice.desktopeditors\n")
    assert run_script(box) == 0
    assert calls(box) == ["info --system org.onlyoffice.desktopeditors"]


def test_an_app_taken_out_by_its_owner_stays_out_after_its_change(box):
    (box / "state" / "flathub-apps-installed").touch()
    (box / "state" / "flathub-app-changes-done").write_text(CHANGES)
    assert run_script(box) == 0
    assert calls(box) == []


def test_a_failed_install_is_tried_again_at_the_next_run(box):
    (box / "state" / "flathub-apps-installed").touch()
    (box / "fake" / "offline").touch()
    assert run_script(box) != 0
    made = (box / "state" / "flathub-app-changes-done").read_text()
    assert made == "-de.haeckerfelix.Shortwave\n-org.gnome.Podcasts\n"
    calls(box)
    (box / "fake" / "offline").unlink()
    assert run_script(box) == 0
    assert calls(box)[-1] == "install --system --noninteractive -y flathub org.onlyoffice.desktopeditors"


def test_a_line_that_is_not_a_change_stops_it(box):
    (box / "state" / "flathub-apps-installed").touch()
    (box / "share" / "flathub-app-changes.txt").write_text("org.gnome.Podcasts\n")
    assert run_script(box) != 0
    assert calls(box) == []


def test_a_new_computer_with_no_internet_tries_again(box):
    (box / "fake" / "offline").touch()
    assert run_script(box) != 0
    assert not (box / "state" / "flathub-apps-installed").exists()


def test_the_shipped_changes_match_the_shipped_list():
    """Each +app is a default app and each -app no longer is, so older computers end up like new ones."""
    folder = SCRIPT.parent
    apps = [a for a in (folder / "flathub-apps.txt").read_text().splitlines() if a and not a.startswith("#")]
    changes = [c for c in (folder / "flathub-app-changes.txt").read_text().splitlines() if c and not c.startswith("#")]
    assert all(c == c.strip() and c[0] in "+-" for c in changes)
    assert all(c[1:] in apps for c in changes if c[0] == "+")
    assert not any(c[1:] in apps for c in changes if c[0] == "-")
    assert len(set(changes)) == len(changes)
