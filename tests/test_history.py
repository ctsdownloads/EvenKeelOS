"""What updated's lists put together and in words."""
import json
import os
import time

import evenkeel_os_history as history
import pytest


def an_update(how="uupd", when=1000, apps=(), **more):
    return {"time": when, "how": how, "apps": list(apps), **more}


def save(computer, name, entries):
    path = computer / history.FOLDER.lstrip("/") / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"entries": entries}))


NEW = int(time.time()) - 1000
FIRMWARE = {"Devices": [
    {"Name": "Years ago", "Version": "1", "Modified": 1500, "UpdateState": 2, "Releases": [{"Version": "2"}]},
    {"Name": "System Firmware", "Version": "3.03", "Modified": NEW, "UpdateState": 2,
     "Releases": [{"Version": "3.05"}]},
    {"Name": "Half a record", "UpdateState": 2},
    {"Name": "Failed", "Version": "1", "Modified": NEW, "UpdateState": 3, "Releases": [{"Version": "2"}]}]}


def test_one_runs_shared_and_own_apps_are_one_update_newest_first(computer, commands):
    commands.answer("fwupdmgr", returncode=2)
    save(computer, history.SHARED, [an_update(when=1, apps=[["store", "A", "1", "2"]]),
                                    an_update(when=2, system={"started": 5})])
    save(computer, history.own_list(os.getuid()), [an_update(when=1, apps=[["brew", "jq", "1", "2"]])])
    first, second = history.updates()
    assert first["system"] == {"started": 5} and first["waiting"] is False
    assert second["apps"] == [["store", "A", "1", "2"], ["brew", "jq", "1", "2"]]


def test_only_the_newest_version_can_be_waiting(computer, commands):
    commands.answer("fwupdmgr", returncode=2)
    save(computer, history.SHARED, [an_update(when=1, system={}), an_update(when=2, system={})])
    assert [r["waiting"] for r in history.updates()] == [True, False]
    save(computer, history.SHARED, [an_update(system={"taken_out": True})])
    assert [r["waiting"] for r in history.updates()] == [False]


@pytest.mark.parametrize("text", [None, "{", "[]"])
def test_a_missing_or_broken_list_is_empty(computer, commands, text):
    commands.answer("fwupdmgr", returncode=2)
    if text:
        save(computer, history.SHARED, [])
        (computer / history.FOLDER.lstrip("/") / history.SHARED).write_text(text)
    assert history.updates() == []


def test_firmware_updates_that_worked_come_from_the_firmware_updater(computer, commands):
    commands.answer("fwupdmgr", "get-history", "--json", stdout=json.dumps(FIRMWARE))
    (update,) = history.updates()
    assert (update["how"], update["time"]) == ("firmware", NEW)
    assert history.state_line(update, None) == "System Firmware: 3.03 to 3.05"
    assert history.parts(update) == [("Firmware", ["System Firmware: 3.03 to 3.05"])]


@pytest.mark.parametrize("out", ["", "[]", '{"Error": {}}', '{"Devices": [{"UpdateState": 2}]}'])
def test_no_firmware_history_is_no_updates(commands, out):
    commands.answer("fwupdmgr", stdout=out)
    assert history.firmware() == []


def test_work_nobody_sees_has_no_title():
    assert history.change_title("2026-12-28\tA page (#163)") == ("2026-12-28", "A page")
    assert history.change_title("2026-12-28\tBuild: split (#1)") == ("2026-12-28", "")


def test_headings_say_what_and_when():
    assert history.heading(an_update("undo", when=0), "%S") == "Went back to the version before, 00"
    assert history.heading(an_update("something new", when=0), "%S") == "System Update, 00"


@pytest.mark.parametrize(("update", "said"), [
    (an_update(system={"titles": ["a"], "packages": [1, 2]}, apps=[1]),
     "1 change to EvenKeelOS, 2 system packages, 1 app"),
    (an_update(system={"titles": [], "packages": None}), ""),
    (an_update(system={"titles": [], "packages": []}), "A newer build of the system with the same programs"),
    (an_update(apps=[1, 2]), "2 apps")])
def test_counts(update, said):
    assert history.counts(update) == said


@pytest.mark.parametrize(("update", "said"), [
    (an_update("between"), "Made since the last check, by you or by an app like Bazaar."), (an_update(), ""),
    (an_update(system={}, waiting=True), "The new system version starts at the next restart."),
    (an_update("undo", system={"started": 7}, waiting=False), ""),
    (an_update(system={"taken_out": True}, waiting=False), "This system version was taken out before it was used."),
    (an_update(system={}, waiting=False), "A newer system version replaced it before it was used."),
    (an_update(system={"started": 7}, waiting=False), "This system version first started on <7>.")])
def test_whether_a_version_is_used_yet(update, said):
    assert history.state_line(update, "<{}>".format) == said


@pytest.mark.parametrize(("change", "said"), [
    (("a", None, "1"), "a: added"), (("a", "1", None), "a: removed"),
    (("a", "1.2-3.fc45", "1.3-1.fc45"), "a: 1.2 to 1.3"),
    (("a", "1.2-3.fc45", "1.2-4.fc45"), "a: 1.2-3.fc45 to 1.2-4.fc45"), (("a", "1", "1"), "a: updated"),
    (("a", "", ""), "a: updated"), (("a", "", "2"), "a: updated")])
def test_change_lines(change, said):
    assert history.package_line(*change) == said


def test_versions_that_are_dates_stay_whole():
    assert history.change_line("a", "2024-12-01", "2025-01-03") == "a: 2024-12-01 to 2025-01-03"
    assert history.package_line("a", "1-1, 2-1", "1-1, 3-1") == "a: 1-1, 2-1 to 1-1, 3-1"


def test_an_updates_parts_in_order_without_the_empty_ones():
    update = an_update(system={"titles": ["One"], "packages": [["nano", "1-1", "2-1"]]},
                 apps=[["boxes", "Brave", "1-1", "2-1"], ["store", "A", None, "1"], ["brew", "jq", "1", "2"]])
    assert history.parts(update, str.upper) == [
        ("EvenKeelOS changes", ["ONE"]), ("System packages", ["nano: 1 to 2"]), ("Apps", ["A: added"]),
        ("Homebrew", ["jq: 1 to 2"]), ("Apps in boxes", ["Brave: 1 to 2"])]
    assert history.parts(an_update("undo", system={"titles": ["One"]})) == [("EvenKeelOS changes taken out", ["One"])]


def test_a_change_with_no_translation_stays_english(computer):
    words = history.change_words({"osname": "default", "checksum": "abc", "serial": 0})
    assert words("A new page") == "A new page"
