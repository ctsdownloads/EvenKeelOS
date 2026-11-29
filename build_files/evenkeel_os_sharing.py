"""Shared folders: folders in your home folder that computers on a Home network can open, with one password."""
import json
import os
import pwd
import stat
from pathlib import Path

from evenkeel_os_ui import _, N_, answer, has_control_characters

STATE = Path("/etc/evenkeel-os/shared-folders.json")
SHARES = Path("/etc/samba/evenkeel-shares.conf")
SMB_CONF = Path("/etc/samba/smb.conf")
INCLUDE = f"include = {SHARES}"
MODES = {"ro": N_("Read only"), "rw": N_("Read and write")}
FIREWALL_SERVICE = "evenkeel-sharing"
NOT_IN_NAMES = set('[]"/\\:;|<>+=,*?%')
TAKEN = {"global", "homes", "printers", "print$", "ipc$"}
MIN_PASSWORD = 8
MAX_PASSWORD = 127
MAX_PATH_LENGTH = 1024


def load():
    """The saved list: {"on": bool, "folders": [{"path", "owner", "mode", "name"}], "passwords": [user names]}."""
    try:
        s = json.loads(STATE.read_text())
    except (OSError, ValueError):
        s = {}
    folders = [f for f in s.get("folders", []) if isinstance(f, dict) and f.get("mode") in MODES and
               all(isinstance(f.get(k), str) and clean(f[k]) for k in ("path", "owner", "name"))]
    return {"on": s.get("on") is True, "folders": folders,
            "passwords": [u for u in s.get("passwords", []) if isinstance(u, str)]}


def clean(text):
    """No control characters, and real text (a name in an old encoding can't be written to Samba's settings)."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return not has_control_characters(text)


def folder_problem(path, user):
    """Why user can't share path ("" when they can). path must already be the real path, with no shortcuts in it."""
    try:
        account = pwd.getpwnam(user)
        home = os.path.realpath(account.pw_dir)
        st = os.lstat(path)
    except (KeyError, OSError):
        return _("That folder wasn't found.")
    problems = ((unshareable_name(path), _("That folder's name can't be shared. Rename it or pick another.")),
                (not stat.S_ISDIR(st.st_mode), _("Pick a folder, not a file.")),
                (path == home or not path.startswith(home + "/"), _("Pick a folder inside your home folder.")),
                (any(part.startswith(".") for part in path[len(home) + 1:].split("/")),
                 _("Hidden folders hold settings and keys. They can't be shared.")),
                (st.st_uid != account.pw_uid, _("That folder belongs to someone else.")))
    return next((text for found, text in problems if found), "")


def unshareable_name(path):
    return not path.startswith("/") or os.path.realpath(path) != path or not clean(path) or "%" in path \
        or "\\" in path or path != path.strip() or len(path) > MAX_PATH_LENGTH


def share_name(path, taken):
    """The name other computers show: the folder's own name, made safe and different from the others."""
    base = "".join(" " if c in NOT_IN_NAMES or not clean(c) else c for c in os.path.basename(path))
    base = " ".join(base.split())[:60] or "Shared folder"
    if base.lower() in TAKEN:
        base += " folder"
    taken = {t.lower() for t in taken}
    name, n = base, 2
    while name.lower() in taken:
        name, n = f"{base} {n}", n + 1
    return name


def shares_conf(state):
    """SHARES for the saved list; folders whose owner has no sharing password are left out."""
    out = ["# Written by Wheelhouse, Shared folders. Changes here are replaced.\n"]
    for f in state["folders"]:
        if f["owner"] not in state["passwords"]:
            continue
        out.append(f"\n[{f['name']}]\n\tpath = {f['path']}\n\tvalid users = {f['owner']}\n"
                   f"\tread only = {'yes' if f['mode'] == 'ro' else 'no'}\n\tbrowseable = yes\n")
    return "".join(out)


def set_up():
    """Whether smb.conf still reads the folder list (it was replaced on this computer if not)."""
    try:
        return any(line.strip() == INCLUDE for line in SMB_CONF.read_text().splitlines())
    except OSError:
        return False


def running():
    """Whether Samba is running, or starting (its start may still be waiting in systemd's queue)."""
    state = answer(["systemctl", "is-active", "smb.service"])
    queued = answer(["systemctl", "list-jobs", "--no-legend", "smb.service"])
    if state is None or queued is None:
        return False
    return state.stdout.strip() in ("active", "activating", "reloading") or bool(queued.stdout.strip())
