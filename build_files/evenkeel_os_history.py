"""What each update changed: the lists evenkeel-os-update-history keeps, put together and worded for Wheelhouse."""
import gettext
import json
import os
import re
import time

import evenkeel_os_health as health
from evenkeel_os_ui import N_, _, answer, ngettext

FOLDER = "/var/lib/evenkeel-os/update-history"
SHARED = "computer.json"                  # the system and the apps everyone has; each person's own are in user-ID.json
AUTOMATIC, ASKED, ADDED = "uupd", "uupd-manual", "evenkeel-os-app-updates"        # the services that update things
BETWEEN, UNDO, AGAIN, FIRST, FIRMWARE = "between", "undo", "again", "first", "firmware"
WHAT = {AUTOMATIC: N_("Automatic update"), ASKED: N_("System Update"),
        ADDED: N_("Daily check of added apps"), BETWEEN: N_("Changes outside updates"),
        UNDO: N_("Went back to the version before"), AGAIN: N_("Used the newer version again"),
        FIRST: N_("System Update"), FIRMWARE: N_("Firmware update")}
STORE, BREW, BOXES = "store", "brew", "boxes"
GROUPS = {STORE: N_("Apps"), BREW: "Homebrew", BOXES: N_("Apps in boxes")}
OUR_OWN_WORK = re.compile(r"(README|Build)\b")          # changes to how EvenKeelOS is made, not to the computer
KEEP = 366 * 86400                                      # seconds an update stays listed: a year
FIRMWARE_WORKED = (2, "success")                        # fwupd's UpdateState: a number, a word in newer versions


def change_title(line):
    """(date, title) of a line of changes.txt, without its number; the title is empty for work nobody sees."""
    date, _tab, title = line.partition("\t")
    return date, "" if OUR_OWN_WORK.match(title) else re.sub(r"\s*\(#\d+\)$", "", title)


def change_words(deployment):
    """The translations a system version brings, for its own changes: those in use may not know them yet."""
    return gettext.translation("evenkeel-os", localedir=health.version_folder(deployment) / "usr/share/locale",
                               fallback=True).gettext


def load(name):
    """One of the lists as saved, or an empty one."""
    try:
        saved = json.loads(health.host_path(f"{FOLDER}/{name}").read_text())
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def own_list(uid):
    return f"user-{uid}.json"


def firmware_update(device):
    """One device's firmware update, or None when it didn't work or its record isn't whole."""
    try:
        if device.get("UpdateState") not in FIRMWARE_WORKED:
            return None
        change = [device.get("Name") or _("A device"), device.get("Version", ""), device["Releases"][0]["Version"]]
        return {"time": device["Modified"], "how": FIRMWARE, "firmware": [change]}
    except (AttributeError, KeyError, IndexError, TypeError):
        return None


def firmware():
    """Firmware updates that worked, from the firmware updater's own history."""
    r = answer(["fwupdmgr", "get-history", "--json"], 60)
    try:
        devices = json.loads(r.stdout)["Devices"]
    except (AttributeError, ValueError, KeyError, TypeError):      # no answer, or no history yet
        return []
    return [update for update in map(firmware_update, devices) if update and update["time"] > time.time() - KEEP]


def updates():
    """Every update, newest first: the computer's, this person's own apps from the same run, and firmware's."""
    by_run = {}
    for entry in load(SHARED).get("entries", []) + load(own_list(os.getuid())).get("entries", []) + firmware():
        key = entry["time"], entry["how"]
        apps = by_run.get(key, {}).get("apps", []) + entry.get("apps", [])
        by_run[key] = {**by_run.get(key, {}), **entry, "apps": apps}
    found = sorted(by_run.values(), key=lambda update: update["time"], reverse=True)
    newest = True
    for update in found:
        if "system" in update:
            update["waiting"] = newest and not {"started", "taken_out"} & update["system"].keys()
            newest = False
    return found


def heading(update, clock):
    """What an update was, and its time of day (clock is a strftime format)."""
    # Translators: what happened and the time of day, like "Automatic update, 4:12 AM".
    return _("{what}, {time}").format(what=_(WHAT.get(update["how"], WHAT[FIRST])),
                                      time=time.strftime(clock, time.localtime(update["time"])))


def counts(update):
    """How much an update changed, in a few words."""
    system = update.get("system", {})
    titles, packages = len(system.get("titles", [])), len(system.get("packages") or [])
    parts = []
    if titles:
        parts.append(ngettext("{n} change to EvenKeelOS", "{n} changes to EvenKeelOS", titles).format(n=titles))
    if packages:
        parts.append(ngettext("{n} system package", "{n} system packages", packages).format(n=packages))
    if update["apps"]:
        parts.append(ngettext("{n} app", "{n} apps", len(update["apps"])).format(n=len(update["apps"])))
    if system and not parts and system.get("packages") is not None:
        return _("A newer build of the system with the same programs")
    return ", ".join(parts)


def system_line(system, waiting, when):
    """Whether a system version is used yet; when turns a time into words."""
    if waiting:
        return _("The new system version starts at the next restart.")
    if system.get("taken_out"):
        return _("This system version was taken out before it was used.")
    if "started" in system:
        return _("This system version first started on {when}.").format(when=when(system["started"]))
    return _("A newer system version replaced it before it was used.")


def state_line(update, when):
    """What to know about an update besides its counts, if anything; when turns a time into words."""
    if update["how"] == FIRMWARE:
        return change_line(*update["firmware"][0])
    if update["how"] == BETWEEN:
        return _("Made since the last check, by you or by an app like Bazaar.")
    if "system" in update and update["how"] not in (UNDO, AGAIN):
        return system_line(update["system"], update["waiting"], when)
    return ""


def plain_versions(old, new):
    """Two package versions without their build numbers, unless only those differ: 1.2-3.fc45 is 1.2."""
    short = [v if ", " in v else v.rsplit("-", 1)[0] for v in (old, new)]
    return short if short[0] != short[1] else [old, new]


def change_line(name, old, new):
    """One package or app: old and new are its versions; None where it wasn't there."""
    if old is None:
        return _("{name}: added").format(name=name)
    if new is None:
        return _("{name}: removed").format(name=name)
    if not old or not new or old == new:        # some apps have no version, or keep it for a small fix
        return _("{name}: updated").format(name=name)
    return _("{name}: {old} to {new}").format(name=name, old=old, new=new)


def package_line(name, old, new):
    """The same for a package, whose versions end in a build number."""
    return change_line(name, *(plain_versions(old, new) if old and new else (old, new)))


def parts(update, translate=_):
    """What an update changed, as (heading, lines) for each part; translate is for the EvenKeelOS changes."""
    system = update.get("system", {})
    ours = _("EvenKeelOS changes taken out") if update["how"] == UNDO else _("EvenKeelOS changes")
    found = [(ours, [translate(t) for t in system.get("titles", [])]),
             (_("System packages"), [package_line(*p) for p in system.get("packages") or []])]
    found += [(_(name), [(package_line if group == BOXES else change_line)(*app[1:])
                         for app in update["apps"] if app[0] == group])
              for group, name in GROUPS.items()]
    found.append((_("Firmware"), [change_line(*f) for f in update.get("firmware", [])]))
    return [(name, lines) for name, lines in found if lines]
