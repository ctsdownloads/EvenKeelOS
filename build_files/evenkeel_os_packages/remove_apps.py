"""Remove Apps."""
import subprocess

from evenkeel_os_ui import _, ask, human, notify, offer_restart, pick_from_list, say
from evenkeel_os_packages import (
    after_restart, app_list, boxes, common, installed, launchers, update_notes, vpn, windows,
)


def drop_vanished(records):
    """Take apps removed another way (Bazaar, the command line) off the list; the records still there."""
    asked = installed.system_requested()
    gone = [r for r in records
            if (r["where"] in common.FLATPAK_PLACES and not installed.flatpak_installed(r["package"]))
            or (r["where"] == "system" and asked is not None and r["package"] not in asked)]
    for r in gone:
        app_list.forget(r)
        after_restart.drop_pending(r["package"])
    return [r for r in records if r not in gone]


def pick_app(records):
    """The app the person picks and confirms to remove; None when they stop."""
    space = boxes.sizes_line()
    i = pick_from_list(_("Which app do you want to remove?") + (f"\n{space}" if space else ""),
                       [_("App"), _("Installed in")],
                       [[r["title"], _(common.WHERE.get(r["where"], r["where"]))] for r in records])
    if i is None:
        return None
    entry = records[i]
    if ask(_("Remove {title}?").format(title=entry["title"]), ok=_("Remove")) != "ok":
        return None
    return entry


def remove_flatpak(entry, title):
    """Take a Flatpak app off; True if it worked."""
    where = entry["where"]
    ok = not installed.flatpak_installed(entry["package"]) or windows.run_steps(
        _("Removing {title}.").format(title=title),
        [["flatpak", "uninstall", "--user" if where == "artcraft" else "--system", "-y", "--noninteractive",
          entry["package"]]])
    if ok and where == "artcraft":      # the sandbox setting made at install goes too
        subprocess.run(["flatpak", "override", "--user", "--reset", entry["package"]], capture_output=True,
                       check=False)
    return ok


def remove_layered(entry, title):
    """Take a package off the system; True if it worked."""
    text = _("Removing {title} from the system.").format(title=title)
    ok = windows.run_steps(text, [["rpm-ostree", "uninstall", entry["package"]]])
    if not ok and entry.get("nevra"):
        ok = windows.run_steps(text, [["rpm-ostree", "uninstall", entry["nevra"]]])
    return ok


def box_remove_command(entry):
    """The command that takes the package out of its box."""
    if entry["where"] == common.BOXES["rpm"]["name"]:
        return ["sudo", "dnf", "-y", "remove", entry["package"]]
    # a download source is purged on Ubuntu, so its source file (a kept setting otherwise) goes too
    purge = ["--purge"] if entry.get("source") else []
    return ["sudo", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "remove", "-y", *purge, entry["package"]]


def remove_from_box(entry, title, kind):
    """Take an app out of its box; True if it worked."""
    where = entry["where"]
    launchers.unexport(entry)
    ok = True
    # An app already gone from its box just comes off the list.
    present = boxes.box_exists(where) and boxes.box_works(where)
    if present and kind and installed.box_version(kind, entry["package"]):
        ok = windows.run_steps(_("Removing {title}.").format(title=title),
                               [boxes.in_box(where, *box_remove_command(entry))])
    if ok and entry.get("rules"):
        ok = update_notes.remove_rules(entry["package"])
    return ok


def uninstall(entry, title, kind):
    """Take the app away from where it was installed; True if it worked."""
    where = entry["where"]
    if where in common.FLATPAK_PLACES:
        return remove_flatpak(entry, title)
    if where == "system" and entry.get("vpn"):     # its services and download source go too
        return windows.run_steps(_("Removing {title} from the system.").format(title=title),
                                 [["pkexec", vpn.HELPER, "remove", entry["vpn"]]])
    if where == "system":
        return remove_layered(entry, title)
    if where == "rules":
        return update_notes.remove_rules(entry["package"])
    return remove_from_box(entry, title, kind)


def offer_box_deletion(title, kind, where):
    """The box is now empty: offer to delete it."""
    label = _(common.BOXES[kind]["label"])
    mb = boxes.box_size(where)
    apps = _("an .rpm app") if kind == "rpm" else _("a .deb app")
    again = _("Recommended: Delete the box. It comes back by itself the next time you install {apps}. Anything "
              "added to the box another way is deleted too. Your files are not touched.").format(apps=apps)
    if mb:
        again += " " + _("Deleting it frees about {size}.").format(size=human(mb))
    if ask(_("{title} is removed, and the {label} is now empty.").format(title=title, label=label) + "\n\n" +
           again + "\n\n" +
           _("Or Keep it: saves setup time if you'll install another {kind} app soon.")
           .format(kind=".rpm" if kind == "rpm" else ".deb"),
           ok=_("Delete the box"), cancel=_("Keep it")) == "ok":
        if boxes.delete_box(kind):
            notify(_("The {label} is deleted.").format(label=label))
            say(_("The {label} is deleted.").format(label=label))
        else:
            windows.failed(_("Deleting the {label}").format(label=label))


def after_removal(entry, title, kind):
    """Take the app off the list and tell the person; a system package needs a restart, an empty box may go."""
    where = entry["where"]
    app_list.forget(entry)
    after_restart.drop_pending(entry["package"])
    notify(_("{title} is removed.").format(title=title))
    if where == "system":
        offer_restart(_("{title} is removed. Restart to finish.").format(title=title))
    elif kind and boxes.box_exists(where) and not any(r["where"] == where for r in app_list.load()):
        offer_box_deletion(title, kind, where)
    else:
        say(_("{title} is removed.").format(title=title))


def remove():
    records = drop_vanished(app_list.load())
    if not records:
        say(_("Nothing has been installed with Install Package File yet."))
        return 0
    entry = pick_app(records)
    if entry is None:
        return 1
    title = entry["title"]
    kind = next((k for k in common.BOXES if common.BOXES[k]["name"] == entry["where"]), None)
    if not uninstall(entry, title, kind):
        windows.failed(_("Removing {title}").format(title=title))
        return 1
    after_removal(entry, title, kind)
    return 0
