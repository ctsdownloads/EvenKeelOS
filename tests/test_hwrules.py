import os

import pytest

import evenkeel_os_ui

hwrules = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-hwrules", "hwrules")
MAKER = 'ATTRS{idVendor}=="1234"'


@pytest.fixture
def rules(monkeypatch, tmp_path):
    """The udev rules folder, moved into tmp_path."""
    folder = tmp_path / "rules.d"
    folder.mkdir()
    monkeypatch.setattr(hwrules, "RULES", folder)
    return folder


@pytest.mark.parametrize("text", [
    f'SUBSYSTEM=="usb", {MAKER}, MODE="0660"',
    f'SUBSYSTEM=="usb", {MAKER}, ENV{{PAD}}="1"\nENV{{PAD}}=="1", MODE="0660"',
    f'SUBSYSTEM!="usb", GOTO="end"\n{MAKER}, KERNEL=="hidraw*", MODE="0660"\nLABEL="end"',
    '# MODE="0666" in a comment\n\nSUBSYSTEM=="sound", MODE="0660"',
    'SUBSYSTEM=="usb", ENV{ID_MODEL}="x"',
])
def test_rules_that_stay_with_allowed_devices_pass(text):
    assert not hwrules.grants_storage(text)


@pytest.mark.parametrize("text", [
    'SUBSYSTEM=="block", MODE="0660"',
    'MODE="0666"',
    'SUBSYSTEM=="input", MODE="0660"',
    'KERNEL=="event*", GROUP="input"',
    f'ENV{{PAD}}="1"\nSUBSYSTEM=="usb", {MAKER}, ENV{{PAD}}="1"\nENV{{PAD}}=="1", SUBSYSTEM=="hidraw", MODE="0660"',
    f'SUBSYSTEM!="usb", GOTO="end"\nGROUP="plugdev"\nLABEL="end"\n{MAKER}, SUBSYSTEM=="hid", OWNER="root"\n'
    'GROUP="wheel"',
])
def test_rules_that_reach_disks_or_every_keyboard_are_caught(text):
    assert hwrules.grants_storage(text)


def test_is_guard_only_for_a_skip_on_an_allowed_kind():
    assert hwrules.is_guard('SUBSYSTEM!="usb", GOTO="usb_end"')
    assert not hwrules.is_guard('SUBSYSTEM!="block", GOTO="end"')
    assert not hwrules.is_guard('SUBSYSTEM!="misc", GOTO="end"')
    assert not hwrules.is_guard('SUBSYSTEM=="usb", MODE="0660"')


def test_grant_too_wide_by_device_kind_and_maker():
    assert hwrules.grant_too_wide('SUBSYSTEM=="block", MODE="0660"', set(), set())
    assert not hwrules.grant_too_wide(f'SUBSYSTEM=="hidraw", {MAKER}, MODE="0660"', set(), set())
    assert hwrules.grant_too_wide('MODE="0660"', set(), set())
    assert hwrules.grant_too_wide('SUBSYSTEM=="input", MODE="0660"', set(), set())
    assert hwrules.grant_too_wide('KERNEL=="mouse0", MODE="0660"', set(), set())
    assert not hwrules.grant_too_wide('SUBSYSTEM=="sound", MODE="0660"', set(), set())


def test_grant_too_wide_trusts_a_flag_set_only_where_a_maker_is_named():
    line = 'SUBSYSTEM=="hidraw", ENV{PAD}=="1", MODE="0660"'
    assert not hwrules.grant_too_wide(line, {"PAD"}, set())
    assert hwrules.grant_too_wide(line, {"PAD"}, {"PAD"})
    assert hwrules.grant_too_wide(line, set(), set())


def test_add_writes_each_file_with_the_package_marker_and_reloads_udev(rules, tmp_path, commands):
    commands.answer("/usr/bin/udevadm")
    source = tmp_path / "70-pad.rules"
    source.write_text(f'SUBSYSTEM=="usb", {MAKER}, MODE="0660"\n')
    hwrules.add("pad-app", [str(source)])
    assert (rules / "70-pad.rules").read_text() == (
        "# evenkeel-os-package: pad-app\n# Added by Install Package File. Remove it with Remove Apps.\n"
        f'SUBSYSTEM=="usb", {MAKER}, MODE="0660"\n')
    assert commands.ran == [["/usr/bin/udevadm", "control", "--reload"],
                            ["/usr/bin/udevadm", "trigger", "--action=change"]]


def test_add_needs_a_file(rules, refused):
    assert refused(hwrules.add, "pad-app", []) == "No rule files given."


def test_a_name_that_is_not_a_rule_file_is_refused(tmp_path, refused):
    assert refused(hwrules.read_rule_file, str(tmp_path / "notes.txt")) == "Not a rule file name: notes.txt"


def test_a_shortcut_or_missing_file_is_refused(tmp_path, refused):
    (tmp_path / "real.rules").write_text("x\n")
    os.symlink(tmp_path / "real.rules", tmp_path / "link.rules")
    expected = "{} can't be read, or is a shortcut to another file."
    assert refused(hwrules.read_rule_file, str(tmp_path / "link.rules")) == expected.format("link.rules")
    assert refused(hwrules.read_rule_file, str(tmp_path / "gone.rules")) == expected.format("gone.rules")


def test_a_pipe_is_not_a_plain_file(tmp_path, refused):
    os.mkfifo(tmp_path / "pipe.rules")
    assert refused(hwrules.read_rule_file, str(tmp_path / "pipe.rules")) == "pipe.rules is not a plain file."


def test_a_large_file_is_refused(tmp_path, refused):
    (tmp_path / "big.rules").write_bytes(b"#" * (hwrules.MAX_RULE_BYTES + 1))
    assert refused(hwrules.read_rule_file, str(tmp_path / "big.rules")) == \
        "big.rules is too large for a hardware rule."


def test_a_file_that_is_not_text_is_refused(tmp_path, refused):
    (tmp_path / "binary.rules").write_bytes(b"\xff\xfe")
    assert refused(hwrules.read_rule_file, str(tmp_path / "binary.rules")) == \
        "binary.rules is not a text file."


def test_a_plain_file_is_read(tmp_path):
    (tmp_path / "ok.rules").write_text("# fine\n")
    assert hwrules.read_rule_file(str(tmp_path / "ok.rules")) == ("ok.rules", "# fine\n")


def test_rules_that_run_a_program_are_refused(rules, refused):
    assert refused(hwrules.refuse_unsafe_rules, "a.rules", 'RUN+="/bin/x"', "pad-app") == \
        "a.rules runs a program, so it is not added."


def test_rules_that_reach_too_many_devices_are_refused(rules, refused):
    assert refused(hwrules.refuse_unsafe_rules, "a.rules", 'MODE="0666"', "pad-app") == \
        "a.rules could give access to disks, other system devices or every keyboard, so it is not added."


def test_rules_never_replace_another_packages_file(rules, refused):
    (rules / "a.rules").write_text("# evenkeel-os-package: other\n")
    assert refused(hwrules.refuse_unsafe_rules, "a.rules", "# fine", "pad-app") == \
        f"{rules / 'a.rules'} already exists and belongs to something else."


def test_rules_may_replace_the_same_packages_file(rules):
    (rules / "a.rules").write_text("# evenkeel-os-package: pad-app\n")
    assert hwrules.refuse_unsafe_rules("a.rules", "# fine", "pad-app") is None


def test_remove_deletes_only_the_packages_files_and_reloads_udev(rules, commands, capsys):
    commands.answer("/usr/bin/udevadm")
    (rules / "70-pad.rules").write_text("# evenkeel-os-package: pad-app\n")
    (rules / "70-other.rules").write_text("# evenkeel-os-package: other\n")
    hwrules.remove("pad-app")
    assert [p.name for p in rules.iterdir()] == ["70-other.rules"]
    assert capsys.readouterr().out == f"Removed {rules / '70-pad.rules'}\n"
    assert commands.ran == [["/usr/bin/udevadm", "control", "--reload"],
                            ["/usr/bin/udevadm", "trigger", "--action=change"]]


ROOT_ONLY = "This helper runs as root, through polkit."


def test_main_runs_only_as_root(monkeypatch, refused):
    monkeypatch.setattr(evenkeel_os_ui.os, "geteuid", lambda: 1000)
    assert refused(hwrules.main, ["evenkeel-os-hwrules", "remove", "pkg"]) == ROOT_ONLY
