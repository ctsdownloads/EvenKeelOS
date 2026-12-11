import sys
import types

import evenkeel_os_network as net
import evenkeel_os_ui
import pytest
from panel_fakes import JOURNAL, Widget, install_toolkit

GOOD_DISK = types.SimpleNamespace(free=212 * 10 ** 9, used=300 * 10 ** 9, total=512 * 10 ** 9)
CARDS = 6
HALF = 0.5
ANIMATIONS_AFTER_ONE_RISE = 2      # the dial's, and the card's that rose


@pytest.fixture
def home(monkeypatch):
    """The Home module, loaded on a toolkit that notes every call; its own modules are not kept."""
    before = set(sys.modules)
    install_toolkit(monkeypatch)
    yield evenkeel_os_ui.load_program("build_files/evenkeel_os_home.py", "home")
    for name in set(sys.modules) - before:
        del sys.modules[name]


def state(**changes):
    return {"staged": None, "paused": None, "on": True, "boot_low": False, "since": "", "disk": GOOD_DISK,
            "setup_done": False, **changes}


class Window:
    """Wheelhouse's window as Home uses it: its tools, its tabs and the hero's button."""

    def __init__(self):
        self.calls = []
        self.tools = [types.SimpleNamespace(title="Free up disk space"), types.SimpleNamespace(title="Get apps"),
                      types.SimpleNamespace(title="Setup checklist")]

    def open_tab(self, key):
        self.calls.append(("open_tab", key))

    def activate_tool(self, tool):
        self.calls.append(("activate_tool", tool.title))

    def run_tool(self, title, argv):
        self.calls.append(("run_tool", title, argv))

    def toast(self, text):
        self.calls.append(("toast", text))


def built(home):
    """Home with all its parts made, as the window makes them, on a page that notes what it holds."""
    made = home.Home(Window())
    page = Widget()
    made.fill(page)
    made.footer(page)
    return made, page


def clicked(widget):
    (handler,) = [h for signal, h, _extra in widget.handlers if signal == "clicked"]
    handler(widget)


def labels(widget):
    """The words of the labels a box holds, in order."""
    return [w.kwargs.get("label") for (w,) in widget.told("append")]


def test_all_is_well_says_so_and_offers_update_now(home):
    hero = home.hero_words(state())
    assert hero == home.Hero("All good", "Your computer is in good shape", "", ("update", "Update now"), False)


def test_a_new_version_waiting_comes_first_and_offers_a_restart(home):
    hero = home.hero_words(state(staged={"staged": True}, on=False, boot_low=True))
    assert (hero.title, hero.button, hero.warn) == ("A new version is ready", ("restart", "Restart now"), False)


def test_paused_updates_say_until_when_and_need_you(home):
    hero = home.hero_words(state(paused=1_796_000_000))
    assert hero.title.startswith("Automatic updates are paused until ")
    assert (hero.button, hero.warn, hero.label) == (("updates", "Resume now"), True, "")


def test_updates_turned_off_offer_to_turn_them_on(home):
    hero = home.hero_words(state(on=False))
    assert (hero.title, hero.button, hero.warn) == ("Automatic updates are off", ("updates", "Turn on"), True)


def test_a_nearly_full_startup_partition_offers_details(home):
    hero = home.hero_words(state(boot_low=True))
    assert hero == home.Hero("", "The startup partition is nearly full",
                             "It has less room than one new version needs.", ("boot-space", "Details"), True)


@pytest.mark.parametrize(("changes", "words"), [
    ({}, "Automatic updates on"), ({"on": False}, "Updates off"), ({"paused": 1_796_000_000},
                                                                     "Updates paused"),
    ({"staged": {}}, "Automatic updates on"), ({"staged": {"staged": True}}, "A new version is ready")])
def test_the_updates_chip_says_what_automatic_updates_are_doing(home, changes, words):
    assert home.updates_words(state(**changes)) == words


@pytest.mark.parametrize(("here", "words"), [
    (net.HOME, ("On a Home network", "Home network")), (net.WORK, ("On a Work network", "Work network")),
    (net.PUBLIC, ("In a Public place", "Public place")), (None, ("Not connected", "Not connected"))])
def test_the_place_is_said_for_the_chip_and_the_card(home, here, words):
    assert home.place_words(here) == words


def sized(widget, width, height):
    widget.get_width, widget.get_height = (lambda: width), (lambda: height)
    return widget


def shapes(snapshot, kind):
    """The SVG path of each shape drawn, and its colour, in order."""
    return [(path.args[0], paint.told("parse")[0][0]) for path, *_rest, paint in snapshot.told(kind)]


@pytest.mark.parametrize(("size", "moved", "scale"), [((944, 360), (0, 0), 1), ((1888, 360), (0, -180), 2),
                                                      ((472, 360), (-236, 0), 1)])
def test_the_scene_covers_the_hero_kept_centred(home, monkeypatch, size, moved, scale):
    monkeypatch.setattr(home.Graphene, "Point", lambda: types.SimpleNamespace(init=lambda x, y: (x, y)))
    snapshot = Widget()
    home.Sea.do_snapshot(sized(home.Sea(), *size), snapshot)
    assert snapshot.told("translate") == [(moved,)]
    assert snapshot.told("scale") == [(scale, scale)]


def test_the_scene_draws_its_shapes_back_to_front(home):
    snapshot = Widget()
    home.Sea.do_snapshot(sized(home.Sea(), 944, 360), snapshot)
    assert [(path, paint) for paint, path in home.SCENE] == shapes(snapshot, "append_fill")


@pytest.mark.parametrize(("value", "path"), [
    (1, "M 50 10 A 40 40 0 1 1 50 90 A 40 40 0 1 1 50 10"), (0.25, "M 50 10 A 40 40 0 0 1 90.00 50.00"),
    (0.75, "M 50 10 A 40 40 0 1 1 10.00 50.00")])
def test_a_ring_goes_clockwise_from_the_top(home, value, path):
    assert home.arc(50, 50, 40, value).args == (path,)


def test_an_empty_dial_is_only_its_ring(home):
    snapshot = Widget()
    home.Dial.do_snapshot(sized(home.Dial(), 104, 104), snapshot)
    assert [paint for _path, paint in shapes(snapshot, "append_stroke")] == [home.TRACK]


@pytest.mark.parametrize(("warn", "paint"), [(False, "#2bb3a3"), (True, "#f0b44c")])
def test_the_dial_fills_teal_or_amber(home, warn, paint):
    dial = sized(home.Dial(), 104, 104)
    dial.value, dial.warn = HALF, warn
    snapshot = Widget()
    dial.do_snapshot(snapshot)
    assert [p for _path, p in shapes(snapshot, "append_stroke")] == [home.TRACK, paint]


def test_animations_follow_gnomes_reduce_animation_setting(home, monkeypatch):
    settings = types.SimpleNamespace(get_property=lambda name: name == "gtk-enable-animations" and False)
    monkeypatch.setattr(home.Gtk.Settings, "get_default", lambda: settings)
    assert home.animations_on() is False


def test_home_holds_the_hero_setup_the_cards_then_the_footer(home):
    made, page = built(home)
    hero, tile, cards, footer = [w for (w,) in page.told("add")]
    assert hero is made.frame
    assert hero.kwargs["css_classes"] == ["ek-hero"]
    assert labels(tile.told("append")[1][0]) == ["Finish setting up", "Codecs, disk unlock, apps and Webcam Control"]
    assert labels(cards)[0] == "Your computer"
    assert len(made.cards) == CARDS
    assert footer.told("append")[1][0].kwargs["label"].startswith("Stuck? Help has step-by-step guides")


@pytest.mark.parametrize("done", [False, True])
def test_finish_setting_up_shows_until_the_checklist_got_to_its_end(home, monkeypatch, done):
    made = shown(home, monkeypatch, setup_done=done)
    assert made.tile.told("set_visible") == [(not done,)]


def test_continue_opens_the_setup_checklist(home):
    made, page = built(home)
    tile = page.told("add")[1][0]
    clicked(tile.told("append")[2][0])
    assert made.window.calls == [("activate_tool", "Setup checklist")]


def test_each_card_opens_its_tab(home):
    made, _page = built(home)
    for card in made.cards:
        clicked(card.told("append")[0][0])
    assert made.window.calls == [("open_tab", tab) for tab in ("updates", "updates", "network", "apps", "sharing",
                                                                "look")]


def test_the_disk_and_apps_cards_run_their_tools(home):
    made, _page = built(home)
    for n in (1, 3):
        clicked(made.cards[n].told("append")[3][0])
    assert made.window.calls == [("activate_tool", "Free up disk space"), ("activate_tool", "Get apps")]


def test_the_cards_with_fixed_words_have_them(home):
    made, _page = built(home)
    apps = made.cards[3]
    assert [w.told("set_label") for (w,) in apps.told("append")[1:3]] == [
        [("Get or add apps",)], [("Or drop an .rpm, .deb, .exe or .msi on the Apps page",)]]
    assert made.share_card[1].told("set_label") == [("Share folders with computers at home",)]
    assert made.look_card[1].told("set_label") == [("Layout, dark style, wallpaper and text size",)]


@pytest.mark.parametrize(("action", "opens"), [
    ("boot-space", ("run_tool", "Startup partition", ["/usr/bin/evenkeel-os-tools", "boot-space"])),
    ("updates", ("run_tool", "Automatic updates", ["/usr/bin/evenkeel-os-tools", "updates"]))])
def test_the_heros_button_opens_the_tool_home_is_showing(home, action, opens):
    made, _page = built(home)
    made.action = action
    clicked(made.button)
    assert made.window.calls == [opens]


def test_the_heros_button_otherwise_starts_system_update(home):
    made, _page = built(home)
    made.window.tools.insert(0, types.SimpleNamespace(title="System Update", command="evenkeel-os-update"))
    made.action = "update"
    clicked(made.button)
    assert made.window.calls == [("activate_tool", "System Update")]


@pytest.mark.parametrize("works", [True, False])
def test_restart_now_on_home_restarts_the_way_the_top_bar_does_or_says_it_didnt(home, monkeypatch, works):
    restarted = []
    monkeypatch.setattr(home.boot_page, "restart_now", lambda: restarted.append(True) or works)
    made, _page = built(home)
    made.action = "restart"
    clicked(made.button)
    assert restarted == [True]
    assert made.window.calls == ([] if works else [
        ("toast", "The restart didn't start. Use the menu at the top right.")])


def test_narrow_windows_stack_the_chips_then_drop_the_dial_and_both_hide_the_brands_name(home):
    made, _page = built(home)
    chips, least = made.narrow("brand")
    vertical = home.Gtk.Orientation.VERTICAL
    assert chips.told("add_setter") == [("brand", "visible", False), (made.chips, "orientation", vertical)]
    assert least.told("add_setter") == [
        ("brand", "visible", False), (made.chips, "orientation", vertical), (made.dial_box, "visible", False),
        (made.bottom, "orientation", vertical), (made.button, "halign", home.Gtk.Align.START),
        (made.tile, "orientation", vertical), (made.go, "halign", home.Gtk.Align.START)]


def shown(home, monkeypatch, animations=False, **changes):
    monkeypatch.setattr(home, "animations_on", lambda: animations)
    made, made.page = built(home)
    made.show(state(**changes))
    return made


def first_shown(made):
    """Home's cards come on screen."""
    (box,) = made.page.told("add")[2]
    ((handler,),) = [(h,) for signal, h, _extra in box.handlers if signal == "map"]
    handler(box)


def test_showing_all_is_well_fills_the_hero_chips_and_cards(home, monkeypatch):
    made = shown(home, monkeypatch, since="December 3")
    assert made.label.told("set_label") == [("ALL GOOD",)]
    assert made.title.told("set_label") == [("Your computer is in good shape",)]
    assert made.line.told("set_visible") == [(False,)]
    assert made.button.told("set_label") == [("Update now",)]
    assert made.frame.told("add_css_class") == []
    assert made.mark.told("set_from_icon_name") == [("object-select-symbolic",)]
    assert made.updates_chip.told("set_label") == [("Automatic updates on",)]
    assert made.updates_card[1].told("set_label") == [(
        "This version is from December 3. Undo is below, under Quick fixes, if you need it.",)]
    assert made.disk_chip.told("set_label") == [("212.0 GB free",)]
    assert made.disk_card[1].told("set_label") == [("300.0 GB of 512.0 GB used",)]


def test_showing_something_that_needs_you_turns_the_hero_amber(home, monkeypatch):
    made = shown(home, monkeypatch, on=False)
    assert made.label.told("set_visible") == [(False,)]
    assert made.frame.told("add_css_class") == [("ek-warn",)]
    assert made.mark.told("set_from_icon_name") == [("emblem-important-symbolic",)]
    assert made.updates_card[1].told("set_label") == [("Undo is below, under Quick fixes, if you need it.",)]


def test_the_network_card_names_the_place_and_the_network(home):
    made, _page = built(home)
    made.show_network(net.HOME, "Slower")
    made.show_network(None, "")
    made.show_network("trusted", "Lab")
    assert made.place_chip.told("set_label") == [("On a Home network",), ("Not connected",),
                                                 ("Another firewall setting",)]
    assert made.place_card[1].told("set_label") == [("Slower",), ("Connect to a network to see it here.",), ("Lab",)]


def test_the_sharing_card_says_what_its_tab_says_and_the_look_card_the_layout(home):
    made, _page = built(home)
    made.show_sharing("Sharing is off")
    made.show_layout("windows")
    made.show_layout("current")
    assert made.share_card[0].told("set_label") == [("Sharing is off",)]
    assert made.look_card[0].told("set_label") == [("Windows-style layout",), ("Standard layout",)]


def test_with_reduce_animation_on_the_dial_is_full_and_nothing_moves(home, monkeypatch):
    made = shown(home, monkeypatch)
    assert all(card.kwargs["opacity"] == 1 for card in made.cards)
    first_shown(made)
    assert made.ring.value == 1.0
    assert ("new", "TimedAnimation") not in JOURNAL
    assert all(card.told("set_opacity") == [(1,)] for card in made.cards)


def test_the_dial_fills_and_the_cards_rise_the_first_time_home_shows(home, monkeypatch):
    later = []
    monkeypatch.setattr(home.GLib, "timeout_add", lambda ms, fn, card: later.append((ms, fn, card)))
    made = shown(home, monkeypatch, animations=True)
    assert all(card.kwargs["opacity"] == 0 for card in made.cards)
    assert later == []
    first_shown(made)
    first_shown(made)
    assert [ms for ms, _fn, _card in later] == [n * home.RISE_STEP_MS for n in range(CARDS)]
    _ms, rise, card = later[1]
    assert rise(card) is False
    assert JOURNAL.count(("new", "TimedAnimation")) == ANIMATIONS_AFTER_ONE_RISE


def test_the_animation_steps_move_the_dial_and_a_card(home, monkeypatch):
    steps = []
    monkeypatch.setattr(home.Adw.CallbackAnimationTarget, "new", lambda step: steps.append(step) or Widget())
    monkeypatch.setattr(home.GLib, "timeout_add", lambda ms, fn, card: fn(card))
    made = shown(home, monkeypatch, animations=True)
    first_shown(made)
    dial, first_card = steps[0], steps[1]
    dial(HALF)
    assert made.ring.value == HALF
    first_card(HALF)
    assert made.cards[0].told("set_opacity")[-1] == (HALF,)
    assert made.cards[0].told("set_margin_top") == [(5,)]
    assert made.cards[0].told("set_margin_bottom") == [(5,)]
