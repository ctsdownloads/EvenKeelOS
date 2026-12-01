#!/usr/bin/python3
"""Packs Webcam Control into a signed .crx file and its update file, which Brave and Chrome install from /etc."""
import datetime
import gettext
import hashlib
import io
import json
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "webcam-control"
PUBLIC_KEY = Path(__file__).resolve().parent / "webcam-control-public.pem"
PO = Path(__file__).resolve().parent.parent / "po"
ENGLISH = "_locales/en/messages.json"
# Chrome writes a language's script as a second part, where gettext uses @
CHROME_NAMES = {"sr@latin": "sr_Latn"}
# where the browsers' sandboxes see the main system's /etc; the copy job puts the files there at every start
SITE = "file:///run/host/etc/evenkeel-os/webcam-control"
CRX = "webcam-control.crx"
UPDATE = "update.xml"
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
LOW_SEVEN_BITS = 0x7F
MORE_FOLLOWS = 0x80


def openssl(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, capture_output=True, check=True).stdout


def extension_id(public_der):
    """Chrome's id: the first 32 hex digits of the key's sha256, written with the letters a to p."""
    return hashlib.sha256(public_der).hexdigest()[:32].translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))


def version(commit_time):
    """Year.MonthDay.HourMinute.Second of the commit, in UTC: always higher for a later commit, as Chrome needs."""
    when = datetime.datetime.fromtimestamp(commit_time, datetime.UTC)
    return f"{when.year}.{when.month * 100 + when.day}.{when.hour * 100 + when.minute}.{when.second}"


def varint(number):
    out = bytearray()
    while number > LOW_SEVEN_BITS:
        out.append(number & LOW_SEVEN_BITS | MORE_FOLLOWS)
        number >>= 7
    out.append(number)
    return bytes(out)


def field(number, payload):
    """One length-delimited protobuf field, the only kind a .crx header uses."""
    return varint(number << 3 | 2) + varint(len(payload)) + payload


def as_json(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def languages():
    """{_locales/<language>/messages.json: its file}, made from each language's po/ file and the English one."""
    english = json.loads((SOURCE / ENGLISH).read_text(encoding="utf-8"))
    files = {}
    for lang in (PO / "LINGUAS").read_text(encoding="utf-8").split():
        compiled = subprocess.run(["msgfmt", "-o", "-", str(PO / f"{lang}.po")], capture_output=True, check=True).stdout
        words = gettext.GNUTranslations(io.BytesIO(compiled))
        messages = {key: {**entry, "message": words.gettext(entry["message"])} for key, entry in english.items()}
        files[f"_locales/{CHROME_NAMES.get(lang, lang)}/messages.json"] = as_json(messages)
    return files


def archive(ext_version):
    """The extension as a zip with fixed dates and order, the manifest given this version, and every language."""
    files = {path.relative_to(SOURCE).as_posix(): path.read_bytes() for path in SOURCE.rglob("*") if path.is_file()}
    files["manifest.json"] = as_json({**json.loads(files["manifest.json"]), "version": ext_version})
    files.update(languages())
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zipped:
        for name in sorted(files):
            zipped.writestr(zipfile.ZipInfo(name, ZIP_TIME), files[name], zipfile.ZIP_DEFLATED)
    return out.getvalue()


def crx(key, zipped, public_der):
    """A CRX3 file: Chrome's header, signed with the key over the header data and the zip, then the zip."""
    signed_data = field(1, hashlib.sha256(public_der).digest()[:16])
    message = b"CRX3 SignedData\x00" + struct.pack("<I", len(signed_data)) + signed_data + zipped
    signature = openssl("dgst", "-sha256", "-sign", str(key), data=message)
    header = field(2, field(1, public_der) + field(2, signature)) + field(10000, signed_data)
    return b"Cr24" + struct.pack("<II", 3, len(header)) + header + zipped


def update_file(ext_id, ext_version):
    return (f"<?xml version='1.0' encoding='UTF-8'?>\n"
            f"<gupdate xmlns='http://www.google.com/update2/response' protocol='2.0'>\n"
            f"  <app appid='{ext_id}'>\n"
            f"    <updatecheck codebase='{SITE}/{CRX}' version='{ext_version}' />\n"
            f"  </app>\n</gupdate>\n")


def pack(out, key, commit_time):
    """Writes the .crx and update.xml to out; returns the extension id."""
    public_der = openssl("pkey", "-in", str(key), "-pubout", "-outform", "DER")
    ext_id, ext_version = extension_id(public_der), version(commit_time)
    out.mkdir(parents=True, exist_ok=True)
    (out / CRX).write_bytes(crx(key, archive(ext_version), public_der))
    (out / UPDATE).write_text(update_file(ext_id, ext_version), encoding="utf-8")
    return ext_id


def main(args):
    """pack-webcam-control.py OUT [KEY]: with no key (a pull request GitHub gives no secrets), a throwaway one."""
    out = Path(args[0])
    commit_time = int(subprocess.run(["git", "log", "-1", "--format=%ct"], capture_output=True, text=True,
                                     check=True).stdout)
    if len(args) > 1:
        expected = extension_id(openssl("pkey", "-pubin", "-in", str(PUBLIC_KEY), "-outform", "DER"))
        ext_id = pack(out, Path(args[1]), commit_time)
        if ext_id != expected:
            print(f"ERROR: the signing key makes id {ext_id}, not {expected} from {PUBLIC_KEY.name}", file=sys.stderr)
            return 1
        print(f"Webcam Control {version(commit_time)} packed and signed as {ext_id}")
        return 0
    with tempfile.TemporaryDirectory() as scratch:
        key = Path(scratch, "throwaway.pem")
        openssl("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(key))
        print(f"Webcam Control packed with a throwaway key, as {pack(out, key, commit_time)}; not for publishing")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
