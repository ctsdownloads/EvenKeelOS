import sys
import types
from pathlib import Path
from unittest import mock

import pytest

import evenkeel_os_ui
from build_check_fakes import dies

with mock.patch.object(sys, "argv", ["check-settings-repair.py"]):
    check = evenkeel_os_ui.load_program("build_files/check-settings-repair.py", "check_settings_repair")

FAILED = "ERROR: settings repair: "
SHOWN_RIGHT = ["pam.d", "fstab", "selinux/targeted"]
SELINUX_POLICY = "selinux/targeted/policy/policy.35"
PLAIN_FILE_MODE = 0o644
EXECUTABLE = 0o755
OTHER_MODE = 0o600
USUAL_MODE = 0o644
MODE_BITS = 0o7777


class FakeSettings:
    """Stands in for the settings program: each of check, restore and broken gives the next answer listed for it."""

    RSYNC = ["rsync", "-a"]

    def __init__(self, checks=(), restores=(), broken=(), **lists):
        self.answers = {"check": list(checks), "restore": list(restores), "broken": list(broken)}
        self.asked = []
        self.CORE_FILES, self.CORE_DIRS, self.TEST_DELETE = lists.get("core", ("passwd",)), (), ("passwd",)
        self.__dict__.update(lists)

    def answer(self, name, folders):
        self.asked.append((name, folders))
        return self.answers[name].pop(0)

    def check(self, *folders):
        return self.answer("check", folders)

    def restore(self, *folders):
        return self.answer("restore", folders)

    def broken(self, *folders):
        return self.answer("broken", folders)


def plain_folders(tmp_path):
    """Folders that are only empty folders, for checks that write their own files."""
    made = check.Folders(*(tmp_path / name for name in ("saved", "etc", "usr-etc", "factory")))
    for folder in made:
        folder.mkdir()
    return made


def settings_lists(monkeypatch, tmp_path, tmpfiles_text="C! /etc/pam.d - - - -\nC /etc/issue - - - -\n", **replaced):
    values = {"core": ("pam.d", "fstab"), "TEST_DELETE": ("fstab",), "shown": lambda paths: SHOWN_RIGHT} | replaced
    program = FakeSettings(core=values["core"], TEST_DELETE=values["TEST_DELETE"], shown=values["shown"])
    program.CORE_FILES, program.CORE_DIRS = values["core"], ()
    (tmp_path / "tmpfiles.conf").write_text(tmpfiles_text)
    monkeypatch.setattr(check, "TMPFILES", tmp_path)
    monkeypatch.setattr(check, "st", program)
    return program


def test_lists_that_cover_what_the_test_deletes_and_systemd_puts_back_pass(monkeypatch, tmp_path):
    settings_lists(monkeypatch, tmp_path)
    check.check_settings_lists()


@pytest.mark.parametrize(("replaced", "tmpfiles_text", "message"), [
    ({"TEST_DELETE": ("fstab", "passwd")}, None, "the test deletes settings the start-up check doesn't look for"),
    ({}, "C! /etc/pam.d - - -\nC+ /etc/hosts - - -\nC /etc/locale.conf - - -\n",
     "systemd puts generic copies of ['hosts', 'locale.conf'] in place at boot, and the check doesn't look at them"),
    ({"core": ("pam.d", "fstab", "sudoers.d")}, None, "sudoers.d is put back: a removed admin grant would come back"),
    ({"shown": lambda paths: ["pam.d/login", "fstab"]}, None, "a folder put back isn't counted as one"),
], ids=["test deletes too much", "generic copy not checked", "sudoers.d put back", "folder not counted as one"])
def test_lists_that_do_not_cover_fail_the_check_with_what_was_missed(monkeypatch, tmp_path, replaced, tmpfiles_text,
                                                                     message):
    settings_lists(monkeypatch, tmp_path, **({"tmpfiles_text": tmpfiles_text} if tmpfiles_text else {}), **replaced)
    assert dies(check.check_settings_lists) == f"{FAILED}{message}"


def test_the_made_up_computer_has_its_settings_links_and_what_the_image_ships(tmp_path):
    folders = check.build_folders(tmp_path)
    assert folders == check.Folders(saved=tmp_path / "saved", etc=tmp_path / "etc", usr_etc=tmp_path / "usr-etc",
                                    factory=tmp_path / "factory")
    assert (folders.etc / "fstab").read_text() == check.FILES["fstab"]
    assert (folders.etc / "pam.d/system-auth").readlink() == Path("../authselect/system-auth")
    assert (folders.etc / "nsswitch.conf").readlink() == Path("authselect/nsswitch.conf")
    assert (folders.etc / "sudoers").stat().st_mode & MODE_BITS == check.MODES["sudoers"]
    assert (folders.etc / "locale.conf").stat().st_mode & MODE_BITS == PLAIN_FILE_MODE
    assert [rel for rel in check.SHIPS if not (folders.usr_etc / rel).exists()] == []
    assert [rel for rel in check.SHIPS if (folders.usr_etc / rel).is_dir()] == [
        "pam.d", "authselect", "pki", "pki/tls", "selinux", "selinux/targeted"]
    assert (folders.usr_etc / "pam.d/login").read_text() == ""
    assert (folders.factory / "pam.d/other").read_text() == check.GENERIC["pam.d/other"]
    assert not folders.saved.exists()


def test_first_starts_pass_and_make_the_saved_copy(commands, tmp_path, use_settings):
    folders = check.build_folders(tmp_path)
    program = FakeSettings(checks=[0, 0])
    commands.answer("rsync")
    use_settings(program)
    check.check_first_starts(folders)
    assert commands.ran == [[*program.RSYNC, f"{folders.etc}/", f"{folders.saved / 'etc'}/"]]
    assert (folders.saved / "usr-etc.list").read_text() == "\n".join(check.SHIPS) + "\n"
    assert (folders.saved / "saved").read_text() == "x 1\n"
    assert [name for name, _ in program.asked] == ["check", "check"]
    assert program.asked[0][1] == tuple(folders)


@pytest.mark.parametrize(("checks", "message"), [
    ([1], "with no saved copy yet, the start fails"),
    ([0, 1], "with nothing broken, the start fails"),
])
def test_a_start_that_fails_when_it_shouldnt_fails_the_check(commands, tmp_path, checks, message, use_settings):
    folders = check.build_folders(tmp_path)
    commands.answer("rsync")
    use_settings(FakeSettings(checks=checks))
    assert dies(check.check_first_starts, folders) == f"{FAILED}{message}"


@pytest.fixture
def use_settings(monkeypatch):
    """Makes the check look at the given settings program, and puts the real one back after the test."""
    return lambda program: monkeypatch.setattr(check, "st", program)


def test_what_people_removed_on_purpose_stays_removed_and_passes(tmp_path, use_settings):
    made = plain_folders(tmp_path)
    for rel in check.REMOVABLE:
        (made.etc / rel).parent.mkdir(parents=True, exist_ok=True)
        (made.etc / rel).write_text("x")
    use_settings(FakeSettings(checks=[0], restores=[([], [])]))
    check.check_removed_on_purpose(made)
    assert [rel for rel in check.REMOVABLE if (made.etc / rel).exists()] == []


@pytest.mark.parametrize(("checks", "restores"), [([1], [([], [])]), ([0], [(["sudoers.d/grant"], [])])],
                         ids=["the start fails", "something comes back"])
def test_removed_settings_that_fail_the_start_or_come_back_fail_the_check(tmp_path, checks, restores, use_settings):
    made = plain_folders(tmp_path)
    for rel in check.REMOVABLE:
        (made.etc / rel).parent.mkdir(parents=True, exist_ok=True)
        (made.etc / rel).write_text("x")
    use_settings(FakeSettings(checks=checks, restores=restores))
    assert dies(check.check_removed_on_purpose, made) == (
        f"{FAILED}removing a certificate (added or shipped), an admin grant or a Wi-Fi network fails the start or "
        "comes back")


def test_broken_settings_found_are_exactly_the_expected_ones(commands, tmp_path, use_settings):
    made = plain_folders(tmp_path)
    check.write(made.factory, check.GENERIC)
    commands.answer("rm")
    use_settings(FakeSettings(checks=[1], broken=[sorted(check.BROKEN)], TEST_DELETE=("passwd", "fstab")))
    check.check_broken_found(made)
    assert commands.ran == [["rm", "-rf", str(made.etc / name)] for name in
                            ("passwd", "fstab", "locale.conf", "vconsole.conf")]
    assert (made.etc / "locale.conf").read_text() == check.GENERIC["locale.conf"]


@pytest.mark.parametrize("fault", [
    (["fstab"], [1], "the start-up check finds ['fstab'] broken, not " + str(sorted(check.BROKEN))),
    (sorted(check.BROKEN), [0], "the start doesn't fail with important settings broken"),
])
def test_broken_settings_not_found_or_not_failing_the_start_fail_the_check(commands, tmp_path, fault, use_settings):
    broken, checks, message = fault
    made = plain_folders(tmp_path)
    check.write(made.factory, check.GENERIC)
    commands.answer("rm")
    use_settings(FakeSettings(checks=checks, broken=[broken], TEST_DELETE=("passwd",)))
    assert dies(check.check_broken_found, made) == f"{FAILED}{message}"


@pytest.fixture
def repaired(tmp_path):
    """A computer after the repair: what was saved is back as it was, nothing removed on purpose is."""
    folders = check.build_folders(tmp_path)
    saved_etc = folders.saved / "etc"
    check.write(saved_etc, {rel: text for rel, text in check.FILES.items() if check.MODES.get(rel) != 0})
    for rel in check.REMOVABLE:
        (folders.etc / rel).unlink()
    return folders


def repair_program(checks=(0,), restores=None):
    return FakeSettings(checks=checks, restores=restores or [(sorted(check.BROKEN), [])])


def test_a_repair_that_puts_back_exactly_the_broken_settings_as_they_were_passes(repaired, use_settings):
    use_settings(repair_program())
    check.check_repair(repaired)
    assert [name for name, _ in check.st.asked] == ["restore", "check"]


def test_a_repair_with_errors_or_another_set_of_settings_fails_the_check(repaired, use_settings):
    for restores in ([(sorted(check.BROKEN), ["rsync 1: x"])], [(["fstab"], [])]):
        use_settings(repair_program(restores=restores))
        put, errors = restores[0]
        assert dies(check.check_repair, repaired) == (
            f"{FAILED}the repair put back {put} (errors {errors}), not {sorted(check.BROKEN)}")


def test_a_setting_that_comes_back_different_fails_the_check(repaired, use_settings):
    (repaired.etc / "fstab").write_text("changed\n")
    use_settings(repair_program())
    assert dies(check.check_repair, repaired) == f"{FAILED}fstab didn't come back the same (content or permissions)"


def test_a_setting_that_comes_back_with_other_permissions_fails_the_check(repaired, use_settings):
    (repaired.etc / "fstab").chmod(OTHER_MODE)
    use_settings(repair_program())
    assert dies(check.check_repair, repaired) == f"{FAILED}fstab didn't come back the same (content or permissions)"


def test_pam_other_left_as_systemds_generic_one_fails_the_check(repaired, use_settings):
    (repaired.saved / "etc/pam.d/other").unlink()
    (repaired.etc / "pam.d/other").write_text(check.GENERIC["pam.d/other"])
    use_settings(repair_program())
    assert dies(check.check_repair, repaired) == (
        f"{FAILED}pam.d/other stays systemd's generic one, which lets programs without their own rules log in")


def test_a_system_auth_that_is_not_authselects_link_fails_the_check(repaired, use_settings):
    (repaired.etc / "pam.d/system-auth").unlink()
    (repaired.etc / "pam.d/system-auth").symlink_to("elsewhere")
    use_settings(repair_program())
    assert dies(check.check_repair, repaired) == (
        f"{FAILED}pam.d/system-auth doesn't come back as the link to authselect's")


def test_a_removed_setting_put_back_fails_the_check(repaired, use_settings):
    added = "pki/ca-trust/source/anchors/mine.pem"
    (repaired.etc / added).write_text(check.FILES[added])
    (repaired.etc / added).chmod(USUAL_MODE)
    use_settings(repair_program())
    assert dies(check.check_repair, repaired) == f"{FAILED}the repair put back {added}, which was removed on purpose"


def test_a_start_that_still_fails_after_the_repair_fails_the_check(repaired, use_settings):
    use_settings(repair_program(checks=[1]))
    assert dies(check.check_repair, repaired) == f"{FAILED}after the repair, the start still fails"


class Restorer(FakeSettings):
    """A program whose restore puts things back as the saved copy had them: the policy folder first, then the link."""

    def __init__(self, policy_text, link_target, put=(["selinux/targeted"], ["nsswitch.conf"])):
        super().__init__()
        self.policy_text, self.link_target, self.puts = policy_text, link_target, list(put)

    def restore(self, saved, etc, usr_etc, factory):
        put = self.puts.pop(0)
        if put == ["nsswitch.conf"]:
            (etc / "nsswitch.conf").unlink(missing_ok=True)
            (etc / "nsswitch.conf").symlink_to(self.link_target)
        else:
            (etc / SELINUX_POLICY).parent.mkdir(parents=True, exist_ok=True)
            (etc / SELINUX_POLICY).write_text(self.policy_text)
        return put, []


@pytest.fixture
def restored(commands, tmp_path):
    folders = check.build_folders(tmp_path)
    commands.answer("rm")
    return folders


def test_a_policy_folder_and_a_nsswitch_link_put_back_pass(commands, restored, use_settings):
    use_settings(Restorer(check.FILES[SELINUX_POLICY], check.LINKS["nsswitch.conf"]))
    check.check_policy_and_nsswitch(restored)
    assert commands.ran == [["rm", "-rf", str(restored.etc / "selinux/targeted")]]
    assert (restored.etc / "nsswitch.conf").readlink() == Path(check.LINKS["nsswitch.conf"])


@pytest.mark.parametrize(("policy_text", "put", "message"), [
    ("other", (["selinux/targeted"],),
     "a missing SELinux policy folder isn't put back whole (['selinux/targeted'], [])"),
    (check.FILES[SELINUX_POLICY], ([],), "a missing SELinux policy folder isn't put back whole ([], [])"),
])
def test_a_policy_folder_not_put_back_whole_fails_the_check(restored, policy_text, put, message, use_settings):
    use_settings(Restorer(policy_text, check.LINKS["nsswitch.conf"], put))
    assert dies(check.check_policy_and_nsswitch, restored) == f"{FAILED}{message}"


@pytest.mark.parametrize(("link_target", "put", "message"), [
    ("elsewhere", (["selinux/targeted"], ["nsswitch.conf"]),
     "systemd's generic nsswitch.conf isn't replaced by the saved one (['nsswitch.conf'], [])"),
    (check.LINKS["nsswitch.conf"], (["selinux/targeted"], []),
     "systemd's generic nsswitch.conf isn't replaced by the saved one ([], [])"),
])
def test_a_generic_nsswitch_not_replaced_by_the_saved_link_fails_the_check(
        restored, link_target, put, message, use_settings):
    use_settings(Restorer(check.FILES[SELINUX_POLICY], link_target, put))
    assert dies(check.check_policy_and_nsswitch, restored) == f"{FAILED}{message}"


def changed_settings(tmp_path):
    made = plain_folders(tmp_path)
    (made.etc / "passwd").write_text("root:x:0:0:root:/root:/bin/bash\nmatt:x:1000:1000::/home/matt:/bin/bash\n")
    return made


def test_changes_that_are_kept_pass_and_are_written_by_the_check(tmp_path, use_settings):
    made = changed_settings(tmp_path)
    use_settings(FakeSettings(checks=[0], restores=[([], [])]))
    check.check_changes_kept(made)
    assert (made.etc / "sudoers").read_text() == "changed\n"
    assert "matt" not in (made.etc / "passwd").read_text()


@pytest.mark.parametrize(("checks", "restores"), [([1], [([], [])]), ([0], [(["sudoers"], [])])],
                         ids=["the start fails", "something comes back"])
def test_changes_that_fail_the_start_or_come_back_fail_the_check(tmp_path, checks, restores, use_settings):
    use_settings(FakeSettings(checks=checks, restores=restores))
    assert dies(check.check_changes_kept, changed_settings(tmp_path)) == (
        f"{FAILED}a changed setting or removed accounts fail the start or come back")


@pytest.mark.parametrize("replaced", ["sudoers", "passwd"])
def test_a_changed_setting_the_repair_replaced_fails_the_check(tmp_path, replaced, use_settings):
    made = changed_settings(tmp_path)

    class Replacer(FakeSettings):
        def restore(self, saved, etc, usr_etc, factory):
            (etc / replaced).write_text("root ALL=(ALL) ALL\nmatt ALL=(ALL) ALL\n")
            return [], []
    use_settings(Replacer(checks=[0]))
    assert dies(check.check_changes_kept, made) == f"{FAILED}the repair replaced a setting someone changed"


def retry_counter_program(counts_once):
    """The saved-copy retry as the real program does it (one retry per saved copy), or one that retries every time."""
    program = types.SimpleNamespace(seen=set())

    def start_counter(saved_time):
        if not counts_once or saved_time not in program.seen:
            program.seen.add(saved_time)
            program.subprocess.run(["grub2-editenv", "set", "boot_counter=1"])
    program.start_counter = start_counter
    return program


def test_one_retry_per_saved_copy_passes_and_the_check_hands_the_helper_its_stand_ins(use_settings):
    program = retry_counter_program(counts_once=True)
    use_settings(program)
    check.check_retry_once()
    assert (program.own_namespace(), program.grubenv(), program.RETRIED.name) == (True, ["boot_counter=0"], "retried")


def test_a_retry_added_more_than_once_for_one_saved_copy_fails_the_check(use_settings):
    use_settings(retry_counter_program(counts_once=False))
    assert dies(check.check_retry_once) == (
        f"{FAILED}a repair adds a retry more than once for the same saved copy (it could restart forever)")


def test_the_real_helper_retries_once_per_saved_copy(use_settings):
    use_settings(evenkeel_os_ui.load_program("build_files/greenboot/evenkeel-os-settings", "settings_for_retry"))
    check.check_retry_once()


def greenboot_tree(tmp_path):
    """greenboot's folders as the image has them, and the drop-in."""
    root = tmp_path / "greenboot"
    scripts = {"check/required.d/05-evenkeel-os-settings.sh": "check",
               "red.d/50-evenkeel-os-settings-repair.sh": "repair", "green.d/95-evenkeel-os-settings-save.sh": "save"}
    for rel, job in scripts.items():
        script = root / rel
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(f"#!/bin/sh\nexec /usr/libexec/evenkeel-os-settings {job}\n")
        script.chmod(EXECUTABLE)
    (root / "check/required.d/00-evenkeel-os-test-quick.sh").write_text("")
    (root / "green.d/90-evenkeel-os-rolled-back.sh").write_text("")
    dropin = tmp_path / "dropin.conf"
    dropin.write_text("[Service]\nExecStartPre=/usr/bin/mkdir -p /etc/motd.d\n")
    return root, dropin


@pytest.fixture
def greenboot(monkeypatch, tmp_path):
    root, dropin = greenboot_tree(tmp_path)
    monkeypatch.setattr(check, "GB", root)
    monkeypatch.setattr(check, "DROPIN", dropin)
    monkeypatch.setattr(check, "st", FakeSettings())
    return root


def test_greenboot_that_runs_check_repair_and_save_in_the_right_places_passes(greenboot):
    check.check_greenboot_steps()


def test_machine_id_that_is_checked_fails_the_check(greenboot):
    check.st.CORE_FILES = ("passwd", "machine-id")
    assert dies(check.check_greenboot_steps) == (
        f"{FAILED}machine-id is checked: systemd makes a new one when it's missing, so it can't be put back")


@pytest.mark.parametrize(("rel", "job"), [("check/required.d/05-evenkeel-os-settings.sh", "check"),
                                           ("red.d/50-evenkeel-os-settings-repair.sh", "repair"),
                                           ("green.d/95-evenkeel-os-settings-save.sh", "save")])
@pytest.mark.parametrize("fault", ["wrong job", "not executable"])
def test_a_greenboot_step_that_does_not_run_its_job_fails_the_check(greenboot, rel, job, fault):
    script = greenboot / rel
    if fault == "wrong job":
        script.write_text("exec /usr/libexec/evenkeel-os-settings other\n")
    else:
        script.chmod(PLAIN_FILE_MODE)
    assert dies(check.check_greenboot_steps) == f"{FAILED}{script} doesn't run evenkeel-os-settings {job}"


def test_a_settings_check_that_is_not_the_first_real_check_fails_the_check(greenboot):
    (greenboot / "check/required.d/01-evenkeel-os-other.sh").write_text("")
    assert dies(check.check_greenboot_steps) == (
        f"{FAILED}the settings check isn't the first real check: ['00-evenkeel-os-test-quick.sh', "
        "'01-evenkeel-os-other.sh', '05-evenkeel-os-settings.sh']")


def test_a_save_that_is_not_the_last_good_start_step_fails_the_check(greenboot):
    (greenboot / "green.d/96-evenkeel-os-other.sh").write_text("")
    assert dies(check.check_greenboot_steps) == (
        f"{FAILED}the save isn't the last good-start step, so the rollback note can't see the settings test's marker")


def test_a_drop_in_that_does_not_make_motd_d_fails_the_check(greenboot):
    check.DROPIN.write_text("[Service]\n")
    assert dies(check.check_greenboot_steps) == (
        f"{FAILED}{check.DROPIN} doesn't make /etc/motd.d before greenboot starts")


def test_the_checks_run_in_order_on_one_set_of_folders_and_the_summary_counts_the_broken_settings(
        monkeypatch, capsys):
    steps = []
    monkeypatch.setattr(check, "check_settings_lists", lambda: steps.append("lists"))
    monkeypatch.setattr(check, "build_folders", lambda d: steps.append(("folders", d.is_dir())) or "the folders")
    for name in ("check_first_starts", "check_removed_on_purpose", "check_broken_found", "check_repair",
                 "check_policy_and_nsswitch", "check_changes_kept"):
        monkeypatch.setattr(check, name, lambda made, name=name: steps.append((name, made)))
    monkeypatch.setattr(check, "check_retry_once", lambda: steps.append("retry"))
    monkeypatch.setattr(check, "check_greenboot_steps", lambda: steps.append("greenboot"))
    check.main()
    assert steps == ["lists", ("folders", True), ("check_first_starts", "the folders"),
                     ("check_removed_on_purpose", "the folders"), ("check_broken_found", "the folders"),
                     ("check_repair", "the folders"), ("check_policy_and_nsswitch", "the folders"),
                     ("check_changes_kept", "the folders"), "retry", "greenboot"]
    assert capsys.readouterr().out.startswith(f"Settings repair: the check finds {len(check.BROKEN)} broken")
