import json

import pytest
from evenkeel_os_packages import after_restart, boxes, installed, launchers, login_apps, printers, targets, vpn, windows
from package_fakes import move_files, stub, watch


class Login:
    """What the first login after a restart finds and does: every call is noted."""

    def __init__(self):
        self.calls, self.versions, self.staged = [], {}, False
        self.vpn_on, self.services_on, self.opened = True, True, 0

    def turn_on(self, entry):
        self.calls.append(("vpn", entry["package"]))
        return self.vpn_on

    def turn_on_services(self, entry):
        self.calls.append(("services", entry["package"]))
        return self.services_on

    def open_printers(self):
        self.opened += 1


@pytest.fixture
def login(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    state = Login()
    stub(monkeypatch, after_restart, boxes_missing_helpers=[], where_line="Find it in Show Apps.")
    stub(monkeypatch, installed, host_version=lambda package: state.versions.get(package, ""))
    stub(monkeypatch, vpn, turn_on=state.turn_on, turn_on_services=state.turn_on_services)
    stub(monkeypatch, targets, staged_system=lambda: state.staged)
    stub(monkeypatch, printers, open_printers=state.open_printers)
    stub(monkeypatch, launchers, launchers_to_fix=[])
    stub(monkeypatch, login_apps, fix_app_login_files=lambda: state.calls.append(("login files",)))
    state.screen = watch(monkeypatch, after_restart)
    return state


def keep(*entries):
    after_restart.PENDING.write_text(json.dumps(list(entries)))


def kept():
    return json.loads(after_restart.PENDING.read_text()) if after_restart.PENDING.exists() else []


def test_nothing_pending_gives_no_messages_and_leaves_no_file(login):
    assert after_restart.after_restart() == 0
    assert not login.screen.said
    assert not after_restart.PENDING.exists()


def test_boxes_made_before_the_helpers_existed_get_them_quietly(login, monkeypatch):
    stub(monkeypatch, after_restart, boxes_missing_helpers=["rpm", "deb"])
    stub(monkeypatch, boxes,
         ensure_helpers=lambda kind, runner: login.calls.append(("helpers", kind, runner is windows.run_steps_quietly)))
    after_restart.after_restart()
    assert login.calls == [("helpers", "rpm", True), ("helpers", "deb", True), ("login files",)]


def test_launchers_made_by_an_older_version_are_fixed(login, monkeypatch):
    stub(monkeypatch, launchers, launchers_to_fix=[("a.desktop", "box-a"), ("b.desktop", "box-b")],
         fix_launcher=lambda f, box: login.calls.append(("launcher", f, box)))
    after_restart.after_restart()
    assert login.calls == [("launcher", "a.desktop", "box-a"), ("launcher", "b.desktop", "box-b"), ("login files",)]


def test_a_package_that_is_there_is_reported_ready_once(login):
    login.versions["foo"] = "1.0"
    keep({"title": "Foo", "package": "foo"})
    assert after_restart.after_restart() == 0
    assert login.screen.notified == ["Foo is ready."]
    assert login.screen.texts() == ["Foo is ready. Find it in Show Apps."]
    assert kept() == []


@pytest.mark.parametrize(("recorded", "found", "reported"), [
    (None, "2.0", True), ("", "2.0", True), ("2.0", "2.0", True), ("1.0", "2.0", False)])
def test_a_package_counts_as_there_when_no_version_was_recorded_or_it_matches(login, recorded, found, reported):
    login.versions["foo"] = found
    keep({"title": "Foo", "package": "foo", **({"version": recorded} if recorded is not None else {})})
    after_restart.after_restart()
    assert login.screen.notified == (["Foo is ready."] if reported else ["Foo did not get installed."])


def test_a_ready_printer_driver_offers_to_open_printers(login):
    login.versions["drv"] = "1"
    login.screen.answers = ["ok"]
    keep({"title": "Driver", "package": "drv", "printer": True})
    after_restart.after_restart()
    assert login.screen.notified == ["The printer driver Driver is ready."]
    question = login.screen.asked[0]
    assert question[0] == ("The printer driver Driver is ready.\n\n"
                                "Open Printers: choose Add Printer, then your printer.")
    assert (question[1], question[2]) == ("Open Printers", "Later")
    assert login.opened == 1
    assert not login.screen.said
    assert kept() == []


def test_a_ready_printer_driver_leaves_printers_closed_when_the_person_says_later(login):
    login.versions["drv"] = "1"
    login.screen.answers = ["cancel"]
    keep({"title": "Driver", "package": "drv", "printer": True})
    after_restart.after_restart()
    assert login.opened == 0
    assert kept() == []


@pytest.mark.parametrize(("turned_on", "entries_left"), [(True, 0), (False, 1)])
def test_a_vpn_is_turned_on_and_asked_again_next_login_when_that_does_not_work(login, turned_on, entries_left):
    login.versions["vpn-pkg"], login.vpn_on = "1", turned_on
    entry = {"title": "VPN", "package": "vpn-pkg", "vpn": "mullvad", "services": True, "printer": True}
    keep(entry)
    after_restart.after_restart()
    assert login.calls == [("login files",), ("vpn", "vpn-pkg")]
    assert kept() == [entry] * entries_left
    assert not login.screen.said
    assert not login.screen.notified


@pytest.mark.parametrize(("turned_on", "entries_left"), [(True, 0), (False, 1)])
def test_package_services_are_turned_on_before_it_is_reported_ready(login, turned_on, entries_left):
    login.versions["foo"], login.services_on = "1", turned_on
    keep({"title": "Foo", "package": "foo", "services": True})
    after_restart.after_restart()
    assert ("services", "foo") in login.calls
    assert len(kept()) == entries_left
    assert login.screen.notified == (["Foo is ready."] if turned_on else [])


def test_a_package_not_there_yet_is_kept_while_the_new_system_is_still_to_start(login):
    login.staged = True
    entry = {"title": "Foo", "package": "foo"}
    keep(entry)
    after_restart.after_restart()
    assert kept() == [entry]
    assert not login.screen.said


@pytest.mark.parametrize(("extra", "again"), [
    ({}, "Open the file again to install it."),
    ({"vpn": "mullvad"}, "Pick it again in Get a VPN."),
])
def test_a_package_that_never_arrived_is_reported_with_how_to_try_again(login, extra, again):
    keep({"title": "Foo", "package": "foo", **extra})
    after_restart.after_restart()
    assert login.screen.notified == ["Foo did not get installed."]
    older = "Foo did not get installed. The computer may have started an older version of the system."
    assert login.screen.said == [("warning", f"{older} {again}", None)]
    assert kept() == []


def test_a_package_of_another_version_than_the_one_recorded_counts_as_not_arrived(login):
    login.versions["foo"] = "1.0"
    keep({"title": "Foo", "package": "foo", "version": "2.0"})
    after_restart.after_restart()
    assert login.screen.notified == ["Foo did not get installed."]


def test_each_entry_is_handled_by_itself_and_only_the_unfinished_are_kept(login):
    login.versions.update({"a": "1", "c": "1"})
    login.vpn_on = False
    first = {"title": "A", "package": "a", "vpn": "v"}
    second = {"title": "B", "package": "b"}
    third = {"title": "C", "package": "c"}
    login.staged = True
    keep(first, second, third)
    after_restart.after_restart()
    assert kept() == [first, second]
    assert login.screen.notified == ["C is ready."]
