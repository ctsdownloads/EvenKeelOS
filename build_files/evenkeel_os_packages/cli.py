"""Command line, locking, and the entry point."""
import fcntl
import html
import json
import time

import evenkeel_os_ui as ui
from evenkeel_os_ui import GUI, _, N_
from evenkeel_os_packages import (
    after_restart, artcraft, boxes, common, install_file, launchers, login_apps, reading, remove_apps, vpn, windows,
    windows_file, zoom,
)


def check(path):
    pkg = reading.read_package(path)
    info = reading.classify(pkg)
    print(json.dumps({"kind": pkg.kind, "name": pkg.name, "version": pkg.version, "title": info["title"],
                      "apps": list(info["apps"]), "bins": info["bins"], "rules": list(info["safe_rules"]),
                      "rules_only": info["rules_only"], "source_only": info["source_only"],
                      "needs_root": info["needs_root"],
                      "sources": [n for _id, n, on in info["sources"] if on], "needs_system": info["blocking"],
                      "wont_work_in_box": info["notes"]}, indent=1))
    return 0


USAGE = N_("""  evenkeel-os-packages install [FILE]   install an .rpm or .deb (no FILE: pick one from Downloads)
  evenkeel-os-packages remove           remove an app installed this way
  evenkeel-os-packages check FILE       say what a package needs, without installing anything
  evenkeel-os-packages repair           set a broken app box up again (--if-broken: only if one does not work)
  evenkeel-os-packages login            choose box apps that start when you log in
  evenkeel-os-packages windows FILE     a Windows .exe or .msi: offer a Linux app that does its job
  evenkeel-os-packages check-windows FILE  say what a Windows file is and what would be offered, without any window
  evenkeel-os-packages zoom LINK        a Zoom "open the app" link: open the meeting in Zoom's web version, in Chrome
  evenkeel-os-packages vpn [NAME]       add a VPN from its company's own download source (mullvad, proton, ivpn,
                                        nordvpn; no NAME: pick one)""")


def try_lock(lock):
    """Take the lock if it's free; False while another run holds it."""
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def take_lock(lock):
    """One install, removal or repair at a time: wait for another (with Cancel). True to go on."""
    if try_lock(lock):
        return True
    if not GUI:
        print(_("Waiting for the other install or removal to finish ({doing}).").format(doing=doing_now()))
        fcntl.flock(lock, fcntl.LOCK_EX)
        return True
    text = waiting_text(doing_now())
    bar = ui.progress(text, (ui.PULSATE,))
    shown = None
    while True:
        got = try_lock(lock)
        if got or bar.poll() is not None:
            break
        now = doing_now()
        if now != shown:
            shown = now
            ui.feed(bar, "# " + html.escape(waiting_text(now)))
        time.sleep(1)
    ui.finish(bar)
    return got


def waiting_text(now):
    """One line: a progress window's text update ends at the line's end, so a second line would be dropped."""
    return _("Another install or removal is running ({doing}). This waits for it to finish, then goes on.").format(
        doing=now.rstrip("."))


def doing_now():
    try:
        return windows.BUSY.read_text().strip() or _("Install Package File")
    except OSError:
        return _("Install Package File")


def valid_command(args):
    match args:
        case ["check" | "windows" | "check-windows" | "zoom", _, *_]:
            return True
        case ["install" | "remove" | "after-restart" | "repair" | "login" | "vpn", *_]:
            return True
    return False


TITLES = {"remove": N_("Remove Apps"), "repair": N_("Repair App Boxes"), "login": N_("Start Apps at Login"),
          "windows": N_("Windows Program"), "vpn": N_("Get a VPN")}
BUSY_TEXTS = {"install": N_("Install Package File is open"), "remove": N_("Remove Apps is open"),
              "repair": N_("Repair App Boxes is open"), "login": N_("Start Apps at Login is open"),
              "windows": N_("Windows Program is open"), "vpn": N_("Get a VPN is open")}


def nothing_after_restart():
    """True when no login task has anything to do."""
    return not after_restart.pending() and not after_restart.boxes_missing_helpers() \
        and not launchers.launchers_to_fix() and not login_apps.app_login_files_to_fix() \
        and not artcraft.update_due()


def after_restart_command():
    """The login task: fix what older versions left, report packages added to the system, update ArtCraft."""
    after_restart.after_restart()
    return artcraft.update(artcraft.update_due())


def vpn_command(args):
    """Add a VPN by name, or pick one when there is no name."""
    match args:
        case []:
            return vpn.pick()
        case [name, *_] if name in vpn.load():
            return vpn.install(name)
    print(_(USAGE))
    return 2


# The commands that hold the lock, each given the words after its name; any other name is Remove Apps.
LOCKED_COMMANDS = {
    "after-restart": lambda _words: after_restart_command(),
    "repair": lambda words: boxes.repair_broken_command() if "--if-broken" in words else boxes.repair_command(),
    "install": lambda words: install_file.install(words[0] if words else None),
    "login": lambda _words: login_apps.login(),
    "windows": lambda words: windows_file.open_file(words[0]),
    "vpn": vpn_command,
}


def run_command(argv):
    """Run one of the commands that hold the lock; with no other name, Remove Apps."""
    command = LOCKED_COMMANDS.get(argv[1])
    return command(argv[2:]) if command else remove_apps.remove()


def run_locked(argv):
    """The commands that open windows: one install, removal or repair at a time."""
    common.CACHE.mkdir(parents=True, exist_ok=True)
    with open(common.CACHE / ".lock", "w") as lock:     # open for the whole run: that keeps the lock
        if argv[1] == "zoom":   # a meeting opens at once; Chrome is offered only while no other tool is installing
            ui.TITLE = "Zoom"
            open_link = zoom.open_link if try_lock(lock) else zoom.open_link_without_offer
            return open_link(argv[2])
        if argv[1] in TITLES:      # each window carries the name of what it is part of
            ui.TITLE = _(TITLES[argv[1]])
        # the login task leaves it for the next login rather than wait in the background
        got = try_lock(lock) if argv[1] == "after-restart" else take_lock(lock)
        if not got:
            return 1
        windows.BUSY.write_text(_(BUSY_TEXTS.get(argv[1], N_("Starting"))))
        return run_command(argv)


def main(argv):
    if not valid_command(argv[1:]):
        print(_(USAGE))
        return 2
    match argv[1]:
        case "check":
            return check(argv[2])
        case "check-windows":
            return windows_file.check(argv[2])
        case "after-restart" if nothing_after_restart():
            return 0
    return run_locked(argv)
