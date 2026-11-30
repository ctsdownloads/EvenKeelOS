#!/usr/bin/python3 -I
"""Build check: certificate alerts catch expired, soon-expiring and removed certificates, and nothing else."""
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding

sys.path.insert(0, "/usr/lib/evenkeel-os")
from evenkeel_os_ui import load_program  # noqa: E402

HELPER = Path(sys.argv[1] if len(sys.argv) > 1 else "/usr/libexec/evenkeel-os-certs")
BAD_ARGUMENTS = 2
CERTS_IN_TWO_CERT_FILE = 2
ALERTS_AT_START = {("Built-in expired", "expired", False), ("Built-in soon", "expiring", False),
                   ("Mine expired", "expired", True)}
REMOVED_ALERT = ("Mine removed", "removed", True)


def die(msg):
    sys.exit(f"ERROR: certificate alerts: {msg}")


def make(name, days_left):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.UTC)
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=400))
            .not_valid_after(now + datetime.timedelta(days=days_left)).sign(key, hashes.SHA256()))


def kinds(m):
    return {(a["name"], a["kind"], a["added"]) for a in json.loads(m.ALERTS.read_text())}


def read_removed(m):
    """The removed certificate's alert, marked as read; its fingerprint."""
    gone = next(a["fingerprint"] for a in json.loads(m.ALERTS.read_text()) if a["kind"] == "removed")
    m.seen(gone)
    return gone


def use_folder(m, d):
    """Moves every file the helper reads and writes into the folder d."""
    m.TRUSTED, m.BUILT_IN, m.ADDED, m.STATE = d / "trusted.pem", d / "built-in.pem", d / "anchors", d / "state"
    m.ALERTS, m.KNOWN, m.NOTIFIED = m.STATE / "a.json", m.STATE / "k.json", m.STATE / "n.json"
    m.ADDED.mkdir()


def write_certificates(m):
    """Writes the built-in and the added certificates; and the built-in one that is fine is returned."""
    fine, old, soon = make("Built-in fine", 900), make("Built-in expired", -3), make("Built-in soon", 10)
    mine_old, mine_ok, mine_gone = make("Mine expired", -1), make("Mine fine", 500), make("Mine removed", 500)
    builtin = [fine, old, soon]
    m.BUILT_IN.write_bytes(b"".join(c.public_bytes(Encoding.PEM) for c in builtin))
    m.TRUSTED.write_bytes(b"".join(c.public_bytes(Encoding.PEM) for c in builtin + [mine_old, mine_ok]))
    (m.ADDED / "old.pem").write_bytes(mine_old.public_bytes(Encoding.PEM))
    (m.ADDED / "ok.cer").write_bytes(mine_ok.public_bytes(Encoding.DER))
    (m.ADDED / "gone.pem").write_bytes(mine_gone.public_bytes(Encoding.PEM))
    os.symlink("/etc/shadow", m.ADDED / "link.pem")
    return fine


def check_alerts(m):
    """Expired, soon-expiring and removed certificates are called out; a read alert goes away."""
    m.check(False)
    if kinds(m) != ALERTS_AT_START:
        die(f"alerts {sorted(kinds(m))}, not {sorted(ALERTS_AT_START)}")
    (m.ADDED / "gone.pem").unlink()
    m.check(False)
    if kinds(m) != ALERTS_AT_START | {REMOVED_ALERT}:
        die(f"a removed certificate isn't called out: {sorted(kinds(m))}")
    m.check(False)
    if REMOVED_ALERT not in kinds(m):
        die("a removed certificate's alert goes away by itself before it's read")
    read_removed(m)
    m.check(False)
    if kinds(m) != ALERTS_AT_START:
        die("a removed certificate's alert stays after it was read")


def check_fingerprints(m):
    """A bad fingerprint is refused; an added certificate is reported as trusted."""
    if (m.main(["", "seen", "../../x"]) != BAD_ARGUMENTS
            or m.main(["", "trusted", "a" * 64 + "\n"]) != BAD_ARGUMENTS):
        die("a bad fingerprint isn't refused")
    fp = {a["name"]: a["fingerprint"] for a in json.loads(m.ALERTS.read_text())}
    if m.trusted(fp["Mine expired"]) != 0:
        die("an added certificate isn't reported as trusted")


def check_two_certificate_file(m):
    """A file holding two certificates is counted, so removing it isn't offered for one of them."""
    two = make("Two A", -1).public_bytes(Encoding.PEM) + make("Two B", 300).public_bytes(Encoding.PEM)
    (m.ADDED / "two.pem").write_bytes(two)
    m.check(False)
    both = [a for a in json.loads(m.ALERTS.read_text()) if a["name"] == "Two A"]
    if not both or both[0].get("in_file") != CERTS_IN_TWO_CERT_FILE:
        die("a file with two certificates isn't counted as two")


def check_removed_not_trusted(m, fine):
    """A removed certificate is no longer reported as trusted once only the fine one is left."""
    (m.ADDED / "old.pem").unlink()
    m.check(False)
    gone = read_removed(m)
    m.TRUSTED.write_bytes(fine.public_bytes(Encoding.PEM))
    if m.trusted(gone) != 1:
        die("a removed certificate is still reported as trusted")


def check_notifications(m, d):
    """A notification that isn't shown is tried again at the next check."""
    for rc, want_saved in ((1, False), (0, True)):
        fake = d / f"notify{rc}"
        fake.write_text(f"#!/bin/sh\nexit {rc}\n")
        fake.chmod(0o755)
        m.NOTIFY = str(fake)
        m.NOTIFIED.unlink(missing_ok=True)
        m.check(True)
        if m.NOTIFIED.exists() != want_saved:
            die(f"a notification that exits {rc} is {'not ' if want_saved else ''}marked as shown")


def check_own_list(real):
    """Reads this image's own certificate list, warns about each alert in it, and returns how many alerts."""
    m = load_program(HELPER, "certs")
    with tempfile.TemporaryDirectory() as d:
        m.STATE = Path(d)
        m.ALERTS, m.KNOWN, m.NOTIFIED = m.STATE / "a.json", m.STATE / "k.json", m.STATE / "n.json"
        m.BUILT_IN = real
        m.check(False)
        alerts = json.loads(m.ALERTS.read_text())
        if not m.certs(real.read_bytes()):
            die(f"no certificates read from {real}")
        # Not a build failure: Fedora's list is Fedora's; people with this version see the alert, as they should.
        for a in alerts:
            print(f"WARNING: this image trusts a certificate that {a['kind']}: {a['name']} ({a['ends'][:10]})")
    return len(alerts)


def main():
    m = load_program(HELPER, "certs")
    real = m.TRUSTED
    with tempfile.TemporaryDirectory() as work_dir:
        d = Path(work_dir)
        use_folder(m, d)
        fine = write_certificates(m)
        check_alerts(m)
        check_fingerprints(m)
        check_two_certificate_file(m)
        check_removed_not_trusted(m, fine)
        check_notifications(m, d)
    own = check_own_list(real)
    print(f"Certificate alerts: expired and soon-expiring (built-in and added) and removed ones are called out, links "
          f"aren't followed, a read alert goes away; this image's own list has {own} today")


if __name__ == "__main__":
    main()
