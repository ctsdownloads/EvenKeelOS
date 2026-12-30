"""The start-up and boot helpers: greenboot checks, wait-started, boot-writable, greenboot-arm, menu repair, sharing."""
import runpy
import sys
import types

import evenkeel_os_sleep as sleep
import pytest
from shell_stand_ins import BUILD_FILES

GREENBOOT = BUILD_FILES / "greenboot"
WAIT_STARTED = GREENBOOT / "evenkeel-os-wait-started"
BOOT_WRITABLE = GREENBOOT / "evenkeel-os-boot-writable"
GREENBOOT_ARM = GREENBOOT / "evenkeel-os-greenboot-arm"
BOOT_MENU_REPAIR = GREENBOOT / "evenkeel-os-boot-menu-repair"
HEALTH = GREENBOOT / "evenkeel-os-health"
SHARING = BUILD_FILES / "samba" / "50-evenkeel-os-sharing"
LIBEXEC = "/usr/libexec/"
ODD_CODE = 5
LATE_BY = 3
MINUTES_WAITED = 3
BAD_MENU = "set x=1\nsave_env boot_success### END greenboot\nlast\n"
GOOD_MENU = "set x=1\nsave_env boot_success\n### END greenboot\nlast\n"


def hand_off(box, name, program):
    """A greenboot script whose program is a stand-in that exits with the code in $CODE."""
    target = box.stand_in("target", 'exit "${CODE:-0}"')
    return box.program(GREENBOOT / name, {LIBEXEC + program: target})


GREENBOOT_CHECKS = [
    ("10-evenkeel-os-login-screen.sh", "evenkeel-os-wait-started", "target display-manager.service The login screen"),
    ("20-evenkeel-os-networking.sh", "evenkeel-os-wait-started", "target NetworkManager.service Networking"),
    ("40-evenkeel-os-still-works.sh", "evenkeel-os-health", "target trial"),
]


@pytest.mark.parametrize(("name", "program", "asked"), GREENBOOT_CHECKS)
@pytest.mark.parametrize("code", ["0", "1", "7"])
def test_a_greenboot_check_runs_its_program_and_passes_on_the_exit_code(box, name, program, asked, code):
    done = box.execute(hand_off(box, name, program), CODE=code)
    assert box.calls() == [asked]
    assert done.returncode == int(code)


def test_the_graphics_check_goes_through_the_other_trial_check(box):
    script = box.program(GREENBOOT / "25-evenkeel-os-graphics.sh", {'"${0%/*}/40-evenkeel-os-still-works.sh"':
                         str(hand_off(box, "40-evenkeel-os-still-works.sh", "evenkeel-os-health"))})
    assert box.execute(script, CODE=str(ODD_CODE)).returncode == ODD_CODE
    assert box.calls() == ["target graphics"]


def test_the_sleep_offer_is_started_without_waiting_for_it(box):
    box.stand_in("systemctl")
    assert box.execute(GREENBOOT / "94-evenkeel-os-sleep-offer.sh").returncode == 0
    assert box.calls() == ["systemctl start --no-block evenkeel-os-sleep-offer.service"]


def test_the_health_record_is_started_without_waiting_for_it(box):
    box.stand_in("systemctl", 'exit "${CODE:-0}"')
    script = GREENBOOT / "93-evenkeel-os-health-record.sh"
    assert box.execute(script).returncode == 0
    assert box.calls() == ["systemctl start --no-block evenkeel-os-health-record.service"]
    assert box.execute(script, CODE=str(ODD_CODE)).returncode == ODD_CODE


@pytest.fixture
def wait(box):
    """The wait-started program with a systemctl that says active after ACTIVE_AFTER checks, or failed."""
    box.stand_in("sleep")
    box.stand_in("systemctl", """
case $2 in
  is-active) n=$(( $(cat "$COUNT" 2>/dev/null || echo 0) + 1 )); echo $n > "$COUNT"
             [ "$n" -gt "${ACTIVE_AFTER:-999}" ] ;;
  is-failed) [ -n "${FAILED:-}" ] ;;
esac""")

    def wait_for_unit(**env):
        return box.execute(WAIT_STARTED, "my.service", "The thing", COUNT=str(box.root / "count"), **env)
    return wait_for_unit


def test_a_unit_that_is_already_running_passes_at_once(box, wait):
    assert wait(ACTIVE_AFTER="0").returncode == 0
    assert box.calls() == ["systemctl -q is-active my.service"]


def test_a_unit_that_starts_a_few_seconds_late_passes(box, wait):
    done = wait(ACTIVE_AFTER=str(LATE_BY))
    assert (done.returncode, done.stdout) == (0, "")
    assert box.calls().count("sleep 1") == LATE_BY


def test_a_unit_that_failed_stops_the_wait_and_says_so(box, wait):
    done = wait(FAILED="yes")
    assert (done.returncode, done.stdout) == (1, "The thing (my.service) did not start.\n")
    assert box.calls() == ["systemctl -q is-active my.service", "systemctl -q is-failed my.service"]


def test_a_unit_that_never_starts_is_given_three_minutes(box, wait):
    done = wait()
    assert (done.returncode, done.stdout) == (1, "The thing (my.service) did not start.\n")
    assert box.calls().count("sleep 1") == MINUTES_WAITED * 60


def writable_run(box, options, command_code=0, mount_code=0):
    box.stand_in("findmnt", 'echo "$OPTIONS"')
    box.stand_in("mount", 'exit "$MOUNT_CODE"')
    box.stand_in("job", 'exit "$JOB_CODE"')
    return box.execute(BOOT_WRITABLE, "job", "one", "two", OPTIONS=options, JOB_CODE=str(command_code),
                   MOUNT_CODE=str(mount_code))


def test_a_boot_folder_that_is_already_writable_is_left_alone(box):
    done = writable_run(box, "rw,relatime,errors=remount-ro")
    assert done.returncode == 0
    assert box.calls() == ["findmnt -no OPTIONS /boot", "job one two"]


def test_a_read_only_boot_folder_is_opened_for_the_command_and_closed_again(box):
    assert writable_run(box, "ro,relatime").returncode == 0
    assert box.calls() == ["findmnt -no OPTIONS /boot", "mount -o remount,rw /boot", "job one two",
                           "mount -o remount,bind,ro /boot"]


def test_the_commands_exit_code_comes_back_and_the_folder_is_still_closed(box):
    done = writable_run(box, "ro", command_code=ODD_CODE)
    assert done.returncode == ODD_CODE
    assert box.calls()[-1] == "mount -o remount,bind,ro /boot"


def test_a_boot_folder_that_cannot_be_opened_stops_before_the_command(box):
    done = writable_run(box, "ro", mount_code=1)
    assert (done.returncode, done.stdout) == (1, "Can't make /boot writable\n")
    assert box.calls() == ["findmnt -no OPTIONS /boot", "mount -o remount,rw /boot"]


@pytest.fixture
def arm(box):
    """The greenboot-arm program with a grub2-editenv that lists $LISTING; setting goes through boot-writable."""
    box.stand_in("grub2-editenv", '[ "$2" = list ] && { [ -z "$UNREADABLE" ] && printf "%s" "$LISTING"; exit; }; '
                 'exit "${SET_CODE:-0}"')
    writable = box.stand_in("boot-writable", 'exec "$@"')
    settings = box.root / "greenboot.conf"
    swaps = {LIBEXEC + "evenkeel-os-boot-writable": writable, "/boot/grub2/grubenv": "GRUBENV",
             "/etc/greenboot/greenboot.conf": settings}

    def arm_with(listing, conf=None, **env):
        if conf is not None:
            settings.write_text(conf)
        return box.execute(box.program(GREENBOOT_ARM, swaps), LISTING=listing, **env)
    return arm_with


NEW_VERSION = "greenboot_next_deployment_id=abc\nsaved_entry=1\n"


def test_a_new_version_starts_the_retry_counter_at_the_configured_attempts(box, arm):
    done = arm(NEW_VERSION, "GREENBOOT_MAX_BOOT_ATTEMPTS=3\n")
    assert (done.returncode, done.stdout) == (0, "Retry counter started at 3 for the new version.\n")
    assert box.calls() == ["grub2-editenv GRUBENV list", "boot-writable grub2-editenv GRUBENV set boot_counter=3",
                           "grub2-editenv GRUBENV set boot_counter=3"]


@pytest.mark.parametrize("conf", [None, "# nothing set\n", "GREENBOOT_MAX_BOOT_ATTEMPTS=lots\n"])
def test_the_retry_counter_defaults_to_one_attempt(box, arm, conf):
    done = arm(NEW_VERSION, conf)
    assert done.stdout == "Retry counter started at 1 for the new version.\n"
    assert box.calls()[-1] == "grub2-editenv GRUBENV set boot_counter=1"


@pytest.mark.parametrize("listing", ["saved_entry=1\n", NEW_VERSION + "boot_counter=1\n"])
def test_no_new_version_or_a_counter_already_running_changes_nothing(box, arm, listing):
    done = arm(listing)
    assert (done.returncode, done.stdout) == (0, "")
    assert box.calls() == ["grub2-editenv GRUBENV list"]


def test_an_unreadable_boot_environment_is_reported(box, arm):
    done = arm(NEW_VERSION, UNREADABLE="yes")
    assert (done.returncode, done.stdout) == (1, "Can't read GRUBENV\n")
    assert box.calls() == ["grub2-editenv GRUBENV list"]


def test_a_failed_counter_write_passes_on_its_exit_code_and_claims_nothing(box, arm):
    done = arm(NEW_VERSION, SET_CODE="3")
    assert (done.returncode, done.stdout) == (3, "")


@pytest.fixture
def repair(box):
    """The boot-menu-repair program on a menu file, with a script check that says $CHECK_CODE; the file's name."""
    menu = box.root / "grub.cfg"
    box.stand_in("grub2-script-check", 'cp "$1" "$CHECKED"; exit "${CHECK_CODE:-0}"')
    writable = box.stand_in("boot-writable", '[ -z "$WRITABLE_FAILS" ] || exit 1; exec "$@"')
    swaps = {LIBEXEC + "evenkeel-os-boot-writable": writable, "/boot/grub2/grub.cfg": menu}
    program = box.program(BOOT_MENU_REPAIR, swaps)
    (box.root / "tmp").mkdir()

    def repair_menu(text, **env):
        menu.write_text(text)
        return box.execute(program, TMPDIR=str(box.root / "tmp"), CHECKED=str(box.root / "checked"), **env)
    return repair_menu


def test_a_menu_that_is_fine_is_left_alone(box, repair):
    done = repair(GOOD_MENU)
    assert (done.returncode, done.stdout) == (0, "")
    assert box.calls() == []
    assert (box.root / "grub.cfg").read_text() == GOOD_MENU


def test_a_menu_with_the_missing_line_break_is_repaired_and_the_old_one_kept(box, repair):
    done = repair(BAD_MENU)
    assert (done.returncode, done.stdout) == (0, "Boot menu repaired: the automatic rollback counter now counts.\n")
    assert (box.root / "grub.cfg").read_text() == GOOD_MENU
    assert (box.root / "grub.cfg.before-evenkeel-os-repair").read_text() == BAD_MENU
    assert (box.root / "checked").read_text() == GOOD_MENU
    assert box.calls()[0].startswith("grub2-script-check ")
    assert [call.split()[:2] for call in box.calls()[1:]] == [["boot-writable", "cp"], ["boot-writable", "dd"],
                                                             ["boot-writable", "sync"], ["boot-writable", "mv"]]
    assert not list((box.root / "tmp").iterdir())
    assert not (box.root / "grub.cfg.new").exists()


TWICE_ON_ONE_LINE = "save_env boot_success### END and save_env boot_success### END\n"


@pytest.mark.parametrize(("text", "env"), [(BAD_MENU, {"CHECK_CODE": "1"}), (TWICE_ON_ONE_LINE, {})])
def test_a_repair_that_does_not_check_out_changes_nothing(box, repair, text, env):
    done = repair(text, **env)
    assert (done.returncode, done.stdout) == (1, "The repaired boot menu didn't check out; nothing was changed.\n")
    assert (box.root / "grub.cfg").read_text() == text
    assert not any(call.startswith("boot-writable") for call in box.calls())
    assert not list((box.root / "tmp").iterdir())


def test_a_menu_that_cannot_be_written_passes_on_the_failure_and_claims_nothing(box, repair):
    done = repair(BAD_MENU, WRITABLE_FAILS="yes")
    assert (done.returncode, done.stdout) == (1, "")
    assert (box.root / "grub.cfg").read_text() == BAD_MENU
    assert not list((box.root / "tmp").iterdir())


@pytest.mark.parametrize("action", ["up", "down", "reapply"])
@pytest.mark.parametrize("code", [0, 3])
def test_the_sharing_is_synced_when_a_network_comes_goes_or_is_reapplied(box, action, code):
    admin = box.stand_in("tools-admin", f"exit {code}")
    script = box.program(SHARING, {LIBEXEC + "evenkeel-os-tools-admin": admin})
    done = box.execute(script, "wlan0", action, shell="sh")
    assert box.calls() == ["tools-admin sharing sync"]
    assert done.returncode == code


@pytest.mark.parametrize("action", ["pre-up", "dhcp4-change", "vpn-up", "hostname", "connectivity-change", ""])
def test_the_sharing_is_left_alone_for_other_network_events(box, action):
    admin = box.stand_in("tools-admin")
    script = box.program(SHARING, {LIBEXEC + "evenkeel-os-tools-admin": admin})
    assert box.execute(script, "wlan0", action, shell="sh").returncode == 0
    assert box.calls() == []


@pytest.fixture
def health(monkeypatch):
    """Runs the health program with a stand-in module in place of the real one; gives (exit code, arguments it got)."""
    asked = []

    def start_health(argv, code):
        def main(arguments):
            asked.append(arguments)
            return code
        monkeypatch.setitem(sys.modules, "evenkeel_os_trial", types.SimpleNamespace(main=main))
        monkeypatch.setattr(sys, "path", list(sys.path))
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(SystemExit) as stopped:
            runpy.run_path(str(HEALTH), run_name="__main__")
        return stopped.value.code, asked[-1]
    return start_health


@pytest.mark.parametrize("code", [0, 1, 2])
def test_the_health_program_hands_its_arguments_over_and_exits_with_its_answer(health, code):
    argv = ["evenkeel-os-health", "compare", "--no-wait"]
    assert health(argv, code) == (code, argv)


@pytest.mark.parametrize(("word", "job"), [("sleep-offer", "offer"), ("sleep-follow-up", "follow_up")])
def test_the_health_program_runs_the_sleep_test_after_an_update(monkeypatch, word, job):
    monkeypatch.setattr(sys, "argv", ["evenkeel-os-health", word])
    monkeypatch.setattr(sleep, job, lambda: ODD_CODE)
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(HEALTH), run_name="__main__")
    assert stopped.value.code == ODD_CODE
