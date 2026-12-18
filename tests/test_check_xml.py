import runpy
import sys

import pytest
from shell_stand_ins import BUILD_FILES

CHECK = str(BUILD_FILES / "check-xml.py")


def checked(monkeypatch, capsys, *paths):
    monkeypatch.setattr(sys, "argv", [CHECK, *map(str, paths)])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(CHECK, run_name="__main__")
    return stopped.value.code, capsys.readouterr().out


def test_well_formed_files_pass(tmp_path, monkeypatch, capsys):
    for name in ("a.policy", "b.policy"):
        (tmp_path / name).write_text("<policyconfig><action id='x'/></policyconfig>")
    assert checked(monkeypatch, capsys, tmp_path / "a.policy", tmp_path / "b.policy") == (
        0, "XML: all 2 files are well formed\n")


def test_a_file_that_is_not_well_formed_stops_the_build_and_is_named(tmp_path, monkeypatch, capsys):
    (tmp_path / "good.policy").write_text("<policyconfig/>")
    (tmp_path / "bad.policy").write_text("<policyconfig><action></policyconfig>")
    code, said = checked(monkeypatch, capsys, tmp_path / "good.policy", tmp_path / "bad.policy")
    assert code.startswith(f"ERROR: {tmp_path / 'bad.policy'} is not valid XML: mismatched tag")
    assert said == ""


def test_our_own_policies_are_well_formed(monkeypatch, capsys):
    policies = sorted(BUILD_FILES.glob("io.github.ctsdownloads.evenkeel-os.*.policy"))
    assert checked(monkeypatch, capsys, *policies) == (0, f"XML: all {len(policies)} files are well formed\n")
