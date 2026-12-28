import sys
import types

import pytest

RUN = {"time": 1_798_000_000, "how": "uupd", "apps": [["store", "A", "1", "2"]]}
OLDER = {"time": 1_797_000_000, "how": "uupd-manual", "apps": [["store", "B & C", "1", "2"]]}


@pytest.fixture
def page_module(panel, monkeypatch, commands):
    """The What updated page's module, as the window loaded it, on a 12-hour clock."""
    module = sys.modules["evenkeel_os_history_page"]
    commands.answer("gsettings", "get", "org.gnome.desktop.interface", "clock-format", stdout="'24h'\n")
    monkeypatch.setattr(module.GLib, "idle_add", lambda call, *args: call(*args), raising=False)
    return module


@pytest.fixture
def page(page_module):
    return page_module.HistoryPage()


def test_updates_show_by_day_with_the_newest_opened(page, page_module):
    page.show([RUN, {**RUN, "time": RUN["time"] - 60}, OLDER])
    days = [[row for (row,) in group.told("add")] for group in page.groups]
    assert [len(rows) for rows in days] == [2, 1]
    assert [row.told("set_expanded") for rows in days for row in rows] == [[(True,)], [(False,)], [(False,)]]
    assert days[0][0].kwargs["title"].startswith("Automatic update, ")
    assert days[0][0].kwargs["subtitle"] == "1 app"


def test_an_updates_lists_are_made_once_when_it_opens(page):
    page.show([OLDER])
    ((row,),) = page.groups[0].told("add")
    (signal, handler, extra), = row.handlers
    assert signal == "notify::expanded" and row.told("add_row") == []
    handler(row, None, *extra)
    handler(row, None, *extra)
    ((part,),) = row.told("add_row")
    assert (part.kwargs["title"], part.kwargs["subtitle"]) == ("Apps", "B & C: 1 to 2")
    assert part.kwargs["use_markup"] is False


def test_reading_the_same_updates_again_leaves_the_page_alone(page):
    page.show([RUN])
    before = page.groups
    page.show([dict(RUN)])
    assert page.groups is before


def test_with_no_updates_yet_it_says_so(page):
    page.show([])
    assert page.empty.told("set_title") == [("Nothing to show yet",)]
    assert page.empty.told("set_subtitle") == [("The next update is listed here.",)]


@pytest.fixture
def reads(page, page_module, monkeypatch):
    """What the page read and showed; a reading ends when its thread, kept in reads.threads, is run."""
    kept = types.SimpleNamespace(threads=[], shown=[], lists=[["first"], ["second"], ["third"]])
    monkeypatch.setattr(page_module.threading, "Thread", lambda target, daemon: types.SimpleNamespace(
        start=lambda: kept.threads.append(target) if daemon else None))
    monkeypatch.setattr(page_module.history, "updates", lambda: kept.lists.pop(0))
    monkeypatch.setattr(page_module.health, "deployments", list)
    monkeypatch.setattr(page, "show", lambda found, _translate: kept.shown.append(found))
    return kept


def test_it_reads_when_it_opens_and_when_an_update_adds_to_it(page, reads, monkeypatch):
    ((signal, handler, _extra),) = page.box.handlers
    assert signal == "map"
    handler(page.box)
    reads.threads.pop()()
    for on_screen, count in ((False, 1), (True, 2)):
        monkeypatch.setattr(page.box, "get_mapped", lambda on=on_screen: on, raising=False)
        page.on_change()
        for thread in reads.threads:
            thread()
        assert len(reads.shown) == count


def test_a_change_while_it_reads_is_read_after_it(page, reads):
    for _change in range(3):
        page.read()
    assert len(reads.threads) == 1
    reads.threads.pop()()
    reads.threads.pop()()
    assert reads.shown == [["first"], ["second"]] and reads.threads == []


def test_a_waiting_version_brings_the_words_for_its_changes(page_module, monkeypatch):
    monkeypatch.setattr(page_module.history, "change_words", lambda d: d["checksum"])
    monkeypatch.setattr(page_module.health, "deployments", lambda: [{"booted": True, "checksum": "old"}])
    assert page_module.change_translations() is page_module._
    monkeypatch.setattr(page_module.health, "deployments", lambda: [{"staged": True, "checksum": "new"}])
    assert page_module.change_translations() == "new"


def test_the_old_groups_go_before_the_new_ones_show(page_module):
    page = page_module.HistoryPage()
    (old,) = page.groups
    page.show_groups(["new"])
    assert page.box.told("remove") == [(old,)] and page.box.told("append")[-1] == ("new",)
