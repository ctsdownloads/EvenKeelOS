"""The start menu's icons follow the text size: evenkeel-os-text-size, run against stand-in gsettings and dconf."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REAL, REAL_POPEN = subprocess.run, subprocess.Popen  # taken before any test: conftest replaces both
WATCH = Path(__file__).resolve().parent.parent / "build_files" / "evenkeel-os-text-size"
ARC, LOGO = "org.gnome.shell.extensions.arcmenu", "org.gnome.shell.extensions.logo-menu"
FOLDERS = {"/org/gnome/shell/extensions/arcmenu/": ARC, "/org/gnome/shell/extensions/Logo-menu/": LOGO}
KEYS = {ARC: ["menu-button-icon-size", "icon-size-apps", "icon-size-shortcuts", "icon-size-buttons",
              "icon-size-categories", "icon-size-misc", "show-user-avatar"],
        LOGO: ["menu-button-icon-size", "use-custom-icon"]}
# gsettings and dconf as the watcher uses them, keeping the person's settings in one JSON file
STAND_IN = """
import json, sys
path, tool, args = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(path) as f:
    s = json.load(f)
keys, user, out = s["keys"], s["user"], ""
if tool == "dconf":
    folder, _, key = args[1].rpartition("/")
    out = user.get(s["folders"][folder + "/"] + " " + key, "")
elif args[0] == "get":
    out = s["scale"]
elif args[0] == "list-keys":
    if args[1] not in keys:
        sys.exit(1)
    out = "\\n".join(keys[args[1]])
elif args[0] in ("set", "reset"):
    if args[2] in s["refuse"]:
        sys.exit(1)
    if args[0] == "set":
        user[args[1] + " " + args[2]] = args[3]
    else:
        user.pop(args[1] + " " + args[2], None)
print(out)
with open(path, "w") as f:
    json.dump(s, f)
"""


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    """The person's settings (scale, keys, user, refuse), and a way to run the watcher once against them."""
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (tmp_path / "stand_in.py").write_text(STAND_IN)
    for tool in ("gsettings", "dconf"):
        (bin_dir / tool).write_text(f'#!/bin/sh\n[ "$1" = monitor ] && exit 0\nexec {sys.executable} '
                                    f'{tmp_path}/stand_in.py {tmp_path}/settings.json {tool} "$@"\n')
        (bin_dir / tool).chmod(0o755)
    settings = {"scale": "1.0", "keys": KEYS, "user": {}, "refuse": [], "folders": FOLDERS}

    def watch_once():
        (tmp_path / "settings.json").write_text(json.dumps(settings))
        env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}",
               "XDG_STATE_HOME": str(tmp_path / "state")}
        done = REAL(["bash", str(WATCH)], env=env, capture_output=True, text=True, timeout=30, check=False)
        settings.update(json.loads((tmp_path / "settings.json").read_text()))
        return done
    watch_once.state = tmp_path / "state" / "evenkeel-os" / "text-size"
    return settings, watch_once


def test_bigger_text_grows_every_menu_size_by_the_same_amount(desktop):
    settings, watch_once = desktop
    settings["scale"] = "1.45"
    assert watch_once().returncode == 1        # the watch "stopped" at once here, so systemd would start it again
    assert settings["user"] == {f"{ARC} icon-size-apps": "23",
                             f"{ARC} icon-size-shortcuts": "23", f"{ARC} icon-size-buttons": "23",
                             f"{ARC} icon-size-categories": "35", f"{ARC} icon-size-misc": "23",
                             f"{LOGO} menu-button-icon-size": "36"}


def test_back_to_normal_text_puts_the_menus_own_sizes_back_even_off_by_rounding(desktop):
    settings, watch_once = desktop
    settings["scale"] = "2.0"
    watch_once()
    settings["scale"] = "1.0000000000000002"
    watch_once()
    assert settings["user"] == {}


def test_a_size_the_person_picked_stays_and_is_never_taken_over_again(desktop):
    settings, watch_once = desktop
    settings["user"][f"{ARC} icon-size-apps"] = "40"
    settings["scale"] = "1.5"
    watch_once()
    assert settings["user"][f"{ARC} icon-size-apps"] == "40"
    assert settings["user"][f"{ARC} icon-size-shortcuts"] == "24"
    settings["scale"] = "1.0"
    watch_once()
    assert settings["user"] == {f"{ARC} icon-size-apps": "40"}


def test_a_menu_that_is_not_installed_is_skipped(desktop):
    settings, watch_once = desktop
    settings["keys"] = {LOGO: KEYS[LOGO]}
    settings["scale"] = "2.0"
    watch_once()
    assert settings["user"] == {f"{LOGO} menu-button-icon-size": "50"}


def test_a_size_that_could_not_be_changed_is_still_followed_next_time(desktop):
    settings, watch_once = desktop
    settings["scale"] = "1.5"
    watch_once()
    settings["refuse"] = ["icon-size-apps"]
    settings["scale"] = "2.0"
    watch_once()
    settings["refuse"] = []
    settings["scale"] = "1.0"
    watch_once()
    assert settings["user"] == {}


@pytest.mark.parametrize(("now", "after"), [("29", None), ("33", "33")])
def test_the_windows_start_button_size_it_used_to_set_goes_back_unless_the_person_changed_it(desktop, now, after):
    settings, watch_once = desktop
    watch_once.state.parent.mkdir(parents=True)
    watch_once.state.write_text(f"{ARC} menu-button-icon-size 29\n{ARC} icon-size-apps 23\n")
    settings["user"] = {f"{ARC} menu-button-icon-size": now, f"{ARC} icon-size-apps": "23"}
    settings["scale"] = "1.45"
    watch_once()
    assert settings["user"].get(f"{ARC} menu-button-icon-size") == after
    assert settings["user"][f"{ARC} icon-size-apps"] == "23"
    assert f"{ARC} menu-button-icon-size" not in watch_once.state.read_text()
