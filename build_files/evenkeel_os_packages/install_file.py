"""Install Package File: picking a file and installing it."""
import os
import platform
import tarfile

from evenkeel_os_ui import GUI, _, ask, launch, notify, pick_from_list, say, short_home, user_folder, zenity
from evenkeel_os_packages import (
    app_list, boxes, common, flathub, installed, printers, reading, sources, targets, update_notes, vpn,
)


def pick_file():
    found = []
    for d in (user_folder("DOWNLOAD"), user_folder("DESKTOP"), common.HOME):
        if d.is_dir():
            found += [p for p in d.iterdir() if p.is_file() and p.suffix.lower() in (".rpm", ".deb")]
    found = sorted(set(found), key=lambda p: p.stat().st_mtime, reverse=True)[:30]
    rows = [[p.name, short_home(p.parent)] for p in found]
    if not rows:
        if GUI:
            r = zenity("--file-selection", "--file-filter=" + _("Packages (.rpm, .deb)") + " | *.rpm *.deb")
            return r.stdout.strip() if r.returncode == 0 else None
        say(_("No .rpm or .deb files in Downloads. Give the file's path:  evenkeel-os-packages install FILE"))
        return None
    i = pick_from_list(_("Which file do you want to install?"), [_("File"), _("Folder")], rows)
    return str(found[i]) if i is not None else None


FITS = {"x86_64": {"rpm": {"x86_64", "noarch", "i686"}, "deb": {"amd64", "all"}},
        "aarch64": {"rpm": {"aarch64", "noarch"}, "deb": {"arm64", "all"}}}


def open_package(path):
    """Read the file; None after saying so when it can't be read."""
    try:
        return reading.read_package(path)
    except (OSError, ValueError, tarfile.TarError, EOFError) as e:
        say(_("This file can't be installed. It may be damaged or not fully downloaded. Download it again and "
              "retry.\n\n(Details: {details})").format(details=e), "error")
        return None


# Apps that run in the web browser here: their .rpm and .deb files are never installed. Package name: (name, site).
TEAMS = ("Microsoft Teams", "https://teams.microsoft.com")
WEB_ONLY = {"teams": TEAMS, "teams-insiders": TEAMS, "teams-for-linux": TEAMS, "webex": ("Webex", "https://web.webex.com")}


def refuse_web_only(pkg, _info):
    """Stop for an app that runs in the browser here, offering its website. None for any other app."""
    if pkg.name.lower() not in WEB_ONLY:
        return None
    name, site = WEB_ONLY[pkg.name.lower()]
    if ask(_("{name} runs in the web browser here, so this file can't be installed. Meeting links open in the "
             "browser too.\n\nNothing was installed.").format(name=name),
           ok=_("Open {name}").format(name=name), cancel=_("Close")) != "ok":
        return 1
    launch(["gio", "open", site])
    return 0


def refuse_other_computer(pkg, info):
    """Stop when the file is made for a different kind of computer. None if it fits."""
    title = info["title"]
    machine = platform.machine()
    fits = FITS.get(machine, {})
    if not fits or pkg.arch in fits[pkg.kind]:
        return None
    if pkg.arch in ("i386", "i686"):
        say(_("This is the 32-bit version of {title}, for older computers. Download the 64-bit version instead "
              "(often called amd64 or x86_64).").format(title=title), "warning")
    else:
        say(_("This {title} file is for a different kind of computer. Download the version for this one "
              "(often called {names}).").format(title=title, names="amd64 or x86_64" if machine == "x86_64"
                                                else machine), "warning")
    return 1


def offer_vpn(pkg, _info):
    """A VPN: from its company's own download source, so it keeps updating. None if it is not one."""
    company = vpn.for_package(pkg.name)
    return vpn.offer_for_file(company, pkg) if company else None


def refuse_root(pkg, info):
    """Stop when the app needs full control of the system. None if it does not."""
    if not info["needs_root"]:
        return None
    say(_("{title} can't be installed. It needs full control of the system to run, which downloaded apps don't "
          "get here.\n\nNothing was installed.").format(title=info["title"]), "warning")
    return 1


def add_download_source(pkg, info):
    """A package that only adds a download source (opened again: offers its apps again, not "already installed")."""
    return sources.install_source(pkg, info, install) if info["source_only"] else None


def use_installed_copy(pkg, info):
    """Handle an app that is already installed. None when the file should go on to be installed."""
    title = info["title"]
    go_on, mode, code = installed.already_installed(pkg, info, title)
    if not go_on:
        return code
    if mode == "system-update":
        return targets.update_system(pkg, title)
    if mode != "install":
        return targets.box_install(pkg, info, title, mode=mode)
    return None


def offer_flathub(pkg, info):
    """Offer the same app from Flathub in place of the file. None when the file goes on."""
    # (not for an app just chosen from a download source: the person picked that source on purpose)
    match = None if info["rules_only"] or pkg.name in common.SOURCED else flathub.flathub_match(pkg, info)
    if not match:
        return None
    app_id, name = match
    if installed.flatpak_installed(app_id):
        a = installed.from_bazaar(pkg, info, name, {"where": "flathub", "package": app_id, "title": name})
        if a == "ok":
            return 0
        return None if a == "extra" else 1
    answer = ask(_("{name} is in Bazaar, the app store (Flathub).\n\nRecommended: Use Flathub. It updates by "
                   "itself and is made for this kind of system.\n\nOr Use the file: installs your download.")
                 .format(name=name) + " " + update_notes.file_note(pkg, info),
                 ok=_("Use Flathub"), cancel=_("Cancel"), extra=_("Use the file"))
    if answer is None:
        return 1
    return flathub.install(app_id, name) if answer == "ok" else None


def install_rules_only(pkg, info):
    """A package that only lets the account use a device: add its hardware rule. None if it holds more."""
    if not info["rules_only"]:
        return None
    title = info["title"]
    if ask(_("{title} only lets your account use a device.\n\nAdd it: needs your password.").format(title=title),
           ok=_("Add it")) != "ok":
        return 1
    ok, out = update_notes.add_rules(pkg, info)
    if not ok:
        say(_("The device rule wasn't added, so the device may not work.\n\n{details}").format(details=out),
            "error")
        return 1
    app_list.remember({"title": title, "package": pkg.name, "where": "rules", "rules": True})
    notify(_("{title} is installed.").format(title=title))
    say(_("{title} is installed. Unplug the device and plug it back in.").format(title=title))
    return 0


def refuse_deb_printer(pkg, title):
    """A printer driver as a .deb: say to get the .rpm version, or to try the printer without a driver."""
    who = printers.maker(pkg)
    site = _("{maker}'s support site").format(maker=who) if who else _("the printer maker's support site")
    if ask(_("{title} is a printer driver made for Ubuntu and Debian (.deb). This system takes printer "
             "drivers only as .rpm files.\n\nWhat to do:\n  1. Go to {site} and find the driver for your "
             "printer.\n  2. When it asks for your system, choose the .rpm version (it may be called "
             "Fedora, Red Hat or RPM).\n  3. Open that .rpm file here.\n\nOr try your printer without a "
             "driver first.").format(title=title, site=site),
           ok=_("Open Printers"), cancel=_("Close")) == "ok":
        printers.open_printers()
    return 1


def add_to_system(pkg, info):
    """An app with parts a box can't give: offer to add it to the system. None if it has none."""
    if not info["blocking"]:
        return None
    title = info["title"]
    reasons = common.plain_list(info["blocking"])
    printer = reading.NEEDS["printer"] in info["blocking"]
    if printer:
        choice = printers.try_driverless(title, pkg.kind)
        if choice != "driver":
            return 0 if choice == "printers" else 1
    if pkg.kind == "deb" and printer:
        return refuse_deb_printer(pkg, title)
    if pkg.kind == "deb":
        say(_("{title} can't be installed from this file. It has:\n{reasons}\n\n"
              "These have to go on the system, and the system only takes .rpm files. "
              "Look for {title} as an .rpm for Fedora {version}, or in Bazaar, the app store.")
            .format(title=title, reasons=reasons, version=common.fedora_version()), "warning")
        return 1
    if ask(_("{title} has to go on the system. It has:\n{reasons}\nThese can't work in a box.\n\n"
             "Add to the system: everything works. Needs your password and a restart. You can remove it any "
             "time in Wheelhouse, Apps, Remove apps.").format(title=title, reasons=reasons),
           ok=_("Add to the system")) != "ok":
        return 1
    return targets.install_system(pkg, title, printer, services=info["turns_on"])


def system_or_box(pkg, info, setup, after):
    """An .rpm with parts that would not work in a box: the system is the recommended choice."""
    title = info["title"]
    answer = ask(_("Install {title}\n\nRecommended: Add to the system. In a box, these parts of {title} won't "
                   "work:\n{notes}\nOn the system, everything works. Needs your password and a "
                   "restart.\n\nOr {setup}: puts it in a separate box. It's easier to remove, but those parts "
                   "won't work.").format(title=title, notes=common.plain_list(info["notes"]), setup=setup)
                 + after, ok=_("Add to the system"), extra=setup)
    if answer == "ok":
        return targets.install_system(pkg, title, services=info["turns_on"])
    return None if answer == "extra" else 1


def box_question(pkg, info, setup, after):
    """Ask before installing into a box; None to go on, else the exit code that ends the install."""
    title = info["title"]
    if info["notes"] and pkg.kind == "rpm":
        return system_or_box(pkg, info, setup, after)
    if info["notes"]:
        # a .deb cannot go on the system: the box is the only choice, said plainly
        text = _("Install {title}\n\nIn a box, these parts of {title} won't work:\n{notes}\n"
                 "A .deb file can't go on the system. For everything to work, look for {title} as an .rpm file or in "
                 "Bazaar, the app store.\n\n{setup}: puts it in a box anyway, without those parts.") \
            .format(title=title, notes=common.plain_list(info["notes"]), setup=setup)
    else:
        text = _("Install {title}\n\n{setup}: puts it in a separate box. Your system isn't changed, and Remove Apps "
                 "takes it out cleanly.").format(title=title, setup=setup)
    return 1 if ask(text + after, ok=setup) != "ok" else None


def room_in_box(pkg, new_box, size):
    """Check the disk has room for the install, and make the box first when it is new."""
    file_mb = pkg.path.stat().st_size // 1_000_000
    if new_box:
        return boxes.room_for(boxes.setup_need(size) + 3 * file_mb) and boxes.setup_box(pkg.kind, size)
    return boxes.room_for(3 * file_mb + 500)


def install_in_box(pkg, info):
    """The usual way: ask, then put the app in its box (made first if it is new)."""
    title = info["title"]
    new_box = not boxes.box_exists(common.BOXES[pkg.kind]["name"])
    size, first = None, ""
    if new_box:
        first, size = boxes.first_time(pkg.kind)
        first = " " + first
    setup = _("Set up and install") if new_box else _("Install")
    rule = "\n\n" + _("It also has a device rule. That goes on the system, so you will be asked for your password.") \
        if info["safe_rules"] else ""
    code = box_question(pkg, info, setup, first + rule)
    if code is not None:
        return code
    if not room_in_box(pkg, new_box, size):
        return 1
    return targets.box_install(pkg, info, title)


# Each step ends the install with an exit code, or gives None so the next one looks at the file.
STEPS = (refuse_web_only, refuse_other_computer, offer_vpn, refuse_root, add_download_source, use_installed_copy,
         offer_flathub, install_rules_only, add_to_system)


def install(path):
    path = path or pick_file()
    if not path:
        return 1
    pkg = open_package(os.path.abspath(path))
    if pkg is None:
        return 1
    info = reading.classify(pkg)
    for step in STEPS:
        code = step(pkg, info)
        if code is not None:
            return code
    return install_in_box(pkg, info)
