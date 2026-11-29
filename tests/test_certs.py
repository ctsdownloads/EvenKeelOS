import datetime
import json
import sys
import types
from unittest import mock

import pytest

import evenkeel_os_ui

# The tests never read a certificate, so the cryptography package the program imports is stood in for.
STAND_INS = {name: types.ModuleType(name) for name in
             ("cryptography", "cryptography.hazmat", "cryptography.hazmat.primitives",
              "cryptography.hazmat.primitives.serialization")}
STAND_INS["cryptography"].x509 = types.ModuleType("cryptography.x509")
STAND_INS["cryptography.hazmat.primitives.serialization"].Encoding = object
with mock.patch.dict(sys.modules, STAND_INS):
    certs = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-certs", "certs")
NOW = datetime.datetime.now(datetime.UTC)


def described(name, ends, file=""):
    return {"name": name, "ends": ends.isoformat(), "fingerprint": name.lower(), "file": file}


EXPIRED = described("Expired", NOW - datetime.timedelta(days=1))
SOON = described("Soon", NOW + datetime.timedelta(days=5))
FINE = described("Fine", NOW + datetime.timedelta(days=400))
REMOVED = described("Gone", NOW + datetime.timedelta(days=400), "gone.pem")


@pytest.fixture
def state(monkeypatch, tmp_path):
    """The folders the check reads and writes, moved into tmp_path."""
    paths = {"KNOWN": tmp_path / "known.json", "ALERTS": tmp_path / "alerts.json",
             "NOTIFIED": tmp_path / "notified.json", "REMOVED_HERE": tmp_path / "removed-here",
             "NOTIFY": str(tmp_path / "notify-send")}
    for name, path in paths.items():
        monkeypatch.setattr(certs, name, path)
    return paths


def trust(monkeypatch, trusted, mine=None, built_in=()):
    monkeypatch.setattr(certs, "trusted_now", lambda: (trusted, mine or {}, set(built_in)))


def test_check_stops_when_the_trusted_list_cannot_be_read(monkeypatch, state, capsys):
    def unreadable():
        raise OSError("no such file")

    monkeypatch.setattr(certs, "trusted_now", unreadable)
    assert certs.check(False) == 1
    assert capsys.readouterr().out == "The trusted certificate list couldn't be read: no such file\n"
    assert not state["ALERTS"].exists()


def test_expiry_alerts_list_expired_and_soon_ones_soonest_first():
    trusted = {d["fingerprint"]: d for d in (FINE, SOON, EXPIRED)}
    alerts = certs.expiry_alerts(trusted, {"soon": SOON}, {"expired", "fine"}, NOW)
    assert [(a["name"], a["kind"], a["added"]) for a in alerts] == [
        ("Expired", "expired", False), ("Soon", "expiring", True)]


def test_expiry_alerts_treat_unlisted_certificates_as_added_only_with_a_built_in_list():
    trusted = {"expired": EXPIRED}
    assert certs.expiry_alerts(trusted, {}, {"other"}, NOW)[0]["added"] is True
    assert certs.expiry_alerts(trusted, {}, set(), NOW)[0]["added"] is False


def test_removed_alerts_cover_added_certificates_that_are_gone(state):
    state["KNOWN"].write_text(json.dumps({"gone": REMOVED, "here": FINE, "quiet": FINE}))
    state["REMOVED_HERE"].write_text("quiet\n")
    alerts, known = certs.removed_alerts({"here": FINE})
    assert alerts == [{**REMOVED, "kind": "removed", "added": True}]
    assert set(known) == {"gone", "here"}


def test_removed_alerts_without_the_removed_here_file(state):
    alerts, known = certs.removed_alerts({"here": FINE})
    assert (alerts, known) == ([], {"here": FINE})


def test_check_saves_the_alerts_and_what_it_knows(monkeypatch, state, capsys):
    trust(monkeypatch, {"expired": EXPIRED, "fine": FINE}, {"fine": FINE}, {"expired"})
    state["KNOWN"].write_text(json.dumps({"gone": REMOVED}))
    assert certs.check(False) == 0
    alerts = json.loads(state["ALERTS"].read_text())
    assert [(a["name"], a["kind"]) for a in alerts] == [("Expired", "expired"), ("Gone", "removed")]
    assert set(json.loads(state["KNOWN"].read_text())) == {"gone", "fine"}
    assert capsys.readouterr().out == "2 trusted certificates, 1 added here; 2 alerts.\n"
    assert not state["NOTIFIED"].exists()


def test_notify_with_no_alerts_forgets_the_last_notification(state):
    certs.notify_when_changed([])
    assert json.loads(state["NOTIFIED"].read_text()) == []


def test_notify_shows_changed_alerts_once(state, commands):
    open(state["NOTIFY"], "w").close()
    commands.answer(state["NOTIFY"])
    alerts = [{"kind": "expired", "fingerprint": "aa"}]
    certs.notify_when_changed(alerts)
    assert json.loads(state["NOTIFIED"].read_text()) == ["expired aa"]
    assert commands.ran[0][:3] == [state["NOTIFY"], "--app-name=Wheelhouse", "--icon=security-high-symbolic"]
    assert commands.ran[0][4] == "1 security certificate expired, expire within 30 days or were removed. " \
        "Open Wheelhouse to see which."
    certs.notify_when_changed(alerts)
    assert len(commands.ran) == 1


def test_notify_that_fails_is_tried_again_next_time(state, commands, capsys):
    open(state["NOTIFY"], "w").close()
    commands.answer(state["NOTIFY"], returncode=1, stderr="no bus\n")
    certs.notify_when_changed([{"kind": "removed", "fingerprint": "bb"}, {"kind": "expired", "fingerprint": "aa"}])
    assert not state["NOTIFIED"].exists()
    assert capsys.readouterr().out == "The notification couldn't be shown: no bus\n"
    assert commands.ran[0][4].startswith("2 security certificates expired")


def test_notify_stays_quiet_without_notify_send(state, commands):
    certs.notify_when_changed([{"kind": "expired", "fingerprint": "aa"}])
    assert commands.ran == []
    assert not state["NOTIFIED"].exists()


def test_check_with_notify_goes_through_the_notification(monkeypatch, state):
    trust(monkeypatch, {})
    assert certs.check(True) == 0
    assert json.loads(state["NOTIFIED"].read_text()) == []
