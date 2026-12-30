"""Wheelhouse's tabs and its tools: what each one is called, where it shows, and what it runs."""
from dataclasses import dataclass

import evenkeel_os_answers as answers
import evenkeel_os_guide as guide
import evenkeel_os_jobs as jobs
from evenkeel_os_paths import ADMIN_PROGRAM, CODECS_PROGRAM, PACKAGES_PROGRAM, TOOLS_PROGRAM
from evenkeel_os_ui import N_, NC_, _, pgettext

TAB = "Wheelhouse tab"        # the translators' context for the tab names (NC_ needs it written out to find it)
# The tabs: name, icon, and the parts of the window shown on each, in order (the tools' page names).
TABS = [("home", NC_("Wheelhouse tab", "Home"), "go-home-symbolic", ("home",)),
        ("apps", NC_("Wheelhouse tab", "Apps"), "view-app-grid-symbolic", ("apps",)),
        ("updates", NC_("Wheelhouse tab", "Updates and disk"), "software-update-available-symbolic",
         ("updates", "disk", "safety")),
        ("network", NC_("Wheelhouse tab", "Network safety"), "network-wireless-symbolic", ("network",)),
        ("sharing", NC_("Wheelhouse tab", "Shared folders"), "folder-remote-symbolic", ("sharing",)),
        ("look", NC_("Wheelhouse tab", "Look and feel"), "applications-graphics-symbolic", ("look",)),
        ("help", NC_("Wheelhouse tab", "Help"), "help-about-symbolic", ("help",))]
TAB_OF = {part: key for key, _name, _icon, parts in TABS for part in parts}


# Everyday words that find the tools on two tabs
UNDO_WORDS = N_("rollback revert broke broken went wrong previous version")
DETAILS_WORDS = N_("logs report error crash broke broken problem not working")
SPACE_WORDS = N_("clean storage full space room cleanup")


def tr(text):
    """Text written with N_() in its own language, for the screen; nothing stays nothing."""
    return _(text) if text else ""


def answer_title(tool):
    """A tool's name on the answer screen; a guide page says it's the guide's."""
    topic = isinstance(tool.action, str) and tool.action.startswith("guide-")
    return _("Guide: {topic}").format(topic=tr(tool.title)) if topic else tr(tool.title)


def page_names():
    return {k: pgettext(TAB, n) for k, n, _icon, _parts in TABS}


@dataclass(eq=False)
class Tool:
    """One row: where it lives, what it says, and what it runs (a command line, or a function of the window)."""

    page: str
    group: str
    title: str
    about: str
    icon: str
    action: str | list
    command: str = ""
    keywords: str = ""
    key: str = ""         # for a row whose text shows the current state
    look: str = ""        # its card: small, navy, or own (its tab shows it its own way)

    def score(self, words):
        rest = " ".join([tr(self.about), self.about, self.command, tr(self.keywords), self.keywords])
        return answers.score(words, f"{tr(self.title)} {self.title}", rest)


def tool_list():
    t = [TOOLS_PROGRAM]
    p = [PACKAGES_PROGRAM]
    return [
        Tool("home", N_("Quick fixes"), *jobs.JOBS["undo-update"], "edit-undo-symbolic", t + ["undo-update"],
             "evenkeel-os-tools undo-update", UNDO_WORDS),
        Tool("home", N_("Quick fixes"), *jobs.JOBS["free-space"], "user-trash-symbolic", t + ["free-space"],
             "evenkeel-os-tools free-space", SPACE_WORDS),
        Tool("home", N_("Quick fixes"), *jobs.JOBS["problem-details"], "document-save-symbolic",
             t + ["problem-details"], "evenkeel-os-tools problem-details", DETAILS_WORDS),
        Tool("home", N_("Quick fixes"), *jobs.JOBS["setup"], "checkbox-checked-symbolic", t + ["setup"],
             "evenkeel-os-tools setup", N_("first start")),
        Tool("updates", N_("Updates"), N_("System Update"), N_("Update the system, apps, app boxes and Homebrew now"),
             "software-update-available-symbolic", ["/usr/bin/evenkeel-os-update"], "evenkeel-os-update",
             N_("upgrade uupd new version latest"), look="own"),
        Tool("updates", N_("Updates"), N_("What updated"),
             N_("What each update changed, by date: EvenKeelOS, system packages and apps"), "view-list-symbolic",
             "history", "", N_("history changes changelog what's new versions updated log")),
        Tool("updates", N_("Updates"), *jobs.JOBS["updates"], "alarm-symbolic", t + ["updates"],
             "evenkeel-os-tools updates", N_("pause resume"), key="updates"),
        Tool("updates", N_("Updates"), *jobs.JOBS["firmware"], "preferences-system-symbolic", t + ["firmware"],
             "evenkeel-os-tools firmware", N_("fwupd uefi")),
        Tool("updates", N_("Updates"), N_("Undo the last update"),
             N_("Go back to the version from before the last update. Automatic updates then pause for 3 days."),
             "edit-undo-symbolic", t + ["undo-update"], "evenkeel-os-tools undo-update", UNDO_WORDS),
        Tool("apps", N_("Add apps"), N_("Get apps"), N_("Browse and install apps in Bazaar. They update on their own."),
             "system-software-install-symbolic", ["gtk-launch", "io.github.kolunmi.Bazaar"], "",
             N_("bazaar store flathub install download software programs"), look="navy"),
        Tool("apps", N_("Add apps"), N_("Install a package file"),
             N_("Pick an .rpm or .deb file from Downloads"),
             "package-x-generic-symbolic", p + ["install"], "evenkeel-os-packages install", N_("rpm deb")),
        Tool("apps", N_("Apps you added"), N_("Remove apps"),
             N_("Apps you added from files, Get a VPN or Windows programs"),
             "user-trash-symbolic", p + ["remove"], "evenkeel-os-packages remove", N_("uninstall delete")),
        Tool("apps", N_("Apps you added"), N_("Start apps at login"),
             N_("Pick which ones open when you log in"),
             "media-playback-start-symbolic", p + ["login"], "evenkeel-os-packages login", N_("autostart")),
        Tool("apps", N_("Apps you added"), N_("Repair app boxes"),
             N_("Set a broken box up again. Your files aren't touched."),
             "applications-engineering-symbolic", p + ["repair"], "evenkeel-os-packages repair", N_("distrobox fix")),
        Tool("apps", N_("Extras"), N_("Media codecs"), N_("Optional formats left out for legal reasons"),
             "applications-multimedia-symbolic", [CODECS_PROGRAM, "gui"], "evenkeel-os-codecs gui",
             N_("h264 video audio")),
        Tool("apps", N_("Extras"), N_("Remove media codecs"), N_("Take the extra formats out again"),
             "edit-delete-symbolic", "codecs-remove", "evenkeel-os-codecs remove", N_("uninstall h264")),
        Tool("apps", N_("Extras"), *jobs.JOBS["vpn"], "network-vpn-symbolic", p + ["vpn"],
             "evenkeel-os-packages vpn", N_("mullvad proton ivpn nordvpn")),
        Tool("apps", N_("Add apps"), N_("Windows programs"),
             N_("Pick an .exe or .msi to get its Linux version"),
             "application-x-executable-symbolic", "windows", "evenkeel-os-packages windows FILE", N_("exe msi")),
        Tool("apps", N_("Extras"), N_("Zoom meetings"), "", "camera-video-symbolic", "zoom", "",
             N_("chrome"), key="zoom"),
        Tool("apps", N_("Extras"), N_("Webcam Control"),
             N_("Your camera's size, frame rate, light, color and framing, in Brave and Chrome"),
             "camera-video-symbolic", "webcam",
             f"pkexec {ADMIN_PROGRAM} webcam-control on (or off)",
             N_("camera webcam brave chrome resolution frame rate fps meet teams extension")),
        Tool("network", N_("This network"), N_("Network safety"),
             N_("Home, Work or Public place, and what each lets in"),
             "security-high-symbolic", "network",
             "nmcli connection modify NETWORK connection.zone evenkeel-home (or evenkeel-work, evenkeel-public)",
             N_("firewall wifi wi-fi wired zone home work public ssh printer ports internet safe security")),
        Tool("network", N_("This network"), N_("Let an app in"),
             N_("Pick an app or game so other computers can reach it"),
             "network-transmit-receive-symbolic", "ports",
             f"pkexec {ADMIN_PROGRAM} let-in home app SERVICE (or work, public)",
             N_("allow open firewall game server steam minecraft jellyfin plex syncthing localsend")),
        Tool("network", N_("This network"), N_("Open a port"), N_("Let in a port by its number, with a name for it"),
             "list-add-symbolic", "ports",
             f"pkexec {ADMIN_PROGRAM} let-in home ports NAME 8080/tcp (or work, public)",
             N_("port number tcp udp allow open firewall forward")),
        Tool("sharing", N_("Shared folders"), N_("Shared folders"),
             N_("Let computers on your Home network open folders you pick, with a password"),
             "folder-remote-symbolic", "sharing",
             f"pkexec {ADMIN_PROGRAM} sharing add FOLDER ro (or rw)",
             N_("samba smb share sharing windows mac network folder files nas")),
        Tool("disk", N_("Disk space"), N_("Free up disk space"), N_("Remove old system versions and unused app parts"),
             "user-trash-symbolic", t + ["free-space"], "evenkeel-os-tools free-space", SPACE_WORDS),
        Tool("disk", N_("Starting the computer"), *jobs.JOBS["disk-unlock"], "channel-secure-symbolic",
             t + ["disk-unlock"], "evenkeel-os-tools disk-unlock", N_("tpm luks encryption"), key="disk-unlock"),
        Tool("safety", N_("Advanced"), N_("Boot options"),
             N_("Fixes for screen flicker and drive freezes, or your own kernel settings"),
             "preferences-other-symbolic",
             "bootopts", "pkexec /usr/libexec/evenkeel-os-boot-options set SETTING... (the full list)",
             N_("kernel arguments karg kargs grub flicker psr panel replay amdgpu i915 xe nvme freeze"), look="small"),
        Tool("safety", N_("Advanced"), *jobs.JOBS["bios"], "system-reboot-symbolic", t + ["bios"],
             "evenkeel-os-tools bios", N_("uefi firmware setup"), look="small"),
        Tool("look", N_("Desktop layout"), *jobs.JOBS["layout"], "view-grid-symbolic", "layout",
             "evenkeel-os-layout windows (or current)", N_("taskbar start menu windows-style dock top bar")),
        Tool("look", N_("Colors and wallpaper"), N_("Accent color and wallpaper"),
             N_("Teal to start. Folder icons follow whatever color you pick."), "applications-graphics-symbolic",
             ["gnome-control-center", "background"], "", N_("theme folder appearance background"), look="own"),
        Tool("look", N_("Light and dark"), N_("Light and dark"),
             N_("Switch to the dark style at sunset, or at times you pick"),
             "weather-clear-night-symbolic", "dark", "",
             N_("dark mode light mode schedule night sunset sunrise theme")),
        Tool("look", N_("Wallpaper slideshow"), N_("Wallpaper slideshow"),
             N_("Change the wallpaper to the next picture in a folder"),
             "image-x-generic-symbolic", "slides", "", N_("background pictures photos rotate change")),
        Tool("look", N_("Fonts and text"), N_("Fonts and text size"),
             N_("Pick the fonts for menus, documents and code"),
             "font-x-generic-symbolic", "fonts", "", N_("font typeface bigger smaller text scaling large hard read")),
        Tool("help", N_("EvenKeelOS guide"), N_("EvenKeelOS guide"),
             N_("How to do things, step by step: the desktop, files, apps and more"), "help-about-symbolic",
             "guide", "evenkeel-os-tools --page=guide", N_("guide manual help how to tutorial windows beginner"),
             look="small"),
        *[Tool("help", N_("EvenKeelOS guide"), title, about, icon, f"guide-{key}", "",
               "guide how to " + " ".join(f"{h} {_(h)}" for h, _steps in articles), look="small")
          for key, title, icon, about, articles in guide.TOPICS],
        Tool("help", N_("When something goes wrong"), N_("Save problem details"),
             N_("Makes one file of recent errors. Email it to your helper."), "document-save-symbolic",
             t + ["problem-details"], "evenkeel-os-tools problem-details", DETAILS_WORDS),
        Tool("help", N_("When something goes wrong"), N_("Undo the last update"),
             N_("If it started after an update, go back to the version from before it"), "edit-undo-symbolic",
             t + ["undo-update"], "evenkeel-os-tools undo-update", UNDO_WORDS),
        Tool("help", N_("When something goes wrong"), *jobs.JOBS["test-sleep"], "weather-clear-night-symbolic",
             t + ["test-sleep"], "evenkeel-os-tools test-sleep", N_("suspend sleep wake resume lid battery")),
        Tool("safety", N_("Advanced"), *jobs.JOBS["test-rollback"], "view-refresh-symbolic",
             t + ["test-rollback"], "evenkeel-os-tools test-rollback", N_("greenboot repair settings"), look="small"),
        Tool("safety", N_("Advanced"), *jobs.JOBS["test-messages"], "dialog-warning-symbolic",
             t + ["test-messages"], "evenkeel-os-tools test-messages",
             N_("firmware efivarfs nvram secure boot boot partition tpm"), look="small"),
    ]
