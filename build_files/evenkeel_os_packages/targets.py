"""Installing into a box or onto the system."""
import functools
import platform
import shlex
import shutil
from typing import NamedTuple

import evenkeel_os_health as health
from evenkeel_os_ui import _, N_, ask, notify, offer_restart, say
from evenkeel_os_packages import (
    after_restart, app_list, boxes, common, hwrules, installed, launchers,
    update_notes, windows,
)


def staged_copy(pkg):
    common.CACHE.mkdir(parents=True, exist_ok=True)
    dest = common.CACHE / pkg.path.name
    if pkg.path.resolve() != dest.resolve():
        shutil.copyfile(pkg.path, dest)
    return dest


DOING = {"reinstall": N_("Reinstalling {title}"), "update": N_("Updating {title}"),
         "older": N_("Installing the older version of {title}")}
DOING_IN_BOX = {"reinstall": N_("Reinstalling {title} in the {label}."),
                "update": N_("Updating {title} in the {label}."),
                "older": N_("Installing the older version of {title} in the {label}.")}
DONE = {"reinstall": N_("{title} is reinstalled."), "update": N_("{title} is updated to version {version}."),
        "older": N_("{title} is now version {version}.")}
VERBS = {"reinstall": common.Verbs(dnf="reinstall", apt=("--reinstall",)),
         "older": common.Verbs(dnf="downgrade", apt=("--allow-downgrades",))}


def run_box_steps(pkg, title, target, mode):
    """Run the box's package tool on the staged file; True if it worked."""
    doing = DOING.get(mode, N_("Installing {title}"))
    doing_in_box = DOING_IN_BOX.get(mode, N_("Installing {title} in the {label}."))
    steps = boxes.install_steps(pkg.kind, title, target, doing, VERBS.get(mode, common.PLAIN_INSTALL))
    label = _(common.BOXES[pkg.kind]["label"])
    return windows.run_steps(_(doing_in_box).format(title=title, label=label), steps)


def repair_then_install(pkg, info, title):
    """Rebuild the box, then install the file again; the exit code."""
    if boxes.repair_without_asking(pkg.kind) != 0:
        return 1
    return box_install(pkg, info, title)


def box_failed(pkg, info, title):
    """Say the install into the box failed, and offer to repair the box when that is why."""
    if not boxes.box_works(common.BOXES[pkg.kind]["name"]):
        label = _(common.BOXES[pkg.kind]["label"])
        return windows.failed(_("Installing {title}").format(title=title),
                              offer=(_("Repair the box"), functools.partial(repair_then_install, pkg, info, title)),
                              reason=_("The {label} isn't working.\n\nRecommended: Repair the box. It rebuilds "
                                       "the box, puts your apps back, then installs {title}. Your files aren't "
                                       "touched.").format(label=label, title=title))
    return windows.failed(_("Installing {title}").format(title=title))


class BoxBefore(NamedTuple):
    """The box before an install: its hardware rules and its download sources."""
    rules: object
    repos: object


def box_before(box, kind):
    return BoxBefore(rules=hwrules.box_rules(box), repos=update_notes.box_repos(box, kind))


def record_install(pkg, info, title, target, before):
    """Put the app in Show Apps and Remove Apps; before is the box as it was before the install."""
    box = common.BOXES[pkg.kind]["name"]
    apps, bins = launchers.export(box, info)
    hwrules.new_box_rules(box, before.rules, info)
    old = next((r for r in app_list.load() if r["where"] == box and r["package"] == pkg.name), {})
    # Updates: the package (or its install script, as Chrome's and VS Code's do) added a download source
    updates = update_notes.adds_source(pkg) or bool(set(update_notes.box_repos(box, pkg.kind)) - set(before.repos)) or \
        bool(old.get("updates")) or pkg.name in common.SOURCED
    entry = {"title": title, "package": pkg.name, "where": box, "apps": apps, "bins": bins,
             "rules": bool(old.get("rules")), "file": target, "version": pkg.evr, "updates": updates}
    if info.get("source_only"):
        entry["source"] = True
    app_list.remember(entry)
    return entry


def add_device_rule(pkg, info, entry):
    """Put the package's hardware rule on the system; the note about it for the person."""
    ok, out = update_notes.add_rules(pkg, info)
    if not ok:
        return "\n\n" + _("The device rule wasn't added, so the device may not work.\n{details}").format(details=out)
    entry["rules"] = True
    app_list.remember(entry)
    return "\n\n" + _("Unplug the device and plug it back in so it works.")


def say_installed(pkg, title, entry, mode, extra):
    """Tell the person the app is in the box, and how to find it and how it updates."""
    where = update_notes.where_to_find(entry["apps"], entry["bins"],
                                       _("It has no app of its own; other apps in the box use it."))
    done = _(DONE.get(mode, N_("{title} is installed."))).format(title=title, version=installed.plain_version(pkg.evr))
    notify(done)
    how = update_notes.updates_line(update_notes.UPDATES_FEDORA) if entry["updates"] else _(update_notes.UPDATES_NO)
    say(done + " " + where + extra + "\n\n" + how)


def install_in_box(pkg, info, title, mode, run_helper_steps):
    """Put the package in the existing box and list it; its record, or None when the steps failed."""
    box = common.BOXES[pkg.kind]["name"]
    f = str(staged_copy(pkg))
    boxes.ensure_helpers(pkg.kind, run_helper_steps)      # boxes made before the helpers were part of the setup
    before = box_before(box, pkg.kind)
    if not run_box_steps(pkg, title, f, mode):
        return None
    return record_install(pkg, info, title, f, before)


def box_install_quietly(pkg, info, title):
    """Install into the existing box with no messages after it, as a repair does; the exit code."""
    return 0 if install_in_box(pkg, info, title, "install", windows.run_steps_quietly) else 1


def box_install(pkg, info, title, mode="install"):
    """Install into the existing box; mode is install, reinstall, update or older."""
    entry = install_in_box(pkg, info, title, mode, windows.run_steps)
    if entry is None:
        return box_failed(pkg, info, title)
    extra = add_device_rule(pkg, info, entry) if info["safe_rules"] else ""
    if info["notes"]:
        extra += "\n\n" + _("In the box, these won't work:") + "\n" + common.plain_list(info["notes"])
    say_installed(pkg, title, entry, mode, extra)
    return 0


def staged_system():
    return any(d.get("staged") for d in health.deployments() or [])


def fedora_package_version(name):
    """Version of `name` in Fedora's own repos, or '' if absent or unknown."""
    dnf = shutil.which("dnf5") or shutil.which("dnf")
    if not dnf:
        return ""
    out = common.CACHE / "fedora-query.txt"
    out.unlink(missing_ok=True)
    query = (f"{shlex.quote(dnf)} -q repoquery --repo=fedora,updates --latest-limit=1 "
             f"--arch={platform.machine()},noarch --queryformat='%{{version}}-%{{release}}\\n' "
             f"{shlex.quote(name)} > {shlex.quote(str(out))}")
    if not windows.run_steps(_("Checking whether Fedora has {name}.").format(name=name),
                             [["timeout", "180", "sh", "-c", query]]):
        return ""
    try:
        return next((line.strip() for line in out.read_text().splitlines() if line.strip()), "")
    except OSError:
        return ""


def ready_note(printer, updates):
    """What happens after the restart, and how the package keeps updating."""
    after = _("After the restart, you will be asked to add your printer.") if printer else \
        _("After the restart, you'll get a message when it's ready.")
    return after + "\n\n" + update_notes.updates_line(updates)


def install_from_fedora(pkg, title, printer, version, services=False):
    """Add the package to the system from Fedora's repos by name, so System Update keeps it up to date."""
    what = _("Adding {title} to the system from Fedora. This can take a few minutes.").format(title=title)
    notify(_("Adding {title} to the system from Fedora. A progress window shows it.").format(title=title))
    if not windows.run_steps(what, [["rpm-ostree", "install", "--idempotent", pkg.name]]):
        windows.failed(_("Adding {title} to the system").format(title=title))
        return 1
    app_list.remember({"title": title, "package": pkg.name, "where": "system", "from_fedora": True,
                       "version": version})
    after_restart.add_pending({"title": title, "package": pkg.name, "printer": printer, "services": services})
    after_restart.offer(title, ready_note(printer, update_notes.UPDATES_FEDORA))
    return 0


def layer_file(pkg, title, cmd, texts):
    """Run the rpm-ostree command in a progress window and list the package; the exit code."""
    what, started, failure = texts
    notify(started)
    if not windows.run_steps(what, [cmd]):
        windows.failed(failure)
        return 1
    app_list.remember({"title": title, "package": pkg.name, "nevra": pkg.nevra, "where": "system", "version": pkg.evr})
    return 0


def install_system(pkg, title, printer=False, services=False):
    if pkg.kind == "rpm":
        version = fedora_package_version(pkg.name)
        if version:
            newer = "\n\n" + _("Your file is newer than Fedora's. Use the file only if you need that newer version "
                               "now.") if installed.compare("rpm", pkg.evr, version) > 0 else ""
            answer = ask(_("Fedora has {title}.\n\nRecommended: Install from Fedora. System Update keeps it up to "
                           "date.\n\nOr Use the file: installs your download. It never updates.").format(title=title)
                         + newer, ok=_("Install from Fedora"), cancel=_("Cancel"), extra=_("Use the file"))
            if answer == "ok":
                return install_from_fedora(pkg, title, printer, version, services)
            if answer != "extra":
                return 1
    f = str(staged_copy(pkg))
    texts = (_("Adding {title} to the system. This can take a few minutes.").format(title=title),
             _("Adding {title} to the system. A progress window shows it.").format(title=title),
             _("Adding {title} to the system").format(title=title))
    if layer_file(pkg, title, ["rpm-ostree", "install", "--idempotent", f], texts) != 0:
        return 1
    # this system ignores an install script turning on a service, so it is done after the restart
    after_restart.add_pending({"title": title, "package": pkg.name, "printer": printer, "version": pkg.evr,
                               "services": services})
    after_restart.offer(title, ready_note(printer, update_notes.UPDATES_SYSTEM))
    return 0


def update_system(pkg, title):
    """Swap the layered file for the newer one in one step."""
    f = str(staged_copy(pkg))
    old = next((r for r in app_list.load() if r["where"] == "system" and r["package"] == pkg.name), {})
    texts = (_("Updating {title} on the system. This can take a few minutes.").format(title=title),
             _("Updating {title} on the system. A progress window shows it.").format(title=title),
             _("Updating {title} on the system").format(title=title))
    if layer_file(pkg, title, ["rpm-ostree", "uninstall", old.get("nevra") or pkg.name, "--install", f], texts) != 0:
        return 1
    after_restart.add_pending({"title": title, "package": pkg.name, "printer": False, "version": pkg.evr,
                               "services": False})
    notify(_("{title} is updated. Restart to use the new version.").format(title=title))
    offer_restart(_("{title} is updated. Restart to use the new version.").format(title=title))
    return 0
