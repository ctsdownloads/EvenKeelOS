"""What the Wheelhouse window says about the network and sharing, worked out from their state with no window."""
import socket
from typing import NamedTuple

import evenkeel_os_network as net
import evenkeel_os_sharing as sharing
from evenkeel_os_ui import N_, _

PLACE_WORDS = {net.WORK: N_("a Work network"), net.PUBLIC: N_("a Public place")}
ZONE_TITLES = {net.HOME: N_("{name} is your home network"), net.WORK: N_("{name} is your work network"),
               net.PUBLIC: N_("{name} is a public place")}
NETWORK_COLOURS = {net.HOME: "ek-home", net.PUBLIC: "ek-public"}      # Work keeps the navy every banner has
# A tool that opens a page of Wheelhouse's own, and the page; tabs, or pages inside a tab.
SECTION_PAGES = {"layout": "look", "network": "network", "sharing": "sharing", "bootopts": "boot", "webcam": "webcam",
                 "ports": "ports", "history": "history", "dark": "dark", "slides": "slides", "fonts": "fonts"}
DETAIL_CARDS = ("bootopts", "webcam", "history")        # pages inside a tab opened from a card of their tool's own
# The tab each page inside a tab is under.
DETAIL_TAB = {"boot": "updates", "history": "updates", "ports": "network", "webcam": "apps", "dark": "look",
              "slides": "look", "fonts": "look", "terminal": "help"}


class NetworkBanner(NamedTuple):
    """The Network safety banner: its words, the colours added to it, if Fix shows, and the place here."""

    title: str
    line: str
    colours: tuple
    can_fix: bool
    here: str | None      # the place the connected network is in; None when there is none


def section_page(action):
    """The page a tool opens inside the window when its action is a section's name; None for any other action."""
    return SECTION_PAGES.get(action) if isinstance(action, str) else None


def webcam_line(state, browsers):
    """What the Webcam Control switch says under its name; state is "on", "off" or "mixed"."""
    if state == "mixed":
        return _("In one browser only, or its file was changed. Turn it on or off to set both.")
    if not browsers:
        return (_("On.") if state == "on" else _("Off.")) + " " + _(
            "Brave and Chrome from Flathub aren't installed, so there's nothing to show it in yet. Chrome from "
            "Flathub is Google's own Chrome, put in its package by volunteers, not by Google.")
    return (_("On. It's in the browser's extensions menu, the puzzle piece.") if state == "on" else
            _("Off. Adds your camera's size, frame rate, light, color and framing to meetings in Brave and Chrome."))


def place_words(zone):
    """The place a network is in, as a phrase for a sentence."""
    return _(PLACE_WORDS.get(zone, N_("not a Home network")))


def sharing_banner(state, nets, ready, running, home):
    """The banner's title, its line, and whether it needs attention."""
    if not ready:
        return (_("Shared folders can't start"),
                _("{path} was changed on this computer. Put back the EvenKeelOS version to use Shared "
                  "folders.").format(path=sharing.SMB_CONF), True)
    if not state["on"]:
        return (_("Sharing is off"), _("Turn it on below, and computers on your Home network can open the "
                                       "folders you pick."), False)
    if not home:
        on = next((n for n in nets if n.device), None)
        place = place_words(on.zone or net.PUBLIC) if on else ""
        return (_("Sharing waits for a Home network"),
                # Translators: {place} is a phrase such as "a Work network" or "a Public place".
                (_("{name} is {place}, so nothing is shared here.").format(name=on.name, place=place) if on
                 else _("Not connected.")) + " " + _("Sharing starts by itself on a Home network."), False)
    if not any(f["owner"] in state["passwords"] for f in state["folders"]):
        return (_("Nothing is shared yet"), _("Add a folder and set the sharing password below."), False)
    if not running:
        return (_("Sharing didn't start"), _("Turn sharing off and on again. If this stays, use Save problem "
                                             "details in Help."), True)
    wired = any(n.kind == net.WIRED for n in home)
    return (_("Sharing on {networks}").format(networks=", ".join(n.name for n in home)),
            _("Other computers find this one as {host}: in Files under Network on Linux, in Finder "
              "under Network on a Mac, and under Network in File Explorer on Windows.").format(
                  host=socket.gethostname()) +
            (" " + _("A wired network is set to Home, so this happens on any cable you plug in.")
             if wired else ""), wired)


def network_words(on, default):
    """The Network safety banner's title and line; on is the connected network, default the firewall's default zone."""
    if default is None:
        return (_("The firewall isn't answering"),
                _("Network safety can't check or change it right now. Restart the computer. If this stays, use "
                  "Save problem details in Help."))
    if on:
        zone = on.zone or default or net.PUBLIC
        title = (_(ZONE_TITLES[zone]).format(name=on.name) if zone in ZONE_TITLES else
                 _("{name} uses another firewall setting: {zone}").format(name=on.name, zone=zone))
        return title, _(net.LETS_IN.get(zone, N_("Pick Home, Work or Public place for it below.")))
    return _("Not connected"), _("The next network you join starts as a Public place.")


def network_banner(nets, default):
    """What the Network safety banner shows for the saved networks and the firewall's default zone."""
    on = next((n for n in nets if n.device), None)
    here = (on.zone or default or net.PUBLIC) if on else None
    title, line = network_words(on, default)
    public = default == net.PUBLIC
    colours = [NETWORK_COLOURS[here]] if here in NETWORK_COLOURS else []
    if not public:
        colours.append("ek-warn")
    if default is not None and not public:
        line = _("New networks on this computer aren't a Public place yet. Fix sets that.")
    return NetworkBanner(title, line, tuple(colours), not public and default is not None, here)


def connection_line(network):
    """A saved network's kind, and that it is connected now when it is."""
    kind = _(net.KIND_NAMES[network.kind])
    return _("{kind}, connected now").format(kind=kind) if network.device else kind


def open_wifi_line(network, zone):
    """The line under an open Wi-Fi network: it is a Public place, or it was set to something else."""
    about = connection_line(network)
    if zone == net.PUBLIC:
        return _("{about}. Open Wi-Fi is always a Public place.").format(about=about)
    return _(
        # Translators: {place} is Home, Work or Public place.
        "{about}. Open Wi-Fi, but set to {place}. Anyone can make a network with its name.").format(
            about=about, place=_(net.PLACES.get(zone, zone)))


def place_line(network):
    """The line under a saved network that has a drop-down for its place."""
    about = connection_line(network)
    if network.kind == net.WIRED:
        return _("{about}. Applies to every cable you plug in, not only this one").format(about=about)
    return about


def place_choices(zone):
    """The names for a network's place drop-down and the one picked; a zone that is no place gets its own."""
    names = [_(v) for v in net.PLACES.values()]
    if zone in net.PLACES:
        return names, list(net.PLACES).index(zone)
    return names + [_("Other ({zone})").format(zone=zone)], len(names)
