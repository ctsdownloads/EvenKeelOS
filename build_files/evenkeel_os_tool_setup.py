"""The setup checklist, the desktop layout switch, and installing a browser for Webcam Control."""
import shutil
import subprocess

import evenkeel_os_health as health
import evenkeel_os_jobs as jobs
import evenkeel_os_tool_common as common
import evenkeel_os_tool_disk as disk
import evenkeel_os_ui as ui
import evenkeel_os_webcam as webcam
from evenkeel_os_paths import ADMIN_PROGRAM, LAYOUT_PROGRAM, PACKAGES_PROGRAM
from evenkeel_os_ui import GUI, N_, _, ask, ask_default_no, offer_restart, say

LAYOUTS = {"current": N_("the standard layout: a top bar and the logo menu"),
           "windows": N_("the Windows-style layout: a bottom bar and a start menu")}
SETUP_SHOWN = jobs.STATE / "setup-shown"      # the setup checklist has opened at login once
CODECS_ASKED = jobs.STATE / "codecs-asked"    # the setup checklist's codecs step was answered


def codecs_added():
    return any(subprocess.run(["rpm", "-q", "--quiet", p], check=False).returncode == 0
               for p in ("x264-libs", "mozilla-openh264")) if shutil.which("rpm") else False


def codecs_step(w):
    if codecs_added():
        return
    if ask(_("Some video formats, like most web video, need media codecs that aren't part of the system. The next "
             "window explains the choices.\n\nRecommended: Next. Or Skip: they're in Wheelhouse, Apps, Media "
             "codecs, any time."), ok=_("Next"), cancel=_("Skip"), title=w) != "ok":
        return
    jobs.remember(CODECS_ASKED)
    # --no-restart: the codecs window doesn't offer its own restart; the checklist offers it at its end.
    subprocess.run(["/usr/bin/evenkeel-os-codecs", "gui", "--no-restart"], check=False)


def disk_step(w):
    if not health.luks_uuids() or not health.has_tpm() or common.DISK_UNLOCK_ON.exists():
        return          # nothing to unlock, nothing to unlock it with, or already on
    if ask(_("This computer asks for the disk password every time it starts. The computer's security chip can "
             "unlock the disk instead.\n\nThis needs the disk password, so it's one for your "
             "helper.\n\nRecommended: Set it up. Or Skip: it's in Wheelhouse any time."),
           ok=_("Set it up"), cancel=_("Skip"), title=w) == "ok":
        disk.disk_unlock(in_checklist=True)


def apps_step(w):
    """Open the real places apps come from, until Next."""
    opened = ""
    while True:
        a = ask(opened + _("Getting apps:\n\n"
                           "- Most apps: Bazaar, the app store. Find the app there and install it.\n"
                           "- An app that comes as a file (.rpm or .deb): open the file, or open Install Package "
                           "File, which lists the files in your Downloads folder. It's in Wheelhouse, Apps.\n"
                           "- Removing those apps: Wheelhouse, Apps, Remove apps.\n\n"
                           "Wheelhouse has the rest: updates, disk space, undoing an update, and saving problem "
                           "details for your helper.\n\nRecommended: Open Bazaar, to see it. Or Open Install "
                           "Package File. Or Next."),
                ok=_("Open Bazaar"), cancel=_("Next"), extra=_("Open Install Package File"), title=w)
        if a == "ok":
            ui.launch(["gtk-launch", "io.github.kolunmi.Bazaar"])
            opened = _("Bazaar is open. Close it when you're done looking.") + "\n\n"
        elif a == "extra":
            p = subprocess.Popen([PACKAGES_PROGRAM, "install"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            opened = _("Install Package File is open. Cancel it when you're done looking.") + "\n\n"
            if ui.IN_PANEL:     # one tool on screen at a time: the checklist goes on once it's closed
                p.wait()
                opened = ""
        else:
            return


def webcam_step(w):
    if webcam.is_on():
        return
    if ask_default_no(_("Add Webcam Control to Brave and Chrome?\n\nIn meetings in the browser, it lets you pick your "
             "camera's size, frame rate, light, color and framing. It runs only on meeting sites, and the site still "
             "asks before it can use the camera.\n\nYes adds it. No leaves the browsers as they are. Either way, "
             "it's in Wheelhouse, Apps, any time."),
           ok=_("Yes, add it"), cancel=_("No"), title=w) == "ok":
        webcam_on(w)


def webcam_on(w):
    rc = common.run_with_progress(N_("Adding Webcam Control to Brave and Chrome."),
                                  ["pkexec", ADMIN_PROGRAM, "webcam-control", "on"], title=w)
    if rc != 0:
        say(_("Webcam Control wasn't added. Nothing changed."), "warning", title=w)
        return rc
    if webcam.browsers_installed():
        say(_("Webcam Control is added. If Brave or Chrome is open, close it and open it again. Webcam Control is "
              "in the browser's extensions menu, the puzzle piece."), title=w)
        return 0
    picked = ask(_("Webcam Control is added, but Brave and Chrome from Flathub aren't installed, so there's "
                   "nothing to show it in yet.\n\nInstall one now? Both are free and update by themselves. Chrome "
                   "from Flathub is Google's own Chrome, put in its package by volunteers, not by Google.\n\nOr Not "
                   "now: it's in Wheelhouse, Apps, any time."),
                 ok=_("Install Brave"), extra=_("Install Chrome"), cancel=_("Not now"), title=w)
    return install_browser({"ok": "brave", "extra": "chrome"}[picked]) if picked else 0


def install_browser(which):
    from evenkeel_os_packages import flathub  # noqa: PLC0415  # the app tools load only when they're used
    return flathub.install(*webcam.BROWSERS[which])


def ask_to_set_up(extra=None):
    return ask(_("Welcome. A few things to set up, one at a time.\n\n"
                 "1. Media codecs, for web video\n2. Skip the disk password at startup\n3. How to get apps\n"
                 "4. Webcam Control, for meetings in the browser\n\n"
                 "Each can be skipped.\n\nRecommended: Start. Or Later: this opens again at the next login. Or Don't "
                 "show again: it's in Wheelhouse any time."),
               ok=_("Start"), cancel=_("Later"), extra=extra, title=_("Setup checklist"))


def setup_checklist_at_first_login():
    # Once per user, at first login; not for users set up before the checklist existed.
    if not GUI or SETUP_SHOWN.exists() or CODECS_ASKED.exists():
        return 0
    a = ask_to_set_up(_("Don't show again"))
    if a in ("ok", "extra"):
        jobs.remember(SETUP_SHOWN)
    return setup_steps(a)


def setup_checklist():
    return setup_steps(ask_to_set_up())


def setup_steps(answer):
    w = _("Setup checklist")
    if answer != "ok":
        return 1
    disk_before = common.DISK_UNLOCK_ON.exists()
    waiting_before = any(d.get("staged") for d in (health.deployments() or []))
    for step in (codecs_step, disk_step, apps_step, webcam_step):
        step(w)
    # One restart at the end, for codecs and disk unlock.
    disk_now = common.DISK_UNLOCK_ON.exists() and not disk_before
    waiting = any(d.get("staged") for d in (health.deployments() or []))
    later = []
    if waiting and not waiting_before:
        later.append(_("The media codecs start working after a restart."))
    elif waiting:
        later.append(_("A system update is also waiting for a restart."))
    if disk_now:
        later.append(_("From your next restart, the disk unlocks by itself."))
    jobs.setup_done()
    text = _("Setup is done.") + " " + " ".join(later) + ("\n\n" if later else "") + \
        _("It's in Wheelhouse if you want it again.")
    if waiting:
        offer_restart(text)
    else:
        say(text, title=w)
    return 0


def layout():
    w = _("Desktop layout")
    now = subprocess.run([LAYOUT_PROGRAM], capture_output=True, text=True, check=True).stdout.strip()
    new = "current" if now == "windows" else "windows"
    # Translators: {now} and {new} are phrases such as "the standard layout: a top bar and the logo menu".
    if ask(_("This desktop uses {now}.\n\nSwitch to {new}? It takes effect after you log out and back "
             "in.\n\nOr Keep it.").format(now=_(LAYOUTS[now]), new=_(LAYOUTS[new])),
           ok=_("Switch"), cancel=_("Keep it"), title=w) != "ok":
        return 1
    if common.run_with_progress(N_("Switching the desktop layout."), [LAYOUT_PROGRAM, new], title=w) != 0:
        common.not_changed(w)
        return 1
    say(_("Done. Log out and back in to see the new layout."), title=w)
    return 0
