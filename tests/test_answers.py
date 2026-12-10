import importlib
import sys

import pytest
from panel_fakes import install_toolkit


@pytest.fixture
def answers(monkeypatch):
    install_toolkit(monkeypatch)
    monkeypatch.delitem(sys.modules, "evenkeel_os_answers", raising=False)
    return importlib.import_module("evenkeel_os_answers")


def test_small_words_and_punctuation_are_left_out_of_what_was_typed(answers):
    assert answers.typed_words("Something broke after an update!") == ["broke", "update"]
    assert answers.typed_words("Why won't my “Wi-Fi” work?") == ["wi-fi", "work"]
    assert answers.typed_words("  ...  ") == []


@pytest.mark.parametrize(("typed", "word", "alike"), [
    ("update", "updates", True), ("broken", "broke", True), ("disk", "disk", True),
    ("up", "update", False), ("full", "fill", False), ("app", "apps", False)])
def test_a_word_four_letters_or_longer_matches_words_it_starts(answers, typed, word, alike):
    assert answers.alike(typed, word) is alike


def test_a_word_in_the_title_scores_two_and_one_only_in_the_rest_scores_one(answers):
    scores = [answers.score(words, "Undo the last update", "rollback broke broken")
              for words in (["update", "broke"], ["broke"], ["printer"])]
    assert scores == [3, 1, 0]


def test_the_best_answers_come_first_and_weak_ones_are_left_out(answers):
    found = [(1, "weak"), (6, "best"), (0, "none"), (2, "third"), (4, "second")]
    assert answers.best(found) == ["best", "second", "third"]
    assert answers.best([(n, str(n)) for n in range(1, 10)]) == ["9", "8", "7", "6", "5", "4"]
    assert answers.best([(0, "none")]) == []


def test_the_answer_screen_marks_the_best_match_and_enter_opens_it(answers):
    opened = []
    screen = answers.Answers()
    screen.show([("a", "First", "Line", lambda: opened.append("first")), ("b", "Second", "", lambda: None)])
    assert screen.heading.told("set_label") == [("Here's what can help",)]
    assert screen.footer.told("set_label") == [("Not it? Try other words, or pick a tab above.",)]
    first, second = [args[0] for args in screen.list.told("append")]
    assert "ek-picked" in first.kwargs["css_classes"]
    assert "ek-picked" not in second.kwargs["css_classes"]
    screen.open_first()
    assert opened == ["first"]


def test_with_nothing_found_the_screen_says_so_and_enter_does_nothing(answers):
    screen = answers.Answers()
    screen.show([])
    assert screen.heading.told("set_label") == [("Nothing matches those words",)]
    assert screen.footer.told("set_label") == [("Try other words, or pick a tab above.",)]
    screen.open_first()
    assert screen.first is None


def test_an_answer_card_has_an_open_button_named_for_its_answer(answers):
    opened = []
    card = answers.card("icon", "Free up disk space", "Remove things", lambda: opened.append(1), kicker="BEST MATCH")
    words, button = [args[0] for args in card.told("append")][1:]
    labels = [args[0].kwargs["label"] for args in words.told("append")]
    assert labels == ["BEST MATCH", "Free up disk space", "Remove things"]
    assert button.kwargs["label"] == "Open"
    assert button.told("update_property")[0][1] == ["Open Free up disk space"]
    ((_signal, clicked),) = button.told("connect")
    clicked()
    assert opened == [1]


def test_new_words_replace_the_answers_shown_before(answers):
    screen = answers.Answers()
    screen.show([("a", "First", "", lambda: None)])
    (shown_before,) = screen.cards
    screen.show([])
    assert screen.list.told("remove") == [(shown_before,)]
    assert screen.cards == []


def test_words_written_without_spaces_match_two_letters_at_a_time(answers):
    assert answers.typed_words("磁盘满了") == ["磁盘", "盘满", "满了"]
    assert answers.typed_words("磁") == ["磁"]
    assert [answers.alike(piece, "释放磁盘空间") for piece in ("磁盘", "满了")] == [True, False]
    assert [answers.score(answers.typed_words("磁盘满了"), "释放磁盘空间", ""),
            answers.score(answers.typed_words("满了"), "释放磁盘空间", "")] == [2, 0]


def test_answers_with_the_same_name_are_one_the_best_scoring(answers):
    found = [(1, ("Undo", "home")), (3, ("Undo", "updates")), (2, ("Free", "home")), (2, ("Free", "disk"))]
    assert answers.best(found, lambda a: a[0]) == [("Undo", "updates"), ("Free", "home")]
