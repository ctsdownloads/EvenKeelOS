"""The language, keyboard, network, time zone and date screens of the installer."""
import datetime
import types

import pytest
from installer_fakes import chosen, shown, titles

LANGUAGES = [("pt", "Portuguese", "Português"), ("de", "German", "Deutsch"), ("en", "English", "English")]
LOCALES = {"pt": [("pt_BR.UTF-8", "pt_BR", "Português (Brasil)"), ("pt_PT.UTF-8", "pt_PT", "Português (Portugal)")],
           "de": [("de_DE.UTF-8", "de_DE", "Deutsch")],
           "en": [("en_US.UTF-8", "en_US", "English (United States)")]}
KEYBOARDS = {"us": "English (US)", "de": "German", "fr": "French", "ru": "Russian"}
NO_CONSOLE_KEYMAP = {"ru"}
WHEN = datetime.datetime(2027, 1, 31, 14, 30)


@pytest.fixture(autouse=True)
def world(installer, monkeypatch):
    """What the computer offers (languages, keyboards, networks, zones) and the language calls made."""
    data = installer.data
    state = types.SimpleNamespace(used=[], network=(False, []), suggested=["de", "fr"], twelve_hour=False)
    monkeypatch.setattr(installer.i18n, "use", state.used.append)
    monkeypatch.setattr(data, "languages", lambda: list(LANGUAGES))
    monkeypatch.setattr(data, "locales", lambda lang: LOCALES[lang])
    monkeypatch.setattr(data, "keyboards", lambda: KEYBOARDS)
    monkeypatch.setattr(data, "keyboard_name", lambda layout: KEYBOARDS[layout])
    monkeypatch.setattr(data, "suggested_keyboards", lambda _locale: state.suggested)
    monkeypatch.setattr(data, "has_console_keymap", lambda layout: layout not in NO_CONSOLE_KEYMAP)
    monkeypatch.setattr(data, "uses_12_hour", lambda _locale: state.twelve_hour)
    monkeypatch.setattr(data, "network", lambda: state.network)
    monkeypatch.setattr(data, "timezones", lambda: {
        "Europe": [("Europe/Paris", "Paris"), ("Europe/Berlin", "Berlin")],
        "America": [("America/Argentina/Buenos_Aires", "Argentina, Buenos Aires")]})
    return state


@pytest.mark.parametrize(("when", "words"), [
    (datetime.datetime(2027, 3, 5, 14, 30), "5 March 2027, 14:30"),
    (datetime.datetime(2027, 12, 31, 7, 5), "31 December 2027, 07:05"),
])
def test_a_date_and_time_is_written_with_the_month_name(installer, when, words):
    assert installer.locale_screens.time_text(when) == words


@pytest.fixture
def language(make):
    screen = make("LanguageScreen")
    screen.enter()
    return screen


def test_the_languages_are_listed_by_name_with_the_native_name_only_when_it_differs(language):
    assert shown(language) == [("English", ""), ("German", "Deutsch"), ("Portuguese", "Português")]
    assert chosen(language) == [True, False, False]


def test_a_language_with_one_locale_is_chosen_at_once_and_the_installer_switches_to_it(language, world):
    screen = language
    screen.pick(1)
    assert (screen.c.locale, screen.stage, world.used) == ("de_DE.UTF-8", "language", ["de_DE.UTF-8"])
    assert screen.status() == "Chosen: de_DE.UTF-8."
    assert screen.win.updates == 1


def test_a_language_with_several_locales_asks_which_one(language, world):
    screen = language
    screen.pick(2)
    assert (screen.stage, screen.c.locale, world.used) == ("locale", "pt_BR.UTF-8", ["pt_BR.UTF-8"])
    assert shown(screen) == [("pt_BR.UTF-8", "Português (Brasil)"), ("pt_PT.UTF-8", "Português (Portugal)")]
    assert chosen(screen) == [True, False]
    assert (screen.back, "Back goes to the list" in screen.intro) == (True, True)


def test_a_locale_of_the_same_language_already_chosen_is_kept_when_asking_which(make):
    screen = make("LanguageScreen", locale="pt_PT.UTF-8")
    screen.enter()
    screen.pick(2)
    assert (screen.stage, screen.c.locale) == ("locale", "pt_PT.UTF-8")


def test_picking_a_locale_sets_it_and_back_returns_to_the_languages(language, world):
    screen = language
    screen.pick(2)
    screen.pick(1)
    assert (screen.c.locale, world.used[-1]) == ("pt_PT.UTF-8", "pt_PT.UTF-8")
    assert screen.go_back() is True
    assert (screen.stage, screen.back, titles(screen)) == ("language", False, ["English", "German", "Portuguese"])


def test_back_on_the_language_list_leaves_the_screen(language):
    assert language.go_back() is False


def test_the_keyboards_suggested_for_the_language_come_first_and_are_marked(make):
    screen = make("KeyboardScreen")
    screen.enter()
    assert shown(screen) == [("German", "Suggested"), ("French", "Suggested"), ("English (US)", ""),
                             ("Russian", "")]
    assert (screen.c.layouts, chosen(screen)) == (["de"], [True, False, False, False])


def test_a_suggestion_the_system_has_no_layout_for_is_left_out(make, world):
    world.suggested = ["xx", "fr"]
    screen = make("KeyboardScreen")
    screen.enter()
    assert (screen.c.layouts, titles(screen)[0]) == (["fr"], "French")


def test_layouts_picked_by_hand_are_not_replaced_by_the_suggestion(make):
    screen = make("KeyboardScreen", layouts=["ru"], layouts_chosen_by_hand=True)
    screen.enter()
    assert screen.c.layouts == ["ru"]


def test_clicking_a_layout_adds_it_and_clicking_again_takes_it_off(make):
    screen = make("KeyboardScreen")
    screen.enter()
    screen.pick(1)
    assert (screen.c.layouts, screen.c.layouts_chosen_by_hand) == (["de", "fr"], True)
    assert screen.status() == "Chosen: German, French."
    screen.pick(0)
    assert screen.c.layouts == ["fr"]


def test_the_last_layout_cannot_be_taken_off(make):
    screen = make("KeyboardScreen")
    screen.enter()
    screen.pick(0)
    assert screen.c.layouts == ["de"]


def test_the_start_keyboard_offers_only_layouts_the_text_console_has(make):
    screen = make("BootKeyboardScreen", layouts=["de"])
    screen.enter()
    assert shown(screen) == [("Same as above", "German"), ("English (US)", ""), ("French", ""), ("German", "")]
    assert (screen.c.boot_layout, chosen(screen)) == (None, [True, False, False, False])


def test_a_first_layout_the_console_lacks_makes_the_start_keyboard_us(make):
    screen = make("BootKeyboardScreen", layouts=["ru"])
    screen.enter()
    assert screen.c.boot_layout == "us"
    assert titles(screen) == ["English (US)", "French", "German"]
    assert screen.status() == "Russian can't be used before EvenKeelOS loads. Chosen: English (US)."


def test_a_start_keyboard_already_chosen_is_kept_when_the_first_layout_lacks_a_console_keymap(make):
    screen = make("BootKeyboardScreen", layouts=["ru"], boot_layout="fr")
    screen.enter()
    assert screen.c.boot_layout == "fr"


@pytest.mark.parametrize(("pick", "boot"), [(0, None), (1, "us"), (3, "de")])
def test_picking_a_start_keyboard_when_same_as_above_is_offered(make, pick, boot):
    screen = make("BootKeyboardScreen", layouts=["de"], boot_layout="fr")
    screen.enter()
    screen.pick(pick)
    assert screen.c.boot_layout == boot


def test_picking_a_start_keyboard_when_same_as_above_is_not_offered(make):
    screen = make("BootKeyboardScreen", layouts=["ru"])
    screen.enter()
    screen.pick(1)
    assert screen.c.boot_layout == "fr"
    assert screen.status() == "Russian can't be used before EvenKeelOS loads. Chosen: French."


def test_the_start_keyboard_status_when_it_is_the_same_as_above(make):
    screen = make("BootKeyboardScreen", layouts=["fr"])
    screen.enter()
    assert screen.status() == "Chosen: French."


NETWORKS = [{"ssid": "Cafe", "signal": 80, "secured": True, "connected": False, "sign_in": False},
            {"ssid": "Guest", "signal": 40, "secured": False, "connected": False, "sign_in": False}]


@pytest.fixture
def joins(installer, monkeypatch):
    """Each Wi-Fi join the screen starts, as [ssid, password, done]; done(ok) finishes it."""
    started = []
    monkeypatch.setattr(installer.locale_screens.wifi_join, "join", lambda *args: started.append(list(args)))
    return started


@pytest.fixture
def wifi(make, world, joins):
    world.network = (False, NETWORKS)
    screen = make("NetworkScreen")
    screen.enter()
    return screen


def test_the_network_list_shows_each_wifi_with_its_signal_and_whether_a_password_is_needed(wifi):
    assert shown(wifi) == [("Cafe", "Needs a password. Signal 80%."), ("Guest", "No password needed. Signal 40%.")]
    assert "Or click Next to go on without it" in wifi.intro
    assert wifi.ready() is True


@pytest.mark.parametrize(("wired", "found", "words"), [
    (True, [], "Wired network: connected."),
    (False, [], "Wired network: not connected. No Wi-Fi networks found."),
    (False, NETWORKS, "Wired network: not connected."),
])
def test_the_network_status_says_if_a_wire_is_connected(make, world, wired, found, words):
    world.network = (wired, found)
    screen = make("NetworkScreen")
    screen.enter()
    assert screen.status() == words


def test_the_refresh_button_asks_for_the_networks_again(wifi, world):
    world.network = (True, [])
    (name, action), = wifi.actions()
    action()
    assert (name, wifi.wired, shown(wifi)) == ("Refresh", True, [])


def test_an_open_network_is_joined_without_a_password_and_no_program_is_run(wifi, joins, installer):
    wifi.pick(1)
    (ssid, password, _done), = joins
    assert (ssid, password) == ("Guest", "")
    assert installer.launcher.children == []
    assert wifi.status() == "Connecting to Guest..."


def test_joining_an_open_network_that_works_says_so_and_leaves_the_list(wifi, world, joins):
    wifi.pick(1)
    world.network = (True, NETWORKS)
    joins[0][2](True)
    assert (wifi.status(), wifi.chosen, wifi.placing, wifi.ready()) == ("Connected to Guest.", None, None, True)
    assert wifi.wired is True


@pytest.mark.parametrize(("pick", "words"), [(0, "Could not connect to Cafe. Check the password."),
                                             (1, "Could not connect to Guest.")])
def test_a_network_that_cannot_be_joined_says_so_and_asks_to_check_a_password_only_if_it_has_one(wifi, joins, pick,
                                                                                                  words):
    wifi.pick(pick)
    wifi.password.set_text("hunter2")
    wifi.connect_wifi()
    joins[-1][2](False)
    assert wifi.status() == words
    assert wifi.chosen == (NETWORKS[0] if pick == 0 else None)       # a password to retype, or back to the list


def test_while_joining_clicks_connect_and_back_wait_and_the_answer_still_lands(wifi, joins):
    wifi.pick(1)
    wifi.pick(0)                # a second click while joining does nothing
    wifi.connect_wifi()         # nor does Connect again
    assert (len(joins), wifi.chosen, wifi.actions()) == (1, NETWORKS[1], [])
    assert wifi.go_back() is True and wifi.status() == "Connecting to Guest..."
    joins[0][2](False)
    assert wifi.status() == "Could not connect to Guest."


def test_connect_with_no_password_typed_waits_for_it(wifi, joins):
    wifi.pick(0)
    wifi.password.set_text("")
    wifi.connect_wifi()
    assert joins == []


def test_a_work_or_school_network_says_how_to_join_it_and_can_t_be_clicked(make, world, joins):
    world.network = (False, [{**NETWORKS[0], "sign_in": True}])
    screen = make("NetworkScreen")
    screen.enter()
    assert shown(screen) == [("Cafe", "Needs a work or school sign-in. Join it from the menu at the top right of "
                                      "the screen.")]
    screen.pick(0)
    assert (screen.chosen, joins) == (None, [])


def test_a_wifi_network_joined_before_the_installer_opened_is_shown_as_connected(make, world, joins):
    world.network = (False, [{**NETWORKS[0], "connected": True}, NETWORKS[1]])
    screen = make("NetworkScreen")
    screen.enter()
    assert shown(screen) == [("Cafe", "Connected"), ("Guest", "No password needed. Signal 40%.")]
    assert chosen(screen) == [True, False]
    assert screen.status() == "Wi-Fi: connected to Cafe."
    assert screen.intro == "This computer is connected to Cafe. Click Next."
    screen.pick(0)
    assert (screen.chosen, joins) == (None, [])


def test_a_secured_network_asks_for_its_password_first(wifi, joins):
    wifi.pick(0)
    assert joins == []
    assert (wifi.list.told("set_visible")[-1], wifi.password_box.told("set_visible")[-1]) == ((False,), (True,))
    assert wifi.password.told("grab_focus") == [()]
    assert wifi.items() == []
    assert wifi.intro == "Type the password for Cafe, then click Connect. Back goes to the list."
    (name, action), = wifi.actions()
    assert name == "Connect"
    wifi.password.set_text("hunter2")
    action()
    assert joins[0][:2] == ["Cafe", "hunter2"]


def test_pressing_enter_in_the_password_box_connects(wifi, joins):
    wifi.pick(0)
    wifi.password.set_text("hunter2")
    wifi.password.fire("entry-activated")
    assert joins[0][:2] == ["Cafe", "hunter2"]


def test_back_from_the_password_goes_to_the_list_and_forgets_the_choice(wifi):
    wifi.pick(0)
    assert wifi.go_back() is True
    assert (wifi.chosen, wifi.status()) == (None, "Wired network: not connected.")
    assert wifi.go_back() is False


def test_a_secured_network_that_joined_asks_where_it_is(wifi, installer, monkeypatch, joins):
    cafe = types.SimpleNamespace(name="Cafe", needs_asking=True)
    home = types.SimpleNamespace(name="Home", needs_asking=False)
    monkeypatch.setattr(installer.locale_screens.net, "networks", lambda: [home, cafe])
    wifi.pick(0)
    wifi.password.set_text("hunter2")
    wifi.connect_wifi()
    joins[0][2](True)
    assert (wifi.placing, wifi.chosen, wifi.ready(), wifi.actions()) == (cafe, None, False, [])
    assert "Where is Cafe?" in wifi.intro
    assert shown(wifi) == [("Home", "Your own home network"),
                           ("Work", "An office. Nothing gets in, and your folders aren't shared."),
                           ("Public place", "A café, hotel, airport, or anywhere else. Nothing gets in.")]
    assert chosen(wifi) == [False, False, True]


def test_a_joined_network_not_in_the_list_of_ones_to_ask_about_uses_the_first_to_ask(wifi, installer, monkeypatch,
                                                                                    joins):
    other = types.SimpleNamespace(name="Other", needs_asking=True)
    monkeypatch.setattr(installer.locale_screens.net, "networks", lambda: [other])
    wifi.pick(0)
    wifi.password.set_text("hunter2")
    wifi.connect_wifi()
    joins[0][2](True)
    assert wifi.placing is other


def test_a_joined_network_with_nothing_to_ask_about_goes_on(wifi, installer, monkeypatch, joins):
    monkeypatch.setattr(installer.locale_screens.net, "networks", list)
    wifi.pick(0)
    wifi.password.set_text("hunter2")
    wifi.connect_wifi()
    joins[0][2](True)
    assert (wifi.placing, wifi.ready()) == (None, True)


@pytest.mark.parametrize(("saved", "words"), [
    (True, "Cafe is saved as Work."),
    (False, "Cafe couldn't be saved as Work. EvenKeelOS asks again at the first login."),
])
def test_picking_where_the_network_is_saves_it_and_says_how_it_went(wifi, installer, monkeypatch, saved, words):
    cafe = types.SimpleNamespace(name="Cafe")
    calls = []
    monkeypatch.setattr(installer.locale_screens.net, "set_place",
                        lambda network, zone: calls.append((network, zone)) or saved)
    wifi.placing = cafe
    wifi.pick(1)
    assert calls == [(cafe, installer.locale_screens.net.WORK)]
    assert (wifi.status(), wifi.placing, wifi.ready()) == (words, None, True)


def test_back_from_asking_where_the_network_is_leaves_it_for_the_first_login(wifi):
    wifi.placing = types.SimpleNamespace(name="Cafe")
    assert wifi.go_back() is True
    assert (wifi.placing, wifi.ready()) == (None, True)


def test_the_network_boxes_are_titled_in_the_language_now_in_use(wifi):
    wifi.relabel()
    assert wifi.password.told("set_title") == [("Wi-Fi password",)]


@pytest.fixture
def zones(make):
    screen = make("TimeZoneScreen")
    screen.enter()
    return screen


def test_the_time_zone_list_starts_with_automatic_and_the_regions(zones):
    screen = zones
    assert shown(screen) == [("Automatic", "From the computer's location (recommended)"), ("America", ""),
                             ("Europe", "")]
    assert (chosen(screen), screen.status()) == ([True, False, False], "Chosen: Automatic.")


def test_picking_a_region_lists_its_cities_and_back_returns_to_the_regions(zones):
    screen = zones
    screen.pick(2)
    assert (screen.region, titles(screen)) == ("Europe", ["Berlin", "Paris"])
    assert "Which city in Europe has your time?" in screen.intro
    assert screen.go_back() is True
    assert (screen.region, screen.go_back()) == (None, False)


def test_picking_a_city_stores_the_time_zone_and_marks_its_region(zones):
    screen = zones
    screen.pick(2)
    screen.pick(1)
    assert (screen.c.timezone, chosen(screen)) == ("Europe/Paris", [False, True])
    assert screen.status() == "Chosen: Europe/Paris."
    screen.go_back()
    assert chosen(screen) == [False, False, True]


def test_a_city_with_a_region_inside_its_name_shows_both_parts(zones):
    screen = zones
    screen.pick(1)
    assert titles(screen) == ["Argentina, Buenos Aires"]


def test_automatic_clears_a_time_zone_chosen_before(make):
    screen = make("TimeZoneScreen", timezone="Europe/Berlin")
    screen.pick(0)
    assert (screen.c.timezone, screen.region) == (None, None)


@pytest.fixture
def clock(make):
    return make("DateTimeScreen", manual_time=WHEN)


def test_the_date_screen_offers_automatic_and_set_it_myself(clock):
    assert shown(clock) == [("Automatic", "From time servers on the internet (recommended)"), ("Set it myself", "")]
    assert chosen(clock) == [True, False]
    assert clock.status() == "Chosen: automatic, from Fedora's time servers."
    assert "Keep the clock right automatically" in clock.intro


def test_setting_it_myself_lists_the_five_parts(clock):
    clock.pick(1)
    assert clock.c.time_automatic is False
    assert shown(clock)[2:] == [("Year", "2027"), ("Month", "January"), ("Day", "31"), ("Hour", "14"),
                                ("Minute", "30")]
    assert clock.status() == "Chosen: 31 January 2027, 14:30."


def test_going_back_to_automatic_hides_the_five_parts(clock):
    clock.pick(1)
    clock.pick(0)
    assert clock.c.time_automatic is True
    assert titles(clock) == ["Automatic", "Set it myself"]


@pytest.mark.parametrize(("row", "stage", "first", "last"), [
    (2, "year", "2026", "2031"), (3, "month", "January", "December"), (4, "day", "1", "31"),
    (5, "hour", "00", "23"), (6, "minute", "00", "59"),
])
def test_each_part_opens_a_list_of_its_values_and_back_keeps_it_as_it_was(clock, row, stage, first, last):
    clock.pick(1)
    clock.pick(row)
    assert (clock.stage, titles(clock)[0], titles(clock)[-1], clock.ready()) == (stage, first, last, False)
    assert "Back keeps it as it is." in clock.intro
    assert clock.go_back() is True
    assert (clock.stage, clock.c.manual_time, clock.ready()) == ("main", WHEN, True)


def pick_value(clock, row, value):
    clock.pick(row)
    clock.pick(titles(clock).index(value))


@pytest.mark.parametrize(("row", "value", "result"), [
    (2, "2029", datetime.datetime(2029, 1, 31, 14, 30)),
    (4, "7", datetime.datetime(2027, 1, 7, 14, 30)),
    (5, "03", datetime.datetime(2027, 1, 31, 3, 30)),
    (6, "45", datetime.datetime(2027, 1, 31, 14, 45)),
])
def test_picking_a_value_sets_that_part_and_returns_to_the_main_list(clock, row, value, result):
    clock.pick(1)
    pick_value(clock, row, value)
    assert (clock.c.manual_time, clock.stage) == (result, "main")


def test_a_month_without_the_current_day_gets_its_last_day(clock):
    clock.pick(1)
    pick_value(clock, 3, "February")
    assert clock.c.manual_time == datetime.datetime(2027, 2, 28, 14, 30)


def test_a_leap_year_keeps_the_29th_of_february(make):
    screen = make("DateTimeScreen", manual_time=datetime.datetime(2027, 2, 28, 9, 0), time_automatic=False)
    pick_value(screen, 2, "2028")
    assert screen.c.manual_time == datetime.datetime(2028, 2, 28, 9, 0)
    pick_value(screen, 4, "29")
    assert screen.c.manual_time == datetime.datetime(2028, 2, 29, 9, 0)


def test_a_year_change_shortens_february_29_to_the_28th(make):
    screen = make("DateTimeScreen", manual_time=datetime.datetime(2028, 2, 29, 9, 0), time_automatic=False)
    pick_value(screen, 2, "2029")
    assert screen.c.manual_time == datetime.datetime(2029, 2, 28, 9, 0)


def test_the_time_servers_button_shows_only_with_automatic_time(clock):
    assert [name for name, _action in clock.actions()] == ["Time servers"]
    clock.pick(1)
    assert clock.actions() == []


def test_time_servers_are_added_cleaned_and_not_repeated(clock):
    clock.open_servers()
    assert (clock.stage, clock.server_box.told("set_visible")[-1], clock.server.told("grab_focus")) == (
        "servers", (True,), [()])
    assert [name for name, _action in clock.actions()] == ["Add"]
    for typed in (" 0.Pool .NTP.org ", "0.pool.ntp.org", ""):
        clock.server.set_text(typed)
        clock.add_server()
    assert (clock.c.time_servers, clock.server.get_text()) == (["0.pool.ntp.org"], "")
    clock.server.set_text("bad_name!")
    clock.add_server()
    assert (clock.c.time_servers, clock.server.get_text()) == (["0.pool.ntp.org"], "bad_name!")
    assert shown(clock) == [("0.pool.ntp.org", "")]
    assert "Time servers to use instead of Fedora's" in clock.intro


def test_a_time_server_is_taken_off_with_a_click_and_back_leaves_the_list(clock):
    clock.c.time_servers = ["a.example", "b.example"]
    clock.open_servers()
    clock.pick(0)
    assert clock.c.time_servers == ["b.example"]
    assert clock.ready() is False
    assert clock.go_back() is True
    assert (clock.stage, clock.server_box.told("set_visible")[-1]) == ("main", (False,))
    assert clock.status() == "Chosen: automatic, from b.example."


@pytest.mark.parametrize(("twelve", "words", "marks"), [
    (True, "Chosen: 12 hour.", [True, False]),
    (False, "Chosen: 24 hour.", [False, True]),
])
def test_the_clock_follows_the_language_until_the_person_picks(make, world, twelve, words, marks):
    world.twelve_hour = twelve
    screen = make("ClockScreen")
    assert (shown(screen), chosen(screen), screen.status()) == (
        [("12 hour", "3:30 PM"), ("24 hour", "15:30")], marks, words)


def test_picking_the_clock_overrides_the_language(make, world):
    world.twelve_hour = True
    screen = make("ClockScreen")
    screen.pick(1)
    assert (screen.c.clock_24, screen.c.uses_24_hour(), screen.status()) == (True, True, "Chosen: 24 hour.")
    screen.pick(0)
    assert (screen.c.clock_24, screen.win.updates) == (False, 2)


@pytest.mark.parametrize(("kind", "words"), [
    ("LanguageScreen", "Which language should EvenKeelOS use?"),
    ("KeyboardScreen", "Which keyboard layouts do you use? Click one to add it, or click it again to take it off."),
    ("BootKeyboardScreen", "If the disk is encrypted, its password is typed when the computer starts"),
    ("TimeZoneScreen", "Set the time zone automatically, or pick a region, then a city."),
    ("ClockScreen", "How should the clock show the time?"),
    ("EncryptionScreen", "Encrypting keeps the files on this disk private if the computer is lost or stolen."),
    ("RootScreen", "The root account is the system's own administrator."),
    ("UserScreen", "Type your full name. Your user name is made from it; type over it to change it."),
    ("ComputerNameScreen", "This is how the computer shows up on your network."),
    ("ExperienceScreen", "This sets what you see at first."),
    ("LayoutScreen", "How should the desktop look? Click one. You can switch later in Wheelhouse."),
    ("ReviewScreen", "Check everything. Click a line to change it, or click Install"),
])
def test_each_screen_tells_what_it_is_for(make, kind, words):
    assert make(kind).intro.startswith(words)


def test_the_time_server_box_is_titled_in_the_language_now_in_use(make):
    screen = make("DateTimeScreen")
    screen.relabel()
    assert screen.server.told("set_title") == [("Time server name",)]
