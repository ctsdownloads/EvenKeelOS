import hashlib
import io
import json
import runpy
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import evenkeel_os_ui

REAL, REAL_POPEN = subprocess.run, subprocess.Popen  # taken before any test: conftest replaces both
COMMIT_TIME = 1764590400  # 2025-12-01 12:00 UTC
SHIPPED_ID = "khikbgmfilohijbdfaiekgkfifhalmip"
LENGTH_DELIMITED = 2
CRX_FORMAT = 3


def read_varint(data, at):
    value, shift = 0, 0
    while True:
        byte = data[at]
        value |= (byte & 0x7F) << shift
        at += 1
        if not byte & 0x80:
            return value, at
        shift += 7


def fields(data):
    """{field number: [payloads]} of a protobuf message made only of length-delimited fields."""
    found, at = {}, 0
    while at < len(data):
        tag, at = read_varint(data, at)
        size, at = read_varint(data, at)
        assert tag & 7 == LENGTH_DELIMITED
        found.setdefault(tag >> 3, []).append(data[at:at + size])
        at += size
    return found


@pytest.fixture
def packer(monkeypatch, tmp_path):
    """The packer with real openssl, a fixed commit time, and a key whose public half is the expected one."""
    def real_but_git(cmd, *args, **kwargs):
        if cmd[:2] == ["git", "log"]:
            return subprocess.CompletedProcess(cmd, 0, f"{COMMIT_TIME}\n", "")
        return REAL(cmd, *args, **kwargs)
    monkeypatch.setattr(subprocess, "run", real_but_git)
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)
    module = evenkeel_os_ui.load_program("build_files/pack-webcam-control.py", "pack_webcam_control")
    key, public = tmp_path / "key.pem", tmp_path / "public.pem"
    REAL(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", key], check=True)
    REAL(["openssl", "pkey", "-in", key, "-pubout", "-out", public], check=True)
    monkeypatch.setattr(module, "PUBLIC_KEY", public)
    return module, key, public


def test_the_crx_is_chromes_format_signed_by_the_key_with_its_id(packer, tmp_path):
    module, key, public = packer
    assert module.main([str(tmp_path / "out"), str(key)]) == 0
    data = (tmp_path / "out" / "webcam-control.crx").read_bytes()
    assert data[:4] == b"Cr24"
    file_version, header_size = struct.unpack("<II", data[4:12])
    header, archive = fields(data[12:12 + header_size]), data[12 + header_size:]
    assert file_version == CRX_FORMAT
    (proof,), (signed_data,) = header[2], header[10000]
    proof = fields(proof)
    der = REAL(["openssl", "pkey", "-pubin", "-in", public, "-outform", "DER"], capture_output=True, check=True).stdout
    assert proof[1] == [der]
    assert fields(signed_data)[1] == [hashlib.sha256(der).digest()[:16]]
    (tmp_path / "signature").write_bytes(proof[2][0])
    message = b"CRX3 SignedData\x00" + struct.pack("<I", len(signed_data)) + signed_data + archive
    checked = REAL(["openssl", "dgst", "-sha256", "-verify", public, "-signature", tmp_path / "signature"],
                   input=message, capture_output=True, check=False)
    assert checked.returncode == 0, checked.stdout


def test_the_archive_holds_every_extension_file_with_the_commit_time_as_version(packer, tmp_path):
    module, key, _ = packer
    module.main([str(tmp_path / "out"), str(key)])
    data = (tmp_path / "out" / "webcam-control.crx").read_bytes()
    archive = data[12 + struct.unpack("<I", data[8:12])[0]:]
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        names = set(zipped.namelist())
        manifest = json.loads(zipped.read("manifest.json"))
    shipped = {p.relative_to(module.SOURCE).as_posix() for p in module.SOURCE.rglob("*") if p.is_file()}
    languages = (module.PO / "LINGUAS").read_text(encoding="utf-8").split()
    made = {f"_locales/{module.CHROME_NAMES.get(lang, lang)}/messages.json" for lang in languages}
    assert names == shipped | made
    assert manifest["version"] == "2025.1201.1200.0"


def test_each_language_gets_its_translation_from_po_with_the_english_files_blanks(packer, tmp_path):
    module, key, _ = packer
    module.main([str(tmp_path / "out"), str(key)])
    data = (tmp_path / "out" / "webcam-control.crx").read_bytes()
    with zipfile.ZipFile(io.BytesIO(data[12 + struct.unpack("<I", data[8:12])[0]:])) as zipped:
        german = json.loads(zipped.read("_locales/de/messages.json"))
        serbian_latin = json.loads(zipped.read("_locales/sr_Latn/messages.json"))
    english = json.loads((module.SOURCE / module.ENGLISH).read_text(encoding="utf-8"))
    assert german.keys() == english.keys() == serbian_latin.keys()
    assert german["brightness"]["message"] != english["brightness"]["message"]
    assert german["resetSetting"]["placeholders"] == english["resetSetting"]["placeholders"]
    assert "$SETTING$" in german["resetSetting"]["message"]


def test_the_update_file_points_at_the_crx_where_the_browsers_see_etc(packer, tmp_path):
    module, key, _ = packer
    module.main([str(tmp_path / "out"), str(key)])
    update = (tmp_path / "out" / "update.xml").read_text(encoding="utf-8")
    ext_id = module.pack(tmp_path / "again", key, COMMIT_TIME)
    assert f"<app appid='{ext_id}'>" in update
    assert ("<updatecheck codebase='file:///run/host/etc/evenkeel-os/webcam-control/webcam-control.crx' "
            "version='2025.1201.1200.0' />") in update
    manifest = json.loads((module.SOURCE / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["update_url"] == f"{module.SITE}/update.xml"


def test_a_key_that_doesnt_match_the_shipped_public_key_stops_the_pack(packer, tmp_path, capsys, monkeypatch):
    module, key, _ = packer
    monkeypatch.setattr(module, "PUBLIC_KEY", Path(module.__file__).with_name("webcam-control-public.pem"))
    assert module.main([str(tmp_path / "out"), str(key)]) == 1
    assert f"not {SHIPPED_ID} from webcam-control-public.pem" in capsys.readouterr().err


def test_with_no_key_a_throwaway_key_packs_it_and_says_its_not_for_publishing(packer, tmp_path, capsys):
    module, _, _ = packer
    assert module.main([str(tmp_path / "out")]) == 0
    assert capsys.readouterr().out.endswith("; not for publishing\n")
    assert (tmp_path / "out" / "webcam-control.crx").read_bytes()[:4] == b"Cr24"


def test_the_shipped_public_key_is_the_id_the_browser_policy_names(packer):
    module, _, _ = packer
    der = REAL(["openssl", "pkey", "-pubin", "-in", Path(module.__file__).with_name("webcam-control-public.pem"),
                "-outform", "DER"], capture_output=True, check=True).stdout
    assert module.extension_id(der) == SHIPPED_ID


@pytest.mark.parametrize(("when", "expected"), [(COMMIT_TIME, "2025.1201.1200.0"),
                                                (COMMIT_TIME + 1, "2025.1201.1200.1"),
                                                (1767225599, "2025.1231.2359.59"), (1767225600, "2026.101.0.0")])
def test_later_commits_always_make_a_higher_version(packer, when, expected):
    assert packer[0].version(when) == expected


def test_run_as_a_program_it_packs_into_the_folder_given(packer, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pack-webcam-control.py", str(tmp_path / "out")])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(packer[0].__file__, run_name="__main__")
    assert stopped.value.code == 0
    assert (tmp_path / "out" / "update.xml").exists()
