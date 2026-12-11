import sys

import evenkeel_os_guide as guide
import pytest

TOOLS = "/usr/bin/evenkeel-os-tools"
TWO_TOOLS = 2


@pytest.fixture
def listed(panel):
    """The tabs and tools list, as the window loaded them."""
    return sys.modules["evenkeel_os_window_tools"]


def tool(listed, action, title="Odd tool"):
    return listed.Tool("home", "Group", title, "About it", "icon-name", action)


def test_a_tool_has_no_command_or_keywords_unless_given(listed):
    row = tool(listed, [TOOLS, "setup"])
    assert (row.page, row.group, row.title, row.about, row.icon, row.action) == (
        "home", "Group", "Odd tool", "About it", "icon-name", [TOOLS, "setup"])
    assert (row.command, row.keywords, row.key, row.look) == ("", "", "", "")


def test_a_tool_scores_two_for_a_word_in_its_title_and_one_in_its_about_command_or_keywords(listed):
    row = listed.Tool("p", "Hidden group", "Free space", "Remove things", "i", ["x"], "evenkeel-os-tools free-space",
                      "clean")
    assert [row.score([word]) for word in ("free", "things", "evenkeel-os-tools", "clean")] == [2, 1, 1, 1]
    assert [row.score(words) for words in (["free", "clean"], ["free", "nothing"], ["hidden"])] == [3, 2, 0]


def test_two_tools_with_the_same_words_are_still_two_tools(listed):
    assert tool(listed, ["x"]) != tool(listed, ["x"])
    assert len({tool(listed, ["x"]), tool(listed, ["x"])}) == TWO_TOOLS


def test_every_tools_page_is_a_part_of_exactly_one_tab(listed):
    parts = [part for _key, _name, _icon, parts in listed.TABS for part in parts]
    assert len(parts) == len(set(parts))
    assert {t.page for t in listed.tool_list()} <= set(parts)
    assert listed.TAB_OF == {"home": "home", "apps": "apps", "updates": "updates", "disk": "updates",
                             "safety": "updates", "network": "network", "sharing": "sharing", "look": "look",
                             "help": "help"}


def test_the_tab_names_are_translated_as_tab_names(listed, monkeypatch):
    asked = []
    monkeypatch.setattr(listed, "pgettext", lambda context, text: asked.append(context) or text.upper())
    assert listed.page_names() == {"home": "HOME", "apps": "APPS", "updates": "UPDATES AND DISK",
                                   "network": "NETWORK SAFETY", "sharing": "SHARED FOLDERS",
                                   "look": "LOOK AND FEEL", "help": "HELP"}
    assert set(asked) == {"Wheelhouse tab"}


def test_text_for_the_screen_is_translated_and_nothing_stays_nothing(listed, monkeypatch):
    monkeypatch.setattr(listed, "_", str.upper)
    assert (listed.tr("Free space"), listed.tr("")) == ("FREE SPACE", "")


def test_a_guide_page_answers_as_the_guides_and_a_tool_as_itself(listed):
    assert listed.answer_title(tool(listed, "guide-welcome", "Welcome")) == "Guide: Welcome"
    assert listed.answer_title(tool(listed, "guide", "EvenKeelOS guide")) == "EvenKeelOS guide"
    assert listed.answer_title(tool(listed, [TOOLS, "setup"], "Setup checklist")) == "Setup checklist"


def test_the_webcam_tool_is_found_by_the_words_people_search_with(listed):
    (found,) = [t for t in listed.tool_list() if t.action == "webcam"]
    assert found.score(["webcam", "brave"])


def test_every_guide_topic_has_a_small_card_on_help(listed):
    topics = [t for t in listed.tool_list() if isinstance(t.action, str) and t.action.startswith("guide-")]
    assert [(t.action, t.page, t.look) for t in topics] == [(f"guide-{key}", "help", "small")
                                                            for key, *_rest in guide.TOPICS]
