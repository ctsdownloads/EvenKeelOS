import runpy
import sys
import types
from pathlib import Path

import evenkeel_os_ui
import pytest
from build_check_fakes import dies
from shell_stand_ins import BUILD_FILES

check = evenkeel_os_ui.load_program("build_files/check-rollback-tests.py", "check_rollback_tests")

SHOWN_NAMES = {"quick": "Quick test", "sound": "Sound driver blocked"}
BREAKING_TEXT = {"quick": "fail quick", "sound": '"sound": (sound, "sound:")'}
STUCK_UNITS = ("evenkeel-os-test-stuck.service", "evenkeel-os-test-freeze.service", "evenkeel-os-test-lockup.service",
               "evenkeel-os-test-graphics-hang.service", "evenkeel-os-test-black-screen.service",
               "evenkeel-os-test-update.service")
RUN_KINDS = ("no-login-screen", "no-networking", "login-loop", "printing", "firewall", "service")
TEST_FAIL_EXIT = 3
EXIT_OK = 0


@pytest.fixture
def image(monkeypatch, tmp_path):
    """The image's files under tmp_path: two tests with a breaking piece each, and the lists in the programs."""
    pieces = {}
    for kind, name in SHOWN_NAMES.items():
        piece = tmp_path / f"{kind}.txt"
        piece.write_text(f"before {BREAKING_TEXT[kind]} after")
        pieces[kind] = (name, str(piece), BREAKING_TEXT[kind])
    lists = {(check.ADMIN, "TEST_KINDS"): tuple(SHOWN_NAMES),
             (check.ROLLBACK_LIST, "TEST_SHORT"): {"quick": "q", "sound": "s", "settings": "t"},
             (check.ROLLBACK_LIST, "SETTINGS_NAMES"): {"/etc/passwd": "user accounts", "/etc/fstab": "disks"},
             (check.SETTINGS, "TEST_DELETE"): ("passwd", "fstab"),
             (check.HEALTH, "TEST_SERVICES"): ("ModemManager.service", "other.service"),
             (check.ROLLBACK_LIST, "AFTER_LOGIN_TESTS"): ("sound",)}
    monkeypatch.setattr(check, "PIECES", pieces)
    monkeypatch.setattr(check, "SYSTEM_UNITS", str(tmp_path / "units"))
    monkeypatch.setattr(check, "assigned", lambda path, name: lists[(path, name)])
    (tmp_path / "units/multi-user.target.wants").mkdir(parents=True)
    for unit in STUCK_UNITS:
        (tmp_path / "units/multi-user.target.wants" / unit).touch()
    return types.SimpleNamespace(root=tmp_path, lists=lists, tests=[(kind, name, "about") for kind, name in
                                                                    SHOWN_NAMES.items()])


def test_lists_that_agree_give_the_kinds_of_tests(image):
    assert check.check_test_lists(image.tests) == ["quick", "sound"]


def test_a_list_the_admin_helper_does_not_accept_fails_the_check(image):
    image.lists[(check.ADMIN, "TEST_KINDS")] = ("sound", "quick")
    assert dies(check.check_test_lists, image.tests) == (
        "ERROR: the Wheelhouse list ['quick', 'sound'] doesn't match what the admin helper accepts ['sound', 'quick']")


def test_a_test_without_a_breaking_piece_fails_the_check(image, monkeypatch):
    monkeypatch.setitem(check.PIECES, "other", ("Other", "file", "text"))
    image.lists[(check.ADMIN, "TEST_KINDS")] = ("quick", "sound", "extra")
    assert dies(check.check_test_lists, [*image.tests, ("extra", "Extra", "about")]) == (
        "ERROR: tests without a breaking piece checked here: ['extra', 'other']")


def test_pieces_that_break_what_they_should_pass(image):
    check.check_pieces(image.tests)


def test_a_test_shown_under_another_name_fails_the_check(image):
    assert dies(check.check_pieces, [("quick", "Fast test", "about"), image.tests[1]]) == (
        "ERROR: test quick is shown as 'Fast test', not 'Quick test'")


def test_a_piece_without_its_breaking_text_fails_the_check(image):
    path = image.root / "sound.txt"
    path.write_text("nothing here")
    assert dies(check.check_pieces, image.tests) == (
        f"ERROR: test sound: {path} doesn't contain {BREAKING_TEXT['sound']!r}")


@pytest.mark.parametrize("unit", STUCK_UNITS)
def test_a_test_unit_not_switched_on_from_usr_fails_the_check(image, unit):
    (image.root / "units/multi-user.target.wants" / unit).unlink()
    assert dies(check.check_pieces, image.tests) == (
        f"ERROR: {unit} isn't switched on from {image.root}/units/multi-user.target.wants")


def test_short_lines_and_names_that_match_pass(image):
    check.check_test_words(["quick", "sound"])


def test_a_test_without_its_short_line_fails_the_check(image):
    assert dies(check.check_test_words, ["quick", "sound", "freeze"]) == (
        "ERROR: the test list's short lines ['quick', 'settings', 'sound'] don't match the tests "
        "['freeze', 'quick', 'sound']")


def test_a_deleted_setting_without_a_plain_name_fails_the_check(image):
    image.lists[(check.SETTINGS, "TEST_DELETE")] = ("passwd", "fstab", "shadow")
    assert dies(check.check_test_words, ["quick", "sound"]) == (
        "ERROR: the settings test deletes ['/etc/shadow'], which have no plain-word name")


class FakeBash:
    """Stands in for bash running evenkeel-os-test-fail: it exits 3 only for the test the made-up command line runs."""

    def __init__(self, exit_code=lambda kind, cmdline: TEST_FAIL_EXIT if f"={kind}" in cmdline else 0):
        self.exit_code, self.calls = exit_code, []

    def exit_for(self, cmd, **options):
        script_with_cmdline, kind = cmd[2], cmd[-1]
        self.calls.append((kind, options))
        cmdline = Path(script_with_cmdline.removeprefix("CMDLINE=")).read_text()
        return types.SimpleNamespace(returncode=self.exit_code(kind, cmdline))


def fake_test_fail(monkeypatch, image, exit_code=None):
    """evenkeel-os-test-fail is a script that only names the made-up command line; bash is FakeBash."""
    program = image.root / "test-fail"
    program.write_text("CMDLINE=/proc/cmdline")
    monkeypatch.setattr(check, "TEST_FAIL", str(program))
    bash = FakeBash(exit_code) if exit_code else FakeBash()
    monkeypatch.setattr(check, "subprocess", types.SimpleNamespace(run=bash.exit_for))
    return bash


def test_test_fail_that_exits_3_only_for_its_own_test_passes(image, monkeypatch):
    bash = fake_test_fail(monkeypatch, image)
    monkeypatch.setattr(check, "PIECES", dict.fromkeys(RUN_KINDS, ("Name", "file", "text")))
    check.check_test_fail()
    assert [kind for kind, _ in bash.calls] == list(RUN_KINDS) * (len(RUN_KINDS) + 1)


@pytest.mark.parametrize(("exit_code", "message"), [
    (lambda kind, cmdline: TEST_FAIL_EXIT,
     "ERROR: evenkeel-os-test-fail no-login-screen exits 3 while running None, not 0"),
    (lambda kind, cmdline: EXIT_OK,
     "ERROR: evenkeel-os-test-fail no-login-screen exits 0 while running no-login-screen, not 3"),
], ids=["exits 3 for every test", "never exits 3"])
def test_test_fail_that_exits_wrongly_fails_the_check(image, monkeypatch, exit_code, message):
    fake_test_fail(monkeypatch, image, exit_code)
    monkeypatch.setattr(check, "PIECES", {"no-login-screen": ("N", "f", "t")})
    assert dies(check.check_test_fail) == message


def test_services_with_the_test_drop_in_pass(image):
    for unit in ("ModemManager.service", "other.service"):
        drop_in = image.root / "units" / f"{unit}.d/50-evenkeel-os-test.conf"
        drop_in.parent.mkdir()
        drop_in.write_text("ExecStart=evenkeel-os-test-fail service")
    check.check_service_drop_ins()


@pytest.mark.parametrize("text", [None, "ExecStart=/bin/true"], ids=["no file", "no test-fail line"])
def test_a_service_without_the_test_drop_in_fails_the_check(image, text):
    drop_in = image.root / "units/ModemManager.service.d/50-evenkeel-os-test.conf"
    drop_in.parent.mkdir()
    if text:
        drop_in.write_text(text)
    assert dies(check.check_service_drop_ins) == (
        'ERROR: ModemManager.service has no test drop-in for the "A system service fails" test')


def test_login_tests_that_match_the_tests_added_for_the_trial_check_pass(image, monkeypatch):
    monkeypatch.setitem(image.lists, (check.ROLLBACK_LIST, "AFTER_LOGIN_TESTS"), ("sound", "wifi"))
    monkeypatch.setattr(check, "PIECES", dict.fromkeys(("quick", "stuck", "sound", "wifi")))
    check.check_login_tests()


def test_a_login_test_that_is_not_listed_fails_the_check(image, monkeypatch):
    monkeypatch.setattr(check, "PIECES", dict.fromkeys(("quick", "sound", "wifi")))
    assert dies(check.check_login_tests) == (
        "ERROR: the tests that wait for a login ['sound'] don't match the tests added for the trial check")


def test_the_checks_run_in_order_and_the_summary_counts_the_tests(image, monkeypatch, capsys):
    steps = []
    monkeypatch.setattr(check, "check_test_lists", lambda tests: steps.append(("lists", tests)) or ["a", "b", "c"])
    monkeypatch.setattr(check, "check_pieces", lambda tests: steps.append(("pieces", tests)))
    monkeypatch.setattr(check, "check_test_words", lambda listed: steps.append(("words", listed)))
    for name in ("check_test_fail", "check_service_drop_ins", "check_login_tests", "later_checks"):
        monkeypatch.setattr(check, name, lambda name=name: steps.append(name))
    monkeypatch.setitem(image.lists, (check.ROLLBACK_LIST, "ROLLBACK_TESTS"), image.tests)
    check.main()
    assert steps == [("lists", image.tests), ("pieces", image.tests), ("words", ["a", "b", "c"]), "check_test_fail",
                     "check_service_drop_ins", "check_login_tests", "later_checks"]
    assert capsys.readouterr().out.startswith("Rollback tests: 3 listed, each reaches its breaking piece;")


LOGIND_RECORDS = (b"MESSAGE_ID=8d45620c1a4348dbb17410da57c60c66 MESSAGE_ID=3354939424b4456d9802ca8333ed424a "
                  b"CLASS=%s TYPE=%s SESSION_ID=%s USER_ID=%s")


@pytest.fixture
def later_image(image, monkeypatch):
    """The image with what later_checks reads, its hard-coded /usr paths pointing into the image's folder."""
    root = image.root

    def under_root(*parts):
        first = str(parts[0])
        if first.startswith("/usr/lib/greenboot") or first == "/usr/lib/systemd/systemd-logind":
            return Path(root, first.lstrip("/"), *parts[1:])
        return Path(*parts)

    def bash_that_replaces_the_note(cmd, **_options):
        Path(cmd[-1].split(">|", 1)[1].strip('"')).write_text("test 2\n")
        return types.SimpleNamespace(returncode=EXIT_OK)

    green = root / "usr/lib/greenboot/green.d"
    green.mkdir(parents=True)
    (green / "90-evenkeel-os-rolled-back.sh").write_text('echo "rolled back" >|"$note"\n')
    (root / "usr/lib/systemd").mkdir(parents=True)
    (root / "usr/lib/systemd/systemd-logind").write_bytes(LOGIND_RECORDS)
    (root / "required").mkdir()
    (root / "required/30-evenkeel-os-desktop.sh").write_text(
        "8d45620c1a4348dbb17410da57c60c66 3354939424b4456d9802ca8333ed424a")
    (root / "units/greenboot-healthcheck.service").write_text("[Unit]\nAfter=multi-user.target\n")
    monkeypatch.setattr(check, "Path", under_root)
    monkeypatch.setattr(check, "GB", str(root / "required"))
    monkeypatch.setattr(check, "subprocess", types.SimpleNamespace(run=bash_that_replaces_the_note))
    return image


def test_what_greenboot_and_logind_must_have_passes(later_image):
    check.later_checks()


def test_a_service_that_greenboot_waits_for_fails_the_check(later_image):
    unit = later_image.root / "units/evenkeel-os-test-stuck.service"
    unit.write_text("[Unit]\nBefore=other.service greenboot-healthcheck.service\n")
    assert dies(check.later_checks) == (
        f"ERROR: {unit} makes greenboot wait for it, so a stuck start never rolls back")


def test_greenboot_that_waits_for_the_login_screen_fails_the_check(later_image):
    (later_image.root / "units/greenboot-healthcheck.service").write_text("[Unit]\nAfter=network.target gdm.service\n")
    assert dies(check.later_checks) == (
        "ERROR: greenboot-healthcheck waits for the login screen, so a stuck start never rolls back")


def test_names_prints_a_lists_names_one_a_line(tmp_path, capsys):
    listing = tmp_path / "tests.py"
    listing.write_text('KINDS = ["sound", N_("sleep")]\n')
    assert check.main(["check-rollback-tests.py", "names", str(listing), "KINDS"]) is None
    assert capsys.readouterr().out == "sound\nsleep\n"


def test_it_runs_as_a_program_with_its_arguments(tmp_path, capsys, monkeypatch):
    listing = tmp_path / "tests.py"
    listing.write_text('KINDS = ["sound"]\n')
    monkeypatch.setattr(sys, "argv", ["check-rollback-tests.py", "names", str(listing), "KINDS"])
    runpy.run_path(str(BUILD_FILES / "check-rollback-tests.py"), run_name="__main__")
    assert capsys.readouterr().out == "sound\n"
