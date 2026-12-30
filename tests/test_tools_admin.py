import io

import evenkeel_os_ui
import pytest

SLEEP_BROKE, SLEEP_UNTESTABLE = 3, 4
admin = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-tools-admin", "tools_admin")
HANDLERS = ("updates", "disk_unlock_check", "disk_unlock", "test_rollback_clear", "test_rollback", "keep_update",
            "sleep_test",
            "firewall", "firewall_default", "sharing_command", "let_in_command", "webcam_control",
            "delete_crash_reports")


@pytest.fixture
def handlers(monkeypatch):
    """Every job the helper starts, replaced by a note of how it was called; root, as polkit runs it."""
    called = []
    for name in HANDLERS:
        monkeypatch.setattr(admin, name, lambda *args, job=name: called.append((job, *args)))
    monkeypatch.setattr(admin.os, "geteuid", lambda: 0)
    return called


def stopped(argv, capsys):
    """The exit code and what was printed when main stops."""
    with pytest.raises(SystemExit) as stop:
        admin.main(["evenkeel-os-tools-admin", *argv])
    return stop.value.code, capsys.readouterr().out


@pytest.mark.parametrize(("argv", "job"), [
    (["updates", "on"], ("updates", "on")),
    (["disk-unlock", "check"], ("disk_unlock_check",)),
    (["disk-unlock", "off"], ("disk_unlock", "off")),
    (["test-rollback", "clear"], ("test_rollback_clear",)),
    (["test-rollback", "quick"], ("test_rollback", "quick")),
    (["keep-update"], ("keep_update",)),
    (["sleep-test"], ("sleep_test",)),
    (["crash-reports", "delete"], ("delete_crash_reports",)),
    (["firewall", "ssh", "on"], ("firewall", "ssh", "on")),
    (["firewall", "default"], ("firewall_default",)),
    (["sharing", "on"], ("sharing_command", ["on"])),
    (["sharing", "remove", "/home/a/Photos"], ("sharing_command", ["remove", "/home/a/Photos"])),
    (["sharing", "add", "/home/a/Photos", "ro"], ("sharing_command", ["add", "/home/a/Photos", "ro"])),
    (["let-in", "update"], ("let_in_command", ["update"])),
    (["let-in", "home", "app", "ssh"], ("let_in_command", ["home", "app", "ssh"])),
    (["let-in", "work", "ports", "game", "8096/tcp"], ("let_in_command", ["work", "ports", "game", "8096/tcp"])),
    (["webcam-control", "on"], ("webcam_control", "on")),
    (["webcam-control", "off"], ("webcam_control", "off")),
])
def test_main_hands_each_command_to_its_job(handlers, argv, job):
    assert admin.main(["evenkeel-os-tools-admin", *argv]) is None
    assert handlers == [job]


@pytest.mark.parametrize("argv", [
    [], ["updates"], ["updates", "restart"], ["disk-unlock"], ["test-rollback", "nope"], ["firewall", "ftp", "on"],
    ["sharing", "add", "/home/a/Photos", "rx"], ["sharing", "nope"], ["let-in", "mars", "app", "ssh"],
    ["let-in", "home", "remove"], ["let-in", "home", "ports", "game"], ["nope"], ["webcam-control"],
    ["webcam-control", "maybe"], ["webcam-control", "on", "/etc/passwd"],
])
def test_main_refuses_anything_else_with_the_usage_text(handlers, capsys, argv):
    assert stopped(argv, capsys) == (2, admin.__doc__ + "\n")
    assert handlers == []


def test_main_needs_root(handlers, monkeypatch, capsys):
    monkeypatch.setattr(admin.os, "geteuid", lambda: 1000)
    assert stopped(["keep-update"], capsys) == (1, "This helper runs as root, through polkit.\n")
    assert handlers == []


@pytest.mark.parametrize(("args", "valid"), [
    (["on"], True), (["off"], True), (["password"], True), (["sync"], True), (["remove", "/x"], True),
    (["add", "/x", "ro"], True), (["mode", "/x", "rw"], True),
    (["add", "/x", "rx"], False), (["add", "/x"], False), (["remove"], False), (["nope"], False), ([], False),
])
def test_sharing_arguments(args, valid):
    assert admin.sharing_arguments_ok(args) is valid


@pytest.mark.parametrize(("args", "valid"), [
    (["update"], True), (["home", "app", "ssh"], True), (["public", "remove", "ports:80/tcp"], True),
    (["work", "ports", "game", "8096/tcp"], True), (["work", "ports", "game", "8096/tcp", "8097/tcp"], True),
    (["mars", "app", "ssh"], False), (["home", "ports", "game"], False), (["home", "app"], False), ([], False),
])
def test_let_in_arguments(args, valid):
    assert admin.let_in_arguments_ok(args) is valid


@pytest.fixture
def policies(monkeypatch, open_folder):
    """Brave's and Chrome's policy folders, in a test folder."""
    folders = (open_folder / "brave", open_folder / "chrome")
    monkeypatch.setattr(admin.webcam, "POLICY_FOLDERS", folders)
    return folders


@pytest.mark.parametrize("state", ["on", "off"])
def test_webcam_control_turns_both_browsers_and_says_so(policies, capsys, state):
    admin.webcam_control(state)
    assert admin.webcam.state() == state
    assert capsys.readouterr().out == f"{state}\n"


def test_webcam_control_that_did_not_take_takes_it_out_of_both_and_fails(policies, monkeypatch, refused):
    monkeypatch.setattr(admin.webcam, "write_policy", lambda folder: folder.mkdir() or
                        (folder / admin.webcam.POLICY_NAME).write_text("changed"))
    assert refused(admin.webcam_control, "on") == "Brave's or Chrome's settings folder didn't take the change."
    assert admin.webcam.state() == "off"


def test_webcam_control_that_cant_write_fails_with_nothing_left(policies, refused):
    policies[1].write_text("not a folder")
    assert refused(admin.webcam_control, "on") == "Brave's or Chrome's settings folder didn't take the change."
    assert not (policies[0] / admin.webcam.POLICY_NAME).exists()


def test_webcam_control_off_that_cant_remove_says_so(policies, monkeypatch, refused):
    def stuck(_folders):
        raise PermissionError("read-only")
    monkeypatch.setattr(admin.webcam, "remove", stuck)
    assert refused(admin.webcam_control, "off") == "Brave's or Chrome's settings folder didn't take the change."


def test_crash_reports_are_deleted_after_their_flag_is_taken_off(commands, monkeypatch, tmp_path, capsys):
    reports = [tmp_path / "dump-type0-1-1-1-C-guid", tmp_path / "dump-type0-2-1-1-C-guid"]
    for r in reports:
        r.write_text("")
    monkeypatch.setattr(admin.bootspace, "crash_reports", lambda: [r for r in reports if r.exists()])
    commands.answer("/usr/bin/chattr", "-i")
    admin.delete_crash_reports()
    assert commands.ran == [["/usr/bin/chattr", "-i", str(r)] for r in reports]
    assert not any(r.exists() for r in reports)
    assert capsys.readouterr().out == "deleted\n"


def test_crash_reports_left_behind_fail(commands, monkeypatch, tmp_path, capsys):
    stuck = tmp_path / "missing" / "dump-type0-1-1-1-C-guid"
    monkeypatch.setattr(admin.bootspace, "crash_reports", lambda: [stuck])
    commands.answer("/usr/bin/chattr", "-i")
    with pytest.raises(SystemExit) as stop:
        admin.delete_crash_reports()
    assert stop.value.code == 1
    shown = capsys.readouterr()
    assert shown.err.startswith("dump-type0-1-1-1-C-guid: ")
    assert shown.out == "Some crash reports couldn't be deleted.\n"


def test_setting_up_disk_unlock_notes_it_for_this_start(commands, monkeypatch, tmp_path, capsys):
    note = tmp_path / "run" / "disk-unlock-set-up"
    monkeypatch.setattr(admin.health, "UNLOCK_SET_UP_NOW", str(note))
    monkeypatch.setattr(admin.health, "has_tpm", lambda: True)
    monkeypatch.setattr(admin, "disk", lambda: "/dev/nvme0n1p3")
    monkeypatch.setattr(admin, "tpm_enrolled", lambda dev: True)
    monkeypatch.setattr(admin, "mark", lambda on: None)
    monkeypatch.setattr(admin.sys, "stdin", io.StringIO("secret"))
    commands.answer("/usr/sbin/cryptsetup")
    commands.answer("/usr/bin/systemd-cryptenroll")
    admin.disk_unlock("on")
    assert note.exists()
    assert capsys.readouterr().out == "done\n"


def test_sharing_keeps_the_computers_name_as_avahi_gives_it(commands, monkeypatch, tmp_path):
    options = tmp_path / "run" / "wsdd"
    monkeypatch.setattr(admin, "WSDD_OPTIONS", options)
    monkeypatch.setattr(admin, "home_devices", lambda: ["enp1s0", "wlp2s0"])
    monkeypatch.setattr(admin.sharing, "SHARES", tmp_path / "shares.conf")
    monkeypatch.setattr(admin.sharing, "set_up", lambda: True)
    monkeypatch.setattr(admin.sharing, "running", lambda: True)
    monkeypatch.setattr(admin.sharing, "load", lambda: {
        "on": True, "passwords": {"a": "x"}, "folders": [{"owner": "a", "path": "/home/a/Photos", "mode": "ro"}]})
    monkeypatch.setattr(admin.sharing, "shares_conf", lambda state: "")
    for words in (["/usr/sbin/setsebool"], ["/usr/bin/systemctl"], ["/usr/bin/smbcontrol"]):
        commands.answer(*words)
    admin.sharing_sync()
    assert options.read_text() == "OPTIONS=--preserve-case -i enp1s0 -i wlp2s0\n"
    assert commands.ran[-1] == ["/usr/bin/systemctl", "restart", "--no-block", "wsdd.service"]


def stopped_with(job, capsys):
    with pytest.raises(SystemExit) as stop:
        job()
    return stop.value.code, capsys.readouterr().out


def test_a_printer_switch_that_fails_puts_the_firewall_back_and_says_why(monkeypatch, capsys, commands):
    put = []
    monkeypatch.setattr(admin, "home_lets_in", lambda service, state: put.append((service, state)) or "")
    commands.answer("/usr/bin/cupsctl", returncode=1, stderr="cupsd isn't running\n")
    assert stopped_with(lambda: admin.firewall("ipp", "on"), capsys) == (
        1, "It didn't change, so the firewall was left as it was: cupsd isn't running\n")
    assert put == [("ipp", "on"), ("ipp", "off")]
    assert commands.ran == [["/usr/bin/cupsctl", "--share-printers"]]


def test_ssh_that_fails_to_start_is_switched_off_again_and_the_reason_skips_systemds_link_notes(
        monkeypatch, capsys, commands):
    monkeypatch.setattr(admin, "home_lets_in", lambda service, state: "")
    commands.answer("/usr/bin/systemctl", "enable", returncode=1, stderr=(
        "Created symlink '/etc/systemd/system/multi-user.target.wants/sshd.service'.\n"
        "Job for sshd.service failed because the control process exited with error code.\n"
        "See \"systemctl status sshd.service\" for details.\n"))
    commands.answer("/usr/bin/systemctl", "disable")
    assert stopped_with(lambda: admin.firewall("ssh", "on"), capsys) == (
        1, "It didn't change, so the firewall was left as it was: Job for sshd.service failed because the control "
           "process exited with error code.\n")
    assert commands.ran == [["/usr/bin/systemctl", "enable", "--now", "sshd.service"],
                            ["/usr/bin/systemctl", "disable", "--now", "sshd.service"]]


def test_a_firewall_default_that_fails_says_why(capsys, commands):
    commands.answer("/usr/bin/firewall-cmd", returncode=1, stderr="Error: INVALID_ZONE\n")
    assert stopped_with(admin.firewall_default, capsys) == (
        1, "The firewall didn't take the change: Error: INVALID_ZONE\n")


def test_a_rollback_test_that_cant_start_now_stops_with_the_reason_and_its_code(monkeypatch, capsys):
    monkeypatch.setattr(admin.trial, "test_refusal", lambda: (5, "An update is waiting for a restart.", []))
    with pytest.raises(SystemExit) as stop:
        admin.test_rollback("sound")
    assert (stop.value.code, capsys.readouterr().out) == (5, "An update is waiting for a restart.\n")


def test_keep_answers_the_question_this_start_is_asking(monkeypatch, tmp_path, capsys):
    boot = admin.Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    monkeypatch.setattr(admin.trial, "QUESTION", str(tmp_path / "question"))
    monkeypatch.setattr(admin.trial, "KEEP", str(tmp_path / "keep"))
    (tmp_path / "question").write_text(f"{boot}\nSound\n")
    admin.keep_update()
    assert (tmp_path / "keep").read_text() == f"{boot}\n"
    assert capsys.readouterr().out == "done\n"


@pytest.mark.parametrize(("broke", "code"), [(["Sleep", "Wi-Fi (a)"], SLEEP_BROKE), ([], 0)])
def test_the_sleep_test_lists_what_stopped_working_after_the_wake(monkeypatch, capsys, broke, code):
    monkeypatch.setattr(admin.health, "sleep_testable", lambda: True)
    monkeypatch.setattr(admin.sleep, "test_sleep_once", lambda: broke)
    with pytest.raises(SystemExit) as stop:
        admin.sleep_test()
    assert stop.value.code == code
    assert capsys.readouterr().out.split("\n") == [*(broke or [""]), ""]


def test_the_sleep_test_refuses_where_sleep_cant_be_tested(monkeypatch, capsys):
    monkeypatch.setattr(admin.health, "sleep_testable", lambda: False)
    with pytest.raises(SystemExit) as stop:
        admin.sleep_test()
    assert stop.value.code == SLEEP_UNTESTABLE
