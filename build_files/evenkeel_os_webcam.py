"""Webcam Control in Brave and Chrome: the policy file its switch adds to each, and which of the two is installed."""
import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path

EXTENSION_ID = "cpobopmjdmphjcjkkkejfhhkdeahlfnf"
# Brave and Chrome from Flathub see the computer's /etc at /run/host/etc; the copy job keeps the extension there.
UPDATE_URL = "file:///run/host/etc/evenkeel-os/webcam-control/update.xml"
POLICY_NAME = "evenkeel-os-webcam-control.json"
POLICY_FOLDERS = (Path("/etc/brave/policies/managed"), Path("/etc/opt/chrome/policies/managed"))
# Both from Flathub. Chrome there is Google's own Chrome, put in its package by volunteers, not by Google.
BROWSERS = {"brave": ("com.brave.Browser", "Brave"), "chrome": ("com.google.Chrome", "Google Chrome")}


def policy_text():
    return json.dumps({"ExtensionInstallForcelist": [f"{EXTENSION_ID};{UPDATE_URL}"]}, indent=2) + "\n"


def written(path):
    """The file as the switch writes it, and open to everyone: the browsers read it as you, so root must check that."""
    try:
        if path.read_text() != policy_text() or not path.stat().st_mode & stat.S_IROTH:
            return False
        return all(p.stat().st_mode & stat.S_IXOTH for p in path.parents)
    except OSError:
        return False


def state(folders=None):
    """"on" when both browsers have the file as written, "off" when neither has it, "mixed" for anything else."""
    files = [f / POLICY_NAME for f in folders or POLICY_FOLDERS]
    if all(written(f) for f in files):
        return "on"
    return "mixed" if any(f.exists() for f in files) else "off"


def is_on(folders=None):
    return state(folders) == "on"


def write_policy(folder):
    """Written whole or not at all, on disk before it's in place, readable by everyone."""
    for missing in reversed([p for p in (folder, *folder.parents) if not p.exists()]):
        missing.mkdir()
        os.chmod(missing, 0o755)        # whatever root's umask is
    fd, part = tempfile.mkstemp(dir=folder, prefix=".webcam-control-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(policy_text())
            f.flush()
            os.fsync(f.fileno())
        os.chmod(part, 0o644)
        os.replace(part, folder / POLICY_NAME)
    except OSError:
        Path(part).unlink(missing_ok=True)
        raise


def remove(folders):
    for folder in folders:
        (folder / POLICY_NAME).unlink(missing_ok=True)


def turn(on, folders=None):
    """Add the extension to both browsers, never to one only, or take it out; the browsers do the rest themselves."""
    folders = folders or POLICY_FOLDERS
    if not on:
        remove(folders)
        return
    done = []
    try:
        for folder in folders:
            write_policy(folder)
            done.append(folder)
    except OSError:
        remove(done)        # the folders written, not the one that failed
        raise


def refresh(folders=None):
    """At every start, a policy file left from an older image is rewritten for this image's extension; none is added."""
    for folder in folders or POLICY_FOLDERS:
        if (folder / POLICY_NAME).exists() and not written(folder / POLICY_NAME):
            write_policy(folder)


def browsers_installed():
    """Brave and Chrome from Flathub, the ones installed."""
    return [app for app, _name in BROWSERS.values()
            if subprocess.run(["flatpak", "info", app], capture_output=True, check=False).returncode == 0]


if __name__ == "__main__":
    refresh()
