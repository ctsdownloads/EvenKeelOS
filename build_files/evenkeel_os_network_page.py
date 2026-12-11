"""Network in Wheelhouse: which place each network is, and what Home also lets in."""
import threading

from evenkeel_os_gtk import GLib, Gtk
import evenkeel_os_letin_page as letin_page
import evenkeel_os_network as net
import evenkeel_os_panel_words as panel_words
import evenkeel_os_tiles as tiles
from evenkeel_os_ui import _


class NetworkPage:
    """The tab; window is Wheelhouse's (admin_reply, toast, refresh, go, home and the narrow rows)."""

    def __init__(self, window):
        self.window = window
        self.rows, self.switches, self.updating = [], {}, False
        self.banner = tiles.Banner("security-high-symbolic", tiles.CROWS_NEST, _("Checking the network…"))
        self.fix = Gtk.Button(label=_("Fix"), halign=Gtk.Align.START, valign=Gtk.Align.CENTER, css_classes=["pill"],
                              visible=False)
        self.fix.connect("clicked", lambda *_args: window.admin_reply(["firewall", "default"],
                                                                      _("New networks are a Public place now.")))
        self.banner.words.append(self.fix)
        self.list = tiles.grid([])
        self.let_in = letin_page.LetIn(window)

    def fill(self, page):
        """Which place the network you're on is, every saved network's place, and what Home also lets in."""
        self.window.narrowest_rows.append(self.banner.words)
        page.add(self.banner.root)
        page.add(tiles.section(_("Your networks"), self.list,
                               line=_("Home lets in phones, file sharing and apps you run. Work and a Public place "
                                      "let nothing in.")))
        cards = []
        for service, icon, title, about in (
                ("ssh", "utilities-terminal-symbolic", _("Log in from another computer (SSH)"),
                 _("Off unless you need it")),
                ("ipp", "printer-symbolic", _("Share my printer"),
                 _("Other computers print to a printer plugged into this one"))):
            card = tiles.Tile(icon, title, about)
            switch = card.corner(Gtk.Switch(sensitive=False))
            switch.update_property([Gtk.AccessibleProperty.LABEL], [title])
            switch.connect("notify::active", self.on_switch, service, title)
            self.switches[service] = switch
            cards.append(card)
        cards.append(tiles.Tile("security-high-symbolic", _("Apps and ports let in"),
                                _("Let an app in, or open a port"), lambda: self.window.go("ports")))
        page.add(tiles.section(_("Also let in, on Home"), tiles.grid(cards),
                               line=_("Not on Work or a Public place. Each change asks for your password.")))

    def show(self, nets, default, services, let_in):
        self.updating = True
        shown = panel_words.network_banner(nets, default)
        self.banner.title.set_label(shown.title)
        self.banner.line.set_label(shown.line)
        self.banner.colour(*shown.colours)
        self.fix.set_visible(shown.can_fix)
        self.fill_list(nets, default)
        for service, switch in self.switches.items():
            switch.set_sensitive(services is not None)
            switch.set_active(bool(services) and service in services)
        self.let_in.show(let_in, shown.here)
        self.window.home.show_network(shown.here, next((n.name for n in nets if n.device), ""))
        self.updating = False

    def fill_list(self, nets, default):
        """A card for each saved network, or one saying there are none."""
        self.list.remove_all()
        self.rows = [self.network_card(n, default) for n in nets] or [tiles.Tile(
            "network-wireless-symbolic", _("No saved networks yet"))]
        for card in self.rows:
            self.list.append(card)
            self.list.get_last_child().set_focusable(False)

    def network_card(self, network, default):
        """A saved network's card: Home, Work and Public place to pick from, or a fixed Public place for open Wi-Fi."""
        zone = network.zone or default or net.PUBLIC
        icon = "network-wired-symbolic" if network.kind == net.WIRED else "network-wireless-symbolic"
        card = tiles.Tile(icon, network.name, panel_words.place_line(network), style=(
            "ek-picked",) if network.device else ())
        if network.fixed_public:
            card.set_subtitle(panel_words.open_wifi_line(network, zone))
            if zone != net.PUBLIC:      # set another way (a terminal); open Wi-Fi shouldn't let anything in
                card.button(_("Make it a Public place"), lambda: self.save_place(network, net.PUBLIC), ())
            return card
        names, picked = panel_words.place_choices(zone)
        if picked >= len(net.PLACES):       # a zone that is no place, set another way: none of the three is picked
            card.set_subtitle(f"{panel_words.place_line(network)}. {names[picked]}")
        row, buttons = tiles.choices(names[:len(net.PLACES)], picked, lambda i: self.on_place(i, network),
                                     ("ek-places",))
        for b, place in zip(buttons, net.PLACES, strict=True):
            b.add_css_class(f"ek-{place}")
        card.add_choices(row)
        return card

    def on_place(self, picked, network):
        if not self.updating:
            self.save_place(network, list(net.PLACES)[picked])

    def save_place(self, network, zone):
        def save():
            done = net.set_place(network, zone)
            place = _(net.PLACES[zone])
            GLib.idle_add(self.window.toast, {
                # Translators: {place} is Home, Work or Public place.
                "now": _("{name} is {place} now.").format(name=network.name, place=place),
                # Translators: {place} is Home, Work or Public place.
                "later": _("{name} is {place} from the next time it connects.").format(name=network.name,
                                                                                       place=place),
            }.get(done, _("{name} didn't change. Try again.").format(name=network.name)))
            GLib.idle_add(self.window.refresh)
        threading.Thread(target=save, daemon=True).start()

    def on_switch(self, switch, _param, service, title):
        if not self.updating:
            self.window.admin_reply(["firewall", service, "on" if switch.get_active() else "off"],
                                    (_("{name}: on.") if switch.get_active() else _("{name}: off.")).format(
                                        name=title))
