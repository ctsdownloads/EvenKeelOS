"""Spotting an app that is already installed."""
import re
import shlex
import subprocess

import evenkeel_os_health as health
from evenkeel_os_ui import _, ask, launch, say
from evenkeel_os_packages import app_list, boxes, common, update_notes

# Only version characters: a version is read from the downloaded file and goes into rpm's Lua below.
VERSION = re.compile(r"^[\w.+~^:-]+$")
RPM_VERSION = "%{EPOCHNUM}:%{VERSION}-%{RELEASE}"          # epoch:version-release, as compare() takes it


def box_version(kind, name):
    """Version of a package in its box ('' if not installed there, or no box)."""
    box = common.BOXES[kind]["name"]
    if not boxes.box_exists(box):
        return ""
    if kind == "rpm":
        cmd = f"rpm -q --qf '{RPM_VERSION}' {shlex.quote(name)}"
    else:
        cmd = f"dpkg-query -W -f='${{db:Status-Status}} ${{Version}}' {shlex.quote(name)}"
    r = subprocess.run(boxes.in_box(box, "sh", "-c", cmd), capture_output=True, text=True, check=False)
    out = r.stdout.strip()
    if r.returncode != 0 or not out:
        return ""
    if kind == "deb":
        state, _sep, ver = out.partition(" ")
        return ver if state == "installed" else ""
    return out


def host_version(name):
    r = subprocess.run(["rpm", "-q", "--qf", RPM_VERSION, name], capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def compare(kind, a, b):
    """-1, 0 or 1 as version a is older, the same or newer than b."""
    if a == b or not all(VERSION.match(v) for v in (a, b)):
        return 0
    if kind == "rpm":
        lua = f"%{{lua: print(rpm.vercmp('{a}', '{b}'))}}"
        r = subprocess.run(["rpm", "--eval", lua], capture_output=True, text=True, check=False)
        try:
            return max(-1, min(1, int(r.stdout.strip())))
        except ValueError:
            return 0
    box = common.BOXES["deb"]["name"]
    for op, outcome in (("lt", -1), ("gt", 1)):
        cmp = boxes.in_box(box, "dpkg", "--compare-versions", a, op, b)
        if subprocess.run(cmp, capture_output=True, check=False).returncode == 0:
            return outcome
    return 0


def plain_version(v):
    """A version without its leading epoch, which people don't need to see ('0:1.2-3' -> '1.2-3')."""
    return re.sub(r"^\d+:", "", v)


def system_requested():
    """Package names added to the version that starts next, or None if rpm-ostree can't say."""
    ds = health.deployments()
    return health.requested(ds[0]) if ds else None


def flatpak_installed(app_id):
    return bool(app_id) and subprocess.run(["flatpak", "info", app_id], capture_output=True,
                                           check=False).returncode == 0


def norm_name(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def open_app(entry):
    """Start an installed app the way its app grid entry does. False when it has no window to open."""
    if entry["where"] in common.FLATPAK_PLACES:
        cmd = ["flatpak", "run", entry["package"]]
    else:
        files = [common.launcher(entry["where"], a) for a in entry.get("apps", [])]
        f = next((f for f in files if f.exists()), None)
        if not f:
            return False
        cmd = ["gio", "launch", str(f)]
    try:
        launch(cmd)
    except OSError:
        say(_("{title} didn't open.").format(title=entry["title"]), kind="error")
    return True


def from_bazaar(pkg, info, title, record):
    """The app is already installed from Bazaar: 'ok' opens it, 'extra' installs the file too, None stops."""
    a = ask(_("{title} is already installed from Bazaar, the app store.\n\nRecommended: Open it.").format(title=title)
            + "\n\n" + update_notes.second_copy(pkg, info, _("Install the file too")),
            ok=_("Open it"), extra=_("Install the file too"))
    if a == "ok":
        open_app(record)
    return a


STOP_OK = (False, "", 0)
STOP_CANCELLED = (False, "", 1)


def install_anyway(answer):
    """The result when the person may install the file as well: only the extra button does that."""
    return (True, "install", 0) if answer == "extra" else STOP_CANCELLED


def on_system(pkg, title, records):
    """Already installed on the system itself: nothing to do, or an update to offer. None if it is not."""
    version = host_version(pkg.name) if pkg.kind == "rpm" else ""
    if not version:
        return None
    mine = next((r for r in records if r["where"] == "system" and r["package"] == pkg.name), None)
    if not mine:
        say(_("{title} is already part of EvenKeelOS. Nothing to install.").format(title=title))
        return STOP_OK
    if mine.get("from_fedora"):
        say(_("{title} is already installed from Fedora and stays up to date. You don't need this file.")
            .format(title=title))
        return STOP_OK
    c = compare("rpm", pkg.evr, version)
    if c <= 0:
        say(_("{title} is already installed. This file is the same version.").format(title=title) if c == 0 else
            _("{title} is already installed. This file is older than the one installed.").format(title=title))
        return STOP_OK
    if ask(_("Update {title} to the newer version in this file?\n\nNeeds your password and a restart.")
           .format(title=title), ok=_("Update")) != "ok":
        return STOP_CANCELLED
    return True, "system-update", 0


def open_or_reinstall(title, mine):
    """The same version is in the box: open it, or install it again."""
    a = ask(_("{title} is already installed.\n\nRecommended: Open it.\n\nOr Reinstall: installs it again "
              "from this file. Only needed if it isn't working.").format(title=title),
            ok=_("Open it"), extra=_("Reinstall"))
    if a == "ok":
        if not open_app(mine):
            say(_("{title} has no window to open. It is a tool other apps use.").format(title=title))
        return STOP_OK
    return (True, "reinstall", 0) if a == "extra" else STOP_CANCELLED


def confirm_newer(title):
    """The file is newer than the app in the box: offer the update."""
    if ask(_("Update {title} to the newer version in this file?").format(title=title), ok=_("Update")) != "ok":
        return STOP_CANCELLED
    return True, "update", 0


def confirm_older(title):
    """The file is older than the app in the box: offer to go back to it."""
    if ask(_("This file is an older version of {title} than the one you have.\n\nInstall the older version: "
             "replaces yours. Only do this if the newer one has a problem.").format(title=title),
           ok=_("Install the older version")) != "ok":
        return STOP_CANCELLED
    return True, "older", 0


def in_own_box(pkg, info, title, records):
    """Already installed in the box for this kind of file: open, update or go back. None if it is not."""
    box_ver = box_version(pkg.kind, pkg.name)
    if not box_ver:
        return None
    ours = common.BOXES[pkg.kind]["name"]
    mine = next((r for r in records if r["where"] == ours and r["package"] == pkg.name),
                {"title": title, "where": ours, "apps": list(info["apps"])})
    c = compare(pkg.kind, pkg.evr, box_ver)
    if c == 0:
        return open_or_reinstall(title, mine)
    return confirm_newer(title) if c > 0 else confirm_older(title)


def from_flathub_copy(pkg, info, record):
    """The app is installed from Flathub: open it, or install the file too."""
    a = from_bazaar(pkg, info, record["title"], record)
    return STOP_OK if a == "ok" else install_anyway(a)


def from_other_box(pkg, info, record):
    """The app is installed in the other box: open it, or install the file here too."""
    if record["where"] == common.BOXES["rpm"]["name"]:
        head = _("{title} is already installed from an .rpm file.")
    else:
        head = _("{title} is already installed from a .deb file.")
    a = ask(head.format(title=record["title"]) + "\n\n" + _("Recommended: Open it.") + "\n\n" +
            update_notes.second_copy(pkg, info, _("Install it here too")),
            ok=_("Open it"), extra=_("Install it here too"))
    if a == "ok":
        open_app(record)
        return STOP_OK
    return install_anyway(a)


def elsewhere(pkg, info, title, records):
    """The same app installed from Flathub or in the other box (same app name). None if it is not."""
    ours = common.BOXES[pkg.kind]["name"]
    want = {norm_name(title), norm_name(pkg.name)}
    for r in records:
        if r["where"] == "flathub" and (norm_name(r["title"]) in want) and flatpak_installed(r["package"]):
            return from_flathub_copy(pkg, info, r)
        if r["where"] in (common.BOXES["rpm"]["name"], common.BOXES["deb"]["name"]) and r["where"] != ours and \
                norm_name(r["title"]) in want:
            return from_other_box(pkg, info, r)
    return None


def already_installed(pkg, info, title):
    """Ask what to do if the app is already installed; returns (go_on, mode, exit code)."""
    records = app_list.load()
    return (on_system(pkg, title, records) or in_own_box(pkg, info, title, records)
            or elsewhere(pkg, info, title, records) or (True, "install", 0))
