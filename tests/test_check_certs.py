import json
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

import evenkeel_os_ui
from build_check_fakes import dies

# The build check makes real certificates; these tests never do, so the cryptography package it imports is stood in for.
ENCODING = types.SimpleNamespace(PEM="PEM", DER="DER")
PRIMITIVES = types.ModuleType("cryptography.hazmat.primitives")
PRIMITIVES.hashes = types.ModuleType("cryptography.hazmat.primitives.hashes")
STAND_INS = {
    "cryptography": types.ModuleType("cryptography"), "cryptography.x509": types.ModuleType("cryptography.x509"),
    "cryptography.hazmat": types.ModuleType("cryptography.hazmat"), "cryptography.hazmat.primitives": PRIMITIVES,
    "cryptography.hazmat.primitives.hashes": PRIMITIVES.hashes,
    "cryptography.hazmat.primitives.asymmetric": types.ModuleType("cryptography.hazmat.primitives.asymmetric"),
    "cryptography.hazmat.primitives.serialization": types.ModuleType("cryptography.hazmat.primitives.serialization"),
}
STAND_INS["cryptography"].x509 = STAND_INS["cryptography.x509"]
STAND_INS["cryptography.hazmat.primitives.asymmetric"].ec = types.ModuleType("ec")
STAND_INS["cryptography.hazmat.primitives.serialization"].Encoding = ENCODING
with mock.patch.dict(sys.modules, STAND_INS):
    check = evenkeel_os_ui.load_program("build_files/check-certs.py", "check_certs")

FAILED = "ERROR: certificate alerts: "
MINE_EXPIRED, MINE_REMOVED, FINE_NAME = "Mine expired", "Mine removed", "Built-in fine"
FIRST = sorted(check.ALERTS_AT_START)
WITH_REMOVED = FIRST + [check.REMOVED_ALERT]
TWO_ALERTS = 2
ALERT_CHECKS = 4
OWN_ALERTS = 7


class FakeCertificate:
    """A certificate that is only a name; it writes itself as its name and the kind of file asked for."""

    def __init__(self, name, _days_left=0):
        self.name = name

    def public_bytes(self, encoding):
        return f"{self.name}:{encoding}\n".encode()


check.make, check.Encoding = FakeCertificate, ENCODING


def alert_list(kinds):
    return [{"name": name, "kind": kind, "added": added, "fingerprint": f"fp-{name}", "ends": "2030-01-01T00:00:00"}
            for name, kind, added in kinds]


class FakeCerts:
    """Stands in for evenkeel-os-certs: each check() writes the next listed alerts; what it was asked is noted."""

    def __init__(self, folder, after_each_check=(), refused=("../../x", "a" * 64 + "\n"),
                 trusted=None):
        self.ALERTS, self.NOTIFIED = folder / "alerts.json", folder / "notified.json"
        self.ADDED = folder / "anchors"
        self.ADDED.mkdir()
        (self.ADDED / "gone.pem").touch()
        self.after_each_check, self.refused = list(after_each_check), refused
        self.trusted_answers = trusted or {"fp-Mine expired": 0, "fp-Mine removed": 1}
        self.checks, self.seen_ids, self.mains, self.trusted_asked = [], [], [], []
        self.seen = self.seen_ids.append

    def check(self, notify):
        self.checks.append(notify)
        self.ALERTS.write_text(json.dumps(alert_list(self.after_each_check.pop(0))))

    def main(self, argv):
        self.mains.append(argv)
        return check.BAD_ARGUMENTS if argv[2] in self.refused else 0

    def trusted(self, fingerprint):
        self.trusted_asked.append(fingerprint)
        return self.trusted_answers[fingerprint]


def test_the_helper_is_given_its_files_in_the_folder(tmp_path):
    program = types.SimpleNamespace()
    check.use_folder(program, tmp_path)
    files = {name: getattr(program, name) for name in ("TRUSTED", "BUILT_IN", "ADDED", "STATE", "ALERTS", "KNOWN",
                                                       "NOTIFIED")}
    state = tmp_path / "state"
    assert files == {"TRUSTED": tmp_path / "trusted.pem", "BUILT_IN": tmp_path / "built-in.pem",
                     "ADDED": tmp_path / "anchors", "STATE": state, "ALERTS": state / "a.json",
                     "KNOWN": state / "k.json", "NOTIFIED": state / "n.json"}
    assert program.ADDED.is_dir()


def test_certificates_are_written_as_built_in_trusted_and_added_files(tmp_path):
    program = types.SimpleNamespace()
    check.use_folder(program, tmp_path)
    fine = check.write_certificates(program)
    built_in = ["Built-in fine", "Built-in expired", "Built-in soon"]
    assert fine.name == FINE_NAME
    assert program.BUILT_IN.read_bytes() == "".join(f"{name}:PEM\n" for name in built_in).encode()
    assert program.TRUSTED.read_bytes() == "".join(
        f"{name}:PEM\n" for name in [*built_in, MINE_EXPIRED, "Mine fine"]).encode()
    assert (program.ADDED / "old.pem").read_bytes() == f"{MINE_EXPIRED}:PEM\n".encode()
    assert (program.ADDED / "ok.cer").read_bytes() == b"Mine fine:DER\n"
    assert (program.ADDED / "gone.pem").read_bytes() == f"{MINE_REMOVED}:PEM\n".encode()
    assert (program.ADDED / "link.pem").readlink() == Path("/etc/shadow")


def test_alerts_that_come_and_go_as_they_should_pass(tmp_path):
    program = FakeCerts(tmp_path, [FIRST, WITH_REMOVED, WITH_REMOVED, FIRST])
    check.check_alerts(program)
    assert program.checks == [False] * ALERT_CHECKS
    assert not (program.ADDED / "gone.pem").exists()
    assert program.seen_ids == ["fp-Mine removed"]


@pytest.mark.parametrize(("after_each_check", "message"), [
    ([FIRST[:-1]], f"alerts {FIRST[:-1]}, not {FIRST}"),
    ([FIRST, FIRST], f"a removed certificate isn't called out: {FIRST}"),
    ([FIRST, WITH_REMOVED, FIRST], "a removed certificate's alert goes away by itself before it's read"),
    ([FIRST, WITH_REMOVED, WITH_REMOVED, WITH_REMOVED], "a removed certificate's alert stays after it was read"),
], ids=["wrong alerts", "removed not called out", "removed goes by itself", "removed stays"])
def test_alerts_that_are_wrong_fail_the_check_with_what_was_wrong(tmp_path, after_each_check, message):
    program = FakeCerts(tmp_path, after_each_check)
    assert dies(check.check_alerts, program) == f"{FAILED}{message}"


def test_bad_fingerprints_are_refused_and_an_added_certificate_is_trusted(tmp_path):
    program = FakeCerts(tmp_path, [FIRST])
    program.check(False)
    check.check_fingerprints(program)
    assert [argv[1:] for argv in program.mains] == [["seen", "../../x"], ["trusted", "a" * 64 + "\n"]]
    assert program.trusted_asked == ["fp-Mine expired"]


@pytest.mark.parametrize("not_refused", ["../../x", "a" * 64 + "\n"])
def test_a_bad_fingerprint_that_is_not_refused_fails_the_check(tmp_path, not_refused):
    program = FakeCerts(tmp_path, [FIRST], refused=[bad for bad in ("../../x", "a" * 64 + "\n") if bad != not_refused])
    program.check(False)
    assert dies(check.check_fingerprints, program) == f"{FAILED}a bad fingerprint isn't refused"


def test_an_added_certificate_that_is_not_trusted_fails_the_check(tmp_path):
    program = FakeCerts(tmp_path, [FIRST], trusted={"fp-Mine expired": 1})
    program.check(False)
    assert dies(check.check_fingerprints, program) == f"{FAILED}an added certificate isn't reported as trusted"


@pytest.mark.parametrize("in_file", [None, 1])
def test_a_file_of_two_certificates_not_counted_as_two_fails_the_check(tmp_path, in_file):
    program = FakeCerts(tmp_path, [[]])
    program.check = lambda notify: program.ALERTS.write_text(json.dumps(
        [{"name": "Two A", "in_file": in_file}] if in_file else []))
    assert dies(check.check_two_certificate_file, program) == (
        f"{FAILED}a file with two certificates isn't counted as two")
    assert (program.ADDED / "two.pem").read_bytes() == b"Two A:PEM\nTwo B:PEM\n"


def test_a_file_of_two_certificates_counted_as_two_passes(tmp_path):
    program = FakeCerts(tmp_path)
    program.check = lambda notify: program.ALERTS.write_text(
        json.dumps([{"name": "Two A", "in_file": check.CERTS_IN_TWO_CERT_FILE}]))
    check.check_two_certificate_file(program)


def removed_alert_program(tmp_path, removed_answer):
    program = FakeCerts(tmp_path, [WITH_REMOVED], trusted={"fp-Mine removed": removed_answer})
    program.TRUSTED = tmp_path / "trusted.pem"
    (program.ADDED / "old.pem").touch()
    return program


def test_a_removed_certificate_that_is_no_longer_trusted_passes(tmp_path):
    program = removed_alert_program(tmp_path, 1)
    check.check_removed_not_trusted(program, FakeCertificate(FINE_NAME))
    assert not (program.ADDED / "old.pem").exists()
    assert program.seen_ids == ["fp-Mine removed"]
    assert program.trusted_asked == ["fp-Mine removed"]
    assert program.TRUSTED.read_bytes() == b"Built-in fine:PEM\n"


def test_a_removed_certificate_that_is_still_trusted_fails_the_check(tmp_path):
    program = removed_alert_program(tmp_path, 0)
    assert dies(check.check_removed_not_trusted, program, FakeCertificate(FINE_NAME)) == (
        f"{FAILED}a removed certificate is still reported as trusted")


def notifying_program(tmp_path, remembers):
    """A program with an old remembered notification; check(True) remembers a new one when remembers says so."""
    program = FakeCerts(tmp_path)
    program.NOTIFIED.write_text("{}")

    def check_with_notification(notify):
        exit_code = int(Path(program.NOTIFY).read_text().rsplit("exit ", 1)[1])
        if remembers(exit_code):
            program.NOTIFIED.write_text("{}")
    program.check = check_with_notification
    return program


def test_a_notification_is_remembered_only_when_it_was_shown(tmp_path):
    program = notifying_program(tmp_path, lambda exit_code: exit_code == 0)
    check.check_notifications(program, tmp_path)
    assert (tmp_path / "notify1").read_text() == "#!/bin/sh\nexit 1\n"
    assert (tmp_path / "notify0").read_text() == "#!/bin/sh\nexit 0\n"
    assert (tmp_path / "notify0").stat().st_mode & 0o111


@pytest.mark.parametrize(("remembers", "message"), [
    (lambda exit_code: True, "a notification that exits 1 is marked as shown"),
    (lambda exit_code: False, "a notification that exits 0 is not marked as shown"),
], ids=["always remembered", "never remembered"])
def test_a_notification_remembered_wrongly_fails_the_check(tmp_path, remembers, message):
    program = notifying_program(tmp_path, remembers)
    assert dies(check.check_notifications, program, tmp_path) == f"{FAILED}{message}"


def own_list_program(read):
    program = types.SimpleNamespace(certs=lambda _pem: read, check=lambda notify: program.ALERTS.write_text(json.dumps(
        alert_list([("Old one", "expired", False), ("Late one", "expiring", True)]))))
    return program


def test_the_images_own_list_is_read_and_each_alert_is_warned_about(monkeypatch, capsys, tmp_path):
    real = tmp_path / "bundle.pem"
    real.write_bytes(b"certificates")
    program = own_list_program(["one certificate"])
    monkeypatch.setattr(check, "load_program", lambda path, name: program)
    assert check.check_own_list(real) == TWO_ALERTS
    assert capsys.readouterr().out.splitlines() == [
        "WARNING: this image trusts a certificate that expired: Old one (2030-01-01)",
        "WARNING: this image trusts a certificate that expiring: Late one (2030-01-01)"]
    assert real == program.BUILT_IN


def test_an_images_own_list_with_no_certificates_fails_the_check(monkeypatch, tmp_path):
    real = tmp_path / "bundle.pem"
    real.write_bytes(b"nothing")
    monkeypatch.setattr(check, "load_program", lambda path, name: own_list_program([]))
    assert dies(check.check_own_list, real) == f"{FAILED}no certificates read from {real}"


def test_the_checks_run_in_order_and_the_summary_counts_the_images_own_alerts(monkeypatch, capsys, tmp_path):
    steps = []
    program = types.SimpleNamespace(TRUSTED=tmp_path / "real-bundle.pem")
    monkeypatch.setattr(check, "load_program", lambda path, name: program)
    monkeypatch.setattr(check, "use_folder", lambda m, d: steps.append(("folder", m is program, d.is_dir())))
    monkeypatch.setattr(check, "write_certificates", lambda m: steps.append("write") or "the fine one")
    for name in ("check_alerts", "check_fingerprints", "check_two_certificate_file"):
        monkeypatch.setattr(check, name, lambda m, name=name: steps.append((name, m is program)))
    monkeypatch.setattr(check, "check_removed_not_trusted", lambda m, fine: steps.append(("removed", fine)))
    monkeypatch.setattr(check, "check_notifications", lambda m, d: steps.append(("notifications", d.is_dir())))
    monkeypatch.setattr(check, "check_own_list", lambda real: steps.append(("own", real)) or OWN_ALERTS)
    check.main()
    assert steps == [("folder", True, True), "write", ("check_alerts", True), ("check_fingerprints", True),
                     ("check_two_certificate_file", True), ("removed", "the fine one"), ("notifications", True),
                     ("own", tmp_path / "real-bundle.pem")]
    assert capsys.readouterr().out.endswith(f"this image's own list has {OWN_ALERTS} today\n")
