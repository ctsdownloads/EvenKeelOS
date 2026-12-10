"""The disk, account, computer name, experience and review screens of the installer."""
import io
import types

import pytest
from installer_fakes import chosen, shown

OTHER = {"path": "/dev/sda", "model": "Old Disk", "size": "500 GB", "encrypted": True, "identity": "b"}
FIRST = {"path": "/dev/nvme0n1", "model": "Samsung", "size": "1 TB", "encrypted": False, "identity": "a"}
LUKS_NOTE = "/dev/sda, has encrypted data"
PASSWORD = "correct horse"


@pytest.fixture
def system_names(installer, monkeypatch):
    """The names this system already has are root and daemon, whatever the computer running the tests has."""
    monkeypatch.setattr(installer.disk_screens, "system_names", lambda: {"root", "daemon"})


@pytest.fixture
def disks(installer, monkeypatch):
    """The disks the computer has, and whether the BIOS hides one; change .found and .hidden in the test."""
    state = types.SimpleNamespace(found=[FIRST, OTHER], hidden=False)
    monkeypatch.setattr(installer.data, "disks", lambda: state.found)
    monkeypatch.setattr(installer.fitcheck, "raid_hidden", lambda: state.hidden)
    return state


def test_the_disk_list_names_each_disk_and_flags_the_ones_with_encrypted_data(make, disks):
    screen = make("DiskScreen")
    screen.enter()
    assert shown(screen) == [("Samsung, 1 TB", "/dev/nvme0n1"), ("Old Disk, 500 GB", LUKS_NOTE)]
    assert chosen(screen) == [False, False]


def test_a_disk_cannot_be_chosen_until_one_is_picked(make, disks):
    screen = make("DiskScreen")
    screen.enter()
    assert screen.ready() is False
    screen.pick(1)
    assert (screen.ready(), screen.c.disk, chosen(screen)) == (True, OTHER, [False, True])


def test_picking_a_disk_tells_the_window_to_update(make, disks):
    screen = make("DiskScreen")
    screen.enter()
    screen.pick(0)
    assert screen.win.updates == 1


def test_a_chosen_disk_that_is_gone_is_forgotten_when_the_screen_is_shown_again(make, disks):
    screen = make("DiskScreen", disk=OTHER)
    disks.found = [FIRST]
    screen.enter()
    assert (screen.c.disk, screen.ready()) == (None, False)


def test_a_chosen_disk_that_is_still_there_stays_chosen(make, disks):
    screen = make("DiskScreen", disk=FIRST)
    screen.enter()
    assert (screen.c.disk, chosen(screen)) == (FIRST, [True, False])


def test_a_disk_whose_name_now_belongs_to_another_disk_is_forgotten(make, disks):
    screen = make("DiskScreen", disk=FIRST)
    disks.found = [{**FIRST, "identity": "swapped"}]
    screen.enter()
    assert screen.c.disk is None


def test_the_refresh_button_looks_for_disks_again(make, disks):
    screen = make("DiskScreen")
    screen.enter()
    disks.found = [FIRST]
    (_name, action), = screen.actions()
    action()
    assert shown(screen) == [("Samsung, 1 TB", "/dev/nvme0n1")]


def test_the_disk_screen_warns_that_everything_on_the_disk_is_erased(make):
    assert "Everything on it will be erased" in make("DiskScreen").intro


@pytest.mark.parametrize(("found", "choice", "words"), [
    ([], None, "No disk was found. Connect one and click Refresh."),
    ([FIRST], None, "No disk chosen yet."),
    ([FIRST], FIRST, "Chosen: Samsung, 1 TB."),
])
def test_the_disk_status_says_what_has_been_chosen(make, disks, found, choice, words):
    disks.found = found
    screen = make("DiskScreen", disk=choice)
    screen.enter()
    assert screen.status() == words


def test_a_hidden_disk_adds_the_bios_advice_to_the_status(make, disks, installer):
    disks.hidden = True
    screen = make("DiskScreen", disk=FIRST)
    screen.enter()
    assert screen.status() == "Chosen: Samsung, 1 TB. " + installer.fitcheck.RAID_ADVICE


def test_with_no_disk_found_and_one_hidden_the_status_says_a_disk_is_hidden(make, disks, installer):
    disks.found, disks.hidden = [], True
    screen = make("DiskScreen")
    screen.enter()
    assert screen.status() == "A disk is hidden. " + installer.fitcheck.RAID_ADVICE


@pytest.mark.parametrize(("disk", "words"), [
    (FIRST, "Everything on Samsung, 1 TB will be erased."),
    (OTHER, "Everything on Old Disk, 500 GB will be erased, including encrypted data."),
])
def test_the_erase_warning_names_the_disk_and_the_encrypted_data(make, disk, words):
    screen = make("EraseScreen", disk=disk)
    screen.refresh()
    assert screen.warning.told("set_text") == [(words,)]
    assert screen.status() == words


def test_the_erase_screen_has_only_the_red_erase_button_and_it_goes_on(make):
    screen = make("EraseScreen", disk=FIRST)
    (name, action), = screen.actions()
    action()
    assert (name, screen.next_label, screen.danger, screen.win.calls) == (
        "Erase and install", None, "Erase and install", [("go_next",)])
    assert "click Back" in screen.intro


def test_the_disk_is_encrypted_unless_the_person_says_no(make):
    screen = make("EncryptionScreen")
    assert (shown(screen), chosen(screen), screen.wants_password()) == (
        [("Encrypt the disk", "Recommended"), ("Don't encrypt", "")], [True, False], True)
    screen.pick(1)
    assert (screen.c.encrypt, chosen(screen), screen.wants_password()) == (False, [False, True], False)
    screen.pick(0)
    assert screen.c.encrypt is True


def test_encrypting_cannot_go_on_until_the_password_is_typed_twice_alike(make, installer):
    installer.pwquality.results = {PASSWORD: 50, "other": 50}
    screen = make("EncryptionScreen")
    screen.pair.first.set_text(PASSWORD)
    assert (screen.ready(), screen.c.disk_password) == (False, "")
    screen.pair.second.set_text("other")
    assert (screen.ready(), screen.c.disk_password) == (False, "")
    screen.pair.second.set_text(PASSWORD)
    assert (screen.ready(), screen.c.disk_password) == (True, PASSWORD)
    assert screen.win.updates > 0


def test_a_password_that_stops_matching_is_dropped_from_the_choices(make, installer):
    installer.pwquality.results = {PASSWORD: 50}
    screen = make("EncryptionScreen")
    screen.pair.first.set_text(PASSWORD)
    screen.pair.second.set_text(PASSWORD)
    screen.pair.second.set_text(PASSWORD + "x")
    assert screen.c.disk_password == ""


def test_not_encrypting_needs_no_password_and_hides_the_boxes(make):
    screen = make("EncryptionScreen", encrypt=False)
    screen.refresh()
    assert (screen.ready(), screen.pair.told("set_visible")[-1]) == (True, (False,))


def test_choosing_to_encrypt_shows_the_password_boxes_and_focuses_them(make):
    screen = make("EncryptionScreen", encrypt=False)
    screen.pick(0)
    assert (screen.pair.told("set_visible")[-1], screen.pair.first.told("grab_focus")) == ((True,), [()])


def test_the_encryption_status_follows_the_password(make, installer):
    installer.pwquality.results = {PASSWORD: 50}
    screen = make("EncryptionScreen")
    assert screen.status() == "Chosen: encrypt. Type the disk password twice."
    screen.pair.first.set_text(PASSWORD)
    screen.pair.second.set_text(PASSWORD)
    assert screen.status() == "Chosen: encrypt. The password is typed and matches."
    screen.pick(1)
    assert screen.status() == "Chosen: don't encrypt."


def test_root_is_locked_unless_the_person_enables_it(make):
    screen = make("RootScreen")
    assert (shown(screen), screen.ready(), screen.status()) == (
        [("Locked", "Recommended"), ("Enabled, with a password", "")], True, "Chosen: locked.")
    screen.pick(1)
    assert (screen.c.root_enabled, chosen(screen), screen.status()) == (True, [False, True], "Chosen: enabled.")


def test_an_enabled_root_cannot_go_on_without_a_password_that_matches(make, installer):
    installer.pwquality.results = {PASSWORD: 50}
    screen = make("RootScreen", root_enabled=True)
    assert screen.ready() is False
    screen.pair.first.set_text(PASSWORD)
    screen.pair.second.set_text(PASSWORD)
    assert (screen.ready(), screen.c.root_password) == (True, PASSWORD)


def test_locking_root_again_needs_no_password(make):
    screen = make("RootScreen", root_enabled=True)
    screen.pick(0)
    assert (screen.c.root_enabled, screen.ready()) == (False, True)


@pytest.fixture
def account(make, installer, system_names):
    installer.pwquality.results = {PASSWORD: 50}
    return make("UserScreen")


@pytest.mark.parametrize(("typed", "full", "user"), [
    ("Ada Lovelace", "Ada Lovelace", "ada"),
    ("  Ada   Byron  Lovelace ", "Ada Byron Lovelace", "ada"),
    ("Zoë O'Neil", "Zoë O'Neil", "zo"),
    ("9lives Cat", "9lives Cat", ""),
    ("", "", ""),
])
def test_the_user_name_is_made_from_the_first_word_of_the_full_name(account, typed, full, user):
    account.full.set_text(typed)
    assert (account.c.full_name, account.c.username) == (full, user)


def test_a_user_name_typed_by_hand_is_not_overwritten_by_the_full_name(account):
    account.full.set_text("Ada Lovelace")
    account.user.set_text("countess")
    account.full.set_text("Augusta Ada")
    assert (account.c.username, account.c.username_by_hand) == ("countess", True)


def test_a_user_name_made_from_the_full_name_is_not_counted_as_typed_by_hand(account):
    account.full.set_text("Ada")
    assert account.c.username_by_hand is False


@pytest.mark.parametrize(("name", "words"), [
    ("", "The user name is empty."),
    ("Ada", "A user name uses small letters, digits, - and _, and starts with a letter."),
    ("1ada", "A user name uses small letters, digits, - and _, and starts with a letter."),
    ("a" * 33, "A user name uses small letters, digits, - and _, and starts with a letter."),
    ("root", "root is used by the system. Choose another user name."),
    ("ada_l-1", ""),
    ("_ada", ""),
])
def test_a_user_name_must_be_valid_and_not_one_the_system_has(account, name, words):
    account.c.username = name
    assert account.username_problem() == words


@pytest.mark.parametrize(("name", "words"), [
    ("", "The full name is empty."),
    ("Lovelace, Ada", "A full name can't have : or , in it."),
    ("Ada: Lovelace", "A full name can't have : or , in it."),
    ("Ada Lovelace", ""),
])
def test_a_full_name_must_not_be_empty_or_hold_a_colon_or_comma(account, name, words):
    account.c.full_name = name
    assert account.full_name_problem() == words


def test_the_account_cannot_go_on_until_name_user_and_password_are_right(account):
    assert account.ready() is False
    account.full.set_text("Ada Lovelace")
    assert account.ready() is False
    account.pair.first.set_text(PASSWORD)
    account.pair.second.set_text(PASSWORD)
    assert (account.ready(), account.c.user_password) == (True, PASSWORD)
    account.user.set_text("root")
    assert account.ready() is False


def test_the_administrator_line_toggles_with_a_click_and_says_what_a_click_does(account):
    assert chosen(account) == [True]
    assert shown(account)[0][1].endswith("Click to turn it off.")
    account.pick(0)
    assert (account.c.admin, chosen(account)) == (False, [False])
    assert shown(account)[0][1].endswith("Click to turn it on.")


def test_the_account_status_lists_the_name_the_problems_and_the_password(account):
    assert account.status() == ("Full name: not set yet. User name: not set yet. Administrator: yes. "
                                "Type the password twice.")
    account.full.set_text("Ada: L")
    account.user.set_text("Ada")
    assert account.status() == (
        "Full name: Ada: L. User name: Ada. A full name can't have : or , in it. "
        "A user name uses small letters, digits, - and _, and starts with a letter. Administrator: yes. "
        "Type the password twice.")


def test_the_account_status_when_everything_is_right(account):
    account.full.set_text("Ada Lovelace")
    account.pick(0)
    account.pair.first.set_text(PASSWORD)
    account.pair.second.set_text(PASSWORD)
    assert account.status() == ("Full name: Ada Lovelace. User name: ada. Administrator: no. "
                                "The password is typed and matches.")


def test_showing_the_account_screen_puts_the_cursor_in_the_full_name(account):
    account.enter()
    assert account.full.told("grab_focus") == [()]


def test_the_account_boxes_are_titled_in_the_language_now_in_use(account):
    account.relabel()
    assert (account.full.told("set_title"), account.user.told("set_title")) == ([("Full name",)], [("User name",)])


@pytest.fixture
def files(installer, monkeypatch):
    """/etc/passwd and the like as these texts; a name here is a file that exists."""
    found = {}
    monkeypatch.setattr(installer.disk_screens.os.path, "exists", lambda path: path in found)
    monkeypatch.setattr(installer.disk_screens, "open", lambda path: io.StringIO(found[path]), raising=False)
    return found


def test_the_names_the_system_already_has_come_from_the_user_and_group_files(installer, files):
    files["/etc/passwd"] = "root:x:0:0::/root:/bin/bash\nada:x:1000:1000::/home/ada:/bin/bash\nnot a line\n"
    files["/usr/lib/group"] = "wheel:x:10:\n"
    assert installer.disk_screens.system_names() == {"root", "ada", "wheel"}


def test_no_names_are_taken_when_none_of_the_files_exist(installer, files):
    assert installer.disk_screens.system_names() == set()


@pytest.fixture
def name_screen(make):
    """The computer name screen, with the user name and the name typed by hand left as they start."""
    return make("ComputerNameScreen")


def test_the_computer_name_is_suggested_from_the_user_name(make):
    screen = make("ComputerNameScreen", username="ada")
    screen.enter()
    assert (screen.entry.get_text(), screen.c.hostname, screen.c.hostname_by_hand) == (
        "ada-computer", "ada-computer", False)
    assert screen.entry.told("grab_focus") == [()]


def test_the_computer_name_without_a_user_name_is_the_distro_name(name_screen):
    name_screen.enter()
    assert name_screen.c.hostname == "evenkeel-computer"


def test_a_computer_name_typed_by_hand_is_kept_when_the_screen_is_shown_again(make):
    screen = make("ComputerNameScreen", username="ada")
    screen.enter()
    screen.entry.set_text("  Kitchen-PC ")
    screen.c.username = "bob"
    screen.enter()
    assert (screen.c.hostname, screen.c.hostname_by_hand, screen.entry.get_text()) == (
        "kitchen-pc", True, "  Kitchen-PC ")


@pytest.mark.parametrize(("name", "good"), [
    ("a", True), ("my-pc", True), ("pc1", True), ("a" * 63, True),
    ("", False), ("-pc", False), ("pc-", False), ("my pc", False), ("my_pc", False), ("a" * 64, False),
])
def test_a_computer_name_is_letters_digits_and_dashes_not_at_the_ends(name_screen, name, good):
    name_screen.entry.set_text(name)
    assert name_screen.ready() is good


def test_the_computer_name_status_explains_a_bad_name(name_screen):
    name_screen.entry.set_text("-bad")
    assert name_screen.status() == "Computer name: -bad. Use letters, digits and -, not at the start or end."
    name_screen.entry.set_text("good")
    assert name_screen.status() == "Computer name: good."


def test_the_computer_name_box_is_titled_in_the_language_now_in_use(name_screen):
    name_screen.relabel()
    assert name_screen.entry.told("set_title") == [("Computer name",)]


def test_the_experience_must_be_picked_before_going_on(make):
    screen = make("ExperienceScreen")
    assert (screen.ready(), screen.status(), chosen(screen)) == (False, "Pick one.", [False, False])


@pytest.mark.parametrize(("pick", "experience", "layout", "words"), [
    (0, "windows", "windows", "Chosen: Coming from Windows."),
    (1, "linux", "current", "Chosen: I already use Linux."),
])
def test_the_experience_picks_the_matching_desktop_layout(make, pick, experience, layout, words):
    screen = make("ExperienceScreen")
    screen.pick(pick)
    assert (screen.c.experience, screen.c.layout, screen.ready(), screen.status()) == (
        experience, layout, True, words)
    assert chosen(screen)[pick] is True


def test_the_experience_does_not_override_a_layout_chosen_by_hand(make):
    screen = make("ExperienceScreen", layout="current", layout_chosen_by_hand=True)
    screen.pick(0)
    assert (screen.c.experience, screen.c.layout) == ("windows", "current")


def test_each_layout_card_shows_its_picture_and_name(make, installer):
    screen = make("LayoutScreen")
    cards = {key: button.kwargs["child"] for key, button in screen.cards.items()}
    pictures = {key: card.told("append")[0][0].args for key, card in cards.items()}
    assert pictures == {"current": ("/usr/share/evenkeel-os/layout-current.png",),
                        "windows": ("/usr/share/evenkeel-os/layout-windows.png",)}
    screen.relabel()
    assert screen.names["windows"].told("set_label") == [("Windows-style",)]
    assert screen.abouts["current"].told("set_label") == [("A top bar, with the logo menu at the top left",)]


def test_clicking_a_layout_card_chooses_it_for_good_and_marks_it(make):
    screen = make("LayoutScreen")
    (_name, click, extra), = screen.cards["windows"].handlers
    click(screen.cards["windows"], *extra)
    assert (screen.c.layout, screen.c.layout_chosen_by_hand, screen.status(), screen.win.updates) == (
        "windows", True, "Chosen: Windows-style.", 1)
    assert screen.cards["windows"].told("add_css_class") == [("chosen",)]
    assert screen.cards["current"].told("remove_css_class") == [("chosen",)]


def test_the_standard_layout_is_chosen_to_begin_with(make):
    screen = make("LayoutScreen")
    screen.refresh()
    assert screen.cards["current"].told("add_css_class") == [("chosen",)]
    assert screen.status() == "Chosen: Standard."


@pytest.fixture
def review(make, installer, monkeypatch):
    monkeypatch.setattr(installer.i18n, "place", lambda zone: zone.replace("_", " "))
    monkeypatch.setattr(installer.data, "keyboard_name", lambda layout: f"Keyboard {layout}")
    return make("ReviewScreen", disk=FIRST, encrypt=True, root_enabled=False, full_name="Ada Lovelace",
                username="ada", hostname="ada-computer", experience="windows", layout="windows",
                clock_24=True, layouts=["de", "fr"], timezone="Europe/Berlin", time_automatic=True)


def test_the_review_lists_every_choice_made(review):
    assert review.items() == [
        ("Language", "English (United States)", False),
        ("Keyboard", "Keyboard de, Keyboard fr", False),
        ("Keyboard at start", "Keyboard de", False),
        ("Time zone", "Europe/Berlin", False),
        ("Date and time", "Automatic", False),
        ("Clock", "24 hour", False),
        ("Disk", "Samsung, 1 TB, erased", False),
        ("Encryption", "Encrypted", False),
        ("Root", "Locked", False),
        ("Account", "Ada Lovelace (ada), administrator", False),
        ("Computer name", "ada-computer", False),
        ("Experience", "Coming from Windows", False),
        ("Desktop layout", "Windows-style", False),
    ]


def test_the_review_shows_the_other_side_of_each_choice(review, installer):
    review.c.disk, review.c.encrypt, review.c.root_enabled, review.c.admin = None, False, True, False
    review.c.boot_layout, review.c.timezone, review.c.time_automatic, review.c.clock_24 = "fr", None, False, False
    review.c.manual_time = installer.screens.datetime.datetime(2027, 3, 5, 14, 30)
    values = {name: value for name, value, _chosen in review.items()}
    assert values["Disk"] == "Not chosen"
    assert values["Encryption"] == "Not encrypted"
    assert values["Root"] == "Enabled"
    assert values["Account"] == "Ada Lovelace (ada)"
    assert values["Keyboard at start"] == "Keyboard fr"
    assert values["Time zone"] == "Automatic"
    assert values["Date and time"] == "5 March 2027, 14:30"
    assert values["Clock"] == "12 hour"


def test_clicking_a_review_line_goes_to_that_screen(review, installer):
    review.pick(6)
    review.pick(0)
    assert review.win.calls == [("change", installer.disk_screens.DiskScreen),
                                ("change", installer.locale_screens.LanguageScreen)]


def test_the_review_install_button_installs_and_there_is_no_next(review):
    (name, action), = review.actions()
    action()
    assert (name, review.next_label, review.main, review.win.calls) == ("Install", None, "Install", [("install",)])


def test_the_review_status_reads_out_each_line(review):
    assert review.status().startswith("Language: English (United States). Keyboard: Keyboard de, Keyboard fr. ")
    assert review.status().endswith("Desktop layout: Windows-style.")
