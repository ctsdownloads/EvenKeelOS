"""The installer's shared widgets: scrolling to a row, and the helpers the screens use."""
import pytest
from installer_fakes import Adjustment, Row

TOP, TALL, PAGE, WAS, STAYS = 900, 50, 300, 55, 77


@pytest.fixture
def picks(installer):
    """A list that notes each pick, scrolled to the top."""
    taken = []
    chosen = installer.widgets.ChoiceList(taken.append)
    chosen.adjustment = Adjustment(0, PAGE)
    chosen.get_vadjustment = lambda: chosen.adjustment
    chosen.taken = taken
    return chosen


def row_titles(shown):
    return [row.kwargs["title"] for row, _mark in shown.rows]


def test_clicking_a_line_picks_it_and_says_which(picks):
    (_name, handler, _extra), = picks.box.handlers
    handler(picks.box, Row(index=2))
    assert (picks.picked, picks.taken) == (2, [2])


def test_lines_show_their_title_and_subtitle_with_markup_escaped(picks):
    picks.show_lines_at_chosen([("Fish & Chips", "<b>one</b>", False), ("Plain", "", False)])
    assert row_titles(picks) == ["Fish &amp; Chips", "Plain"]
    assert [row.told("set_subtitle") for row, _mark in picks.rows] == [[("&lt;b&gt;one&lt;/b&gt;",)], [("",)]]


def test_the_chosen_line_gets_a_mark_and_the_chosen_style(picks):
    picks.show_lines_at_chosen([("A", "", False), ("B", "", True)])
    (first, first_mark), (second, second_mark) = picks.rows
    assert (first_mark.told("set_visible"), second_mark.told("set_visible")) == ([(False,)], [(True,)])
    assert (first.told("remove_css_class"), first.told("add_css_class")) == ([("chosen",)], [])
    assert (second.told("add_css_class"), second.told("remove_css_class")) == ([("chosen",)], [])


def test_the_same_titles_are_updated_in_place_and_new_titles_start_over(picks):
    picks.show_lines_at_chosen([("A", "x", False), ("B", "y", False)])
    kept = picks.rows[:]
    picks.show_lines_at_chosen([("A", "x2", True), ("B", "y2", False)])
    assert picks.rows == kept
    assert kept[0][0].told("set_subtitle")[-1] == ("x2",)
    picks.show_lines_at_chosen([("C", "", False)])
    assert picks.box.told("remove_all") == [(), ()]
    assert row_titles(picks) == ["C"]


def test_a_new_list_scrolls_to_the_first_chosen_line(picks, installer):
    picks.show_lines_at_chosen([("A", "", False), ("B", "", True), ("C", "", True)])
    (scroll, args), = installer.scheduled
    assert (scroll, args) == (picks._scroll_to, (picks.rows[1][0],))


def test_a_list_with_nothing_chosen_does_not_scroll(picks, installer):
    picks.show_lines_at_chosen([("A", "", False)])
    assert installer.scheduled == []


def test_a_list_that_stays_put_remembers_where_it_was_and_what_was_picked(picks, installer):
    picks.adjustment.value = 120
    picks.select(1)
    picks.show_lines_in_place([("A", "", False), ("B", "", True)])
    assert installer.scheduled == [(picks._keep, (120, 1))]
    assert picks.picked is None


def test_scrolling_to_a_line_puts_it_a_third_of_a_page_from_the_top(picks):
    picks.box.get_row_at_index = lambda _i: None
    assert picks._scroll_to(Row(bounds=(TOP, TALL))) is False
    assert picks.adjustment.value == TOP - PAGE / 3


def test_scrolling_never_goes_above_the_start(picks):
    picks._scroll_to(Row(bounds=(10, TALL)))
    assert picks.adjustment.value == 0


def test_scrolling_does_nothing_when_the_line_has_no_place(picks):
    picks.adjustment.value = STAYS
    picks._scroll_to(Row(bounds=None))
    assert picks.adjustment.value == STAYS


@pytest.mark.parametrize(("bounds", "ends_at"), [
    ((100, TALL), 40),                   # on screen: stays where it was
    ((TOP, TALL), TOP - PAGE / 3),       # off screen: scrolled into view
    (None, 40),                          # no place known: stays
])
def test_keeping_the_place_scrolls_only_to_a_pick_that_is_off_screen(picks, bounds, ends_at):
    picks.box.get_row_at_index = lambda _i: Row(bounds=bounds)
    assert picks._keep(40, 3) is False
    assert picks.adjustment.value == ends_at


def test_keeping_the_place_with_nothing_picked_only_goes_back_to_where_it_was(picks):
    picks._keep(WAS, None)
    assert picks.adjustment.value == WAS


@pytest.fixture
def pair(installer):
    changes = []
    made = installer.widgets.PasswordPair("Disk password", lambda: changes.append("changed"))
    made.changes = changes
    return made


def note(shown):
    return shown.note.told("set_text")[-1][0]


def type_both(shown, first, second):
    shown.first.set_text(first)
    shown.second.set_text(second)


def test_a_new_pair_asks_for_the_password_twice_and_is_not_ready(pair):
    assert note(pair) == "Type it, then type it again below."
    assert pair.first.told("set_title") == [("Disk password",)]
    assert pair.second.told("set_title") == [("Disk password, again",)]
    assert pair.meter.told("set_value") == [(0,)]
    assert pair.ready() is False


def test_an_empty_pair_is_never_ready_even_though_both_match(pair):
    assert pair.ready() is False
    type_both(pair, "", "")
    assert pair.ready() is False


def test_typing_tells_the_screen_each_time(pair, installer):
    installer.pwquality.results = {"a": 0}
    pair.first.set_text("a")
    pair.second.set_text("a")
    assert pair.changes == ["changed", "changed"]


def test_two_different_passwords_say_they_do_not_match(pair, installer):
    installer.pwquality.results = {"secret": 50}
    type_both(pair, "secret", "secrex")
    assert note(pair) == "The two don't match yet."
    assert pair.ready() is False


def test_matching_passwords_are_ready_and_give_the_text(pair, installer):
    installer.pwquality.results = {"secret": 50}
    type_both(pair, "secret", "secret")
    assert (pair.ready(), pair.text()) == (True, "secret")


def test_the_first_box_alone_shows_the_strength_while_the_second_is_empty(pair, installer):
    installer.pwquality.results = {"secret": 50}
    pair.first.set_text("secret")
    assert note(pair) == "Strength: Good."


@pytest.mark.parametrize(("score", "level", "word"), [
    (0, 1, "Weak"), (25, 2, "Fair"), (50, 3, "Good"), (75, 4, "Strong"), (100, 4, "Strong"),
])
def test_the_strength_follows_the_score_and_stops_at_strong(pair, score, level, word, installer):
    installer.pwquality.results = {"pw": score}
    pair.first.set_text("pw")
    assert pair.meter.told("set_value")[-1] == (level,)
    assert note(pair) == f"Strength: {word}."


def test_a_refused_password_is_too_weak_and_says_why(pair, installer):
    installer.pwquality.results = {"abc": installer.pwquality.PWQError(-1, "The password is too short")}
    pair.first.set_text("abc")
    assert pair.meter.told("set_value")[-1] == (0,)
    assert note(pair) == "Strength: Too weak. The password is too short."


def test_a_refusal_without_a_reason_is_just_too_weak(pair, installer):
    installer.pwquality.results = {"abc": installer.pwquality.PWQError("bad")}
    pair.first.set_text("abc")
    assert note(pair) == "Strength: Too weak."


def test_clearing_the_first_box_goes_back_to_the_first_instruction(pair, installer):
    installer.pwquality.results = {"secret": 50}
    pair.first.set_text("secret")
    pair.first.set_text("")
    assert note(pair) == "Type it, then type it again below."
    assert pair.meter.told("set_value")[-1] == (0,)


def test_focus_goes_to_the_first_box(pair):
    pair.focus()
    assert pair.first.told("grab_focus") == [()]


def test_changing_the_language_retitles_the_boxes(pair, installer):
    words = {"Disk password": "Mot de passe", "{password}, again": "{password}, encore"}
    installer.i18n.IN_USE.words.gettext = words.get
    pair.refresh()
    assert pair.first.told("set_title")[-1] == ("Mot de passe",)
    assert pair.second.told("set_title")[-1] == ("Mot de passe, encore",)
