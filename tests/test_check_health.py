import dataclasses
import json
import sys
import types
from unittest import mock

import check_health_computer as computer
import evenkeel_os_health as health
import evenkeel_os_trial as trial
import evenkeel_os_ui
import pytest
from build_check_fakes import dies

with mock.patch.object(sys, "argv", ["check-health.py"]):
    check = evenkeel_os_ui.load_program("build_files/check-health.py", "check_health")

FAILED = "ERROR: trial check: "
RESTART_QUESTION = "run/evenkeel-os/restart-question"
RESTART_KEEP = "run/evenkeel-os/restart-keep"
HEALTH_LOST = "var/lib/evenkeel-os/health-lost"
BOOT_ID = "b00t\n"
QUESTION_TEXT = f"{BOOT_ID}Sound (snd_hda_intel)\n"
NO_LIMIT = None
WINDOW = ["systemd-run", "--machine=root@.host", "--user", "--setenv=WAYLAND_DISPLAY=wayland-0", "--wait", "show",
          "sound", "last"]
STOP_WINDOW = ["systemctl", "--machine=root@.host", "--user", "stop", "evenkeel-os-restart-question.service"]
LOST_SOUND_NOTE = "1\nSound\n"
CLOSED = 1
KEPT = 3
RESTART = 0
WORKS, LOST_SOUND = [], ["Sound"]        # what health.broken_now gives
GAVE_UP_AFTER_SECONDS = check.LOGOUT_GIVE_UP_SECONDS + 1
SHORT_TIMEOUT = 7
DEFAULT_TIMEOUT = 30
NOT_ROOT = 1000


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """The made-up computer, recorded while working, with the health code looking at it."""
    for name in ("ROOT", "command_output", "WAIT", "broken_now"):
        monkeypatch.setattr(health, name, getattr(health, name))
    for name in ("question", "ask_first", "main"):
        monkeypatch.setattr(trial, name, getattr(trial, name))
    root = tmp_path / "computer"
    root.mkdir()
    monkeypatch.setattr(computer.tempfile, "mkdtemp", lambda: str(root))
    made = computer.setup()
    computer.cmdline(made)
    return made


@pytest.fixture
def recorded(machine):
    health.record(0)
    return machine


@pytest.mark.parametrize("path", [
    "proc/uptime", "sys/class/sound/card0/device", "sys/class/net/wlp1s0/device", "sys/class/net/enp2s0/type",
    "sys/class/bluetooth/hci1/device", "sys/class/drm/card1/device", "sys/class/video4linux/video0/name",
    "sys/class/input/input3/id/product", "sys/class/input/input5/id/product", "sys/class/power_supply/BAT1/scope",
    "sys/class/backlight/intel_backlight/type", "sys/bus/thunderbolt/devices/domain0",
    "usr/lib/udev/hwdb.d/60-autosuspend-fingerprint-reader.hwdb", "sys/bus/usb/devices/3-4/removable",
    "sys/fs/selinux/enforce", "sys/class/tpm/tpm0/pcr-sha256/14", "sys/bus/usb/devices/3-2.1/removable",
    "etc/samba/evenkeel-shares.conf", "var/lib/evenkeel-os/disk-unlock-on", "var/lib/evenkeel-os/boot-options.json",
    "etc/evenkeel-os/shared-folders.json",
])
def test_the_made_up_computer_has_each_part_in_place(machine, path):
    assert (machine.root / path).exists()


def test_the_made_up_computer_marks_its_usb_ports_and_boot_line(machine):
    ports = {name: (machine.root / f"sys/bus/usb/devices/{name}/removable").read_text()
             for name in ("3-10", "3-1", "3-2.1")}
    assert ports == {"3-10": "fixed", "3-1": "removable", "3-2.1": "unknown"}
    assert machine.cmdline == "root=x rhgb quiet rd.luks.uuid=luks-0000 amdgpu.abmlevel=0"
    assert (machine.root / "proc/cmdline").read_text() == machine.cmdline


def test_the_made_up_computers_programs_answer_with_what_is_working(machine):
    assert sorted(machine.answers) == sorted([
        "lpstat -r", "power", "uupd", "rpm-ostree", "flatpak", "fwupd", "firewall-cmd --state",
        "firewall-cmd --get-zones", "chronyd", "resolvectl", "smb.service", "testparm", "cryptsetup log", "kernel log",
        "fprint", "running", "failed", "disabled", "udevadm /sys/class/input/input3",
        "udevadm /sys/class/input/input5"])
    assert machine.answers["disabled"] == set()


@pytest.mark.parametrize(("cmd", "answer"), [
    (["systemctl", "is-active", "chronyd.service"], "chronyd"),
    (["systemctl", "is-active", "smb.service"], "smb.service"),
    (["systemctl", "list-units", "--state=running"], "running"),
    (["systemctl", "list-units", "--state=failed"], "failed"),
    (["journalctl", "-k", "-b"], "kernel log"),
    (["journalctl", "-b", "-u", "systemd-cryptsetup"], "cryptsetup log"),
    (["busctl", "call", "net.reactivated.Fprint"], "fprint"),
    (["busctl", "get-property", "ActiveProfile"], "power"),
    (["busctl", "call", "org.freedesktop.fwupd"], "fwupd"),
    (["lpstat", "-r"], "lpstat -r"),
    (["firewall-cmd", "--state"], "firewall-cmd --state"),
    (["firewall-cmd", "--get-zones"], "firewall-cmd --get-zones"),
    (["uupd", "--version"], "uupd"),
])
def test_a_program_gets_the_answer_made_up_for_it(machine, cmd, answer):
    assert machine.command_output(cmd) == machine.answers[answer]


def test_an_input_device_gets_the_properties_made_up_for_its_path(machine):
    answer = machine.command_output(["udevadm", "info", "--path=/sys/class/input/input3"])
    assert answer == (0, machine.answers["udevadm /sys/class/input/input3"])


def test_an_unknown_input_device_has_no_properties(machine):
    assert machine.command_output(["udevadm", "info", "--path=/sys/class/input/input9"]) == (0, "")


def test_a_service_is_enabled_unless_it_is_in_the_disabled_set(machine):
    machine.answers["disabled"].add("cups.service")
    assert machine.command_output(["systemctl", "is-enabled", "cups.service"]) == (1, "disabled\n")
    assert machine.command_output(["systemctl", "is-enabled", "chronyd.service"]) == (0, "enabled\n")


@pytest.mark.parametrize("cmd", [["systemctl", "stop", "x.service"], ["unknown-program"]])
def test_a_program_with_no_answer_made_up_is_a_mistake(machine, cmd):
    with pytest.raises(KeyError):
        machine.command_output(cmd)


def test_a_working_made_up_computer_is_recorded_in_full(recorded):
    check.check_record(health.load())


@pytest.mark.parametrize(("change", "message"), [
    (lambda record: record["items"].clear(), f"a working made-up computer's record lacks {sorted(check.RECORDED)}"),
    (lambda record: record["items"].update({"bluetooth:usb:0a12:0001": {}}),
     "a USB device in a removable or unmarked (hub or dock) port was recorded"),
    (lambda record: record["items"].update({"camera:usb:046d:085e": {}}),
     "a USB device in a removable or unmarked (hub or dock) port was recorded"),
], ids=["items missing", "removable port recorded", "dock port recorded"])
def test_a_record_that_is_not_what_a_working_computer_gives_fails_the_check(recorded, change, message):
    record = health.load()
    change(record)
    assert dies(check.check_record, record) == f"{FAILED}{message}"


def test_a_computer_that_changed_since_the_record_counts_as_broken_and_fails_the_check(recorded):
    record = health.load()
    recorded.remove("sys/class/sound/card0")
    message = dies(check.check_record, record)
    assert message.startswith(f"{FAILED}an unchanged computer counts as broken: ")
    assert "sound:pci:0000:00:1f.3" in message


class Answers:
    """A function that gives its listed answers one after another, and notes what it was asked."""

    def __init__(self, *answers, doing=None):
        self.answers, self.asked, self.doing = list(answers), [], doing

    def __call__(self, *args):
        self.asked.append(args)
        if self.doing:
            self.doing(len(self.asked))
        return self.answers.pop(0)


def compare_helpers(monkeypatch, machine, **given):
    """health.broken_now and trial.main as listed (compares, mains); the last main call leaves the note (note)."""
    options = {"compares": (WORKS, LOST_SOUND, WORKS, WORKS), "mains": (RESTART, RESTART, CLOSED),
               "note": LOST_SOUND_NOTE, "on_compare": None} | given

    def leave_note(call):
        if call == len(options["mains"]):
            machine.file(HEALTH_LOST, options["note"])
    monkeypatch.setattr(health, "broken_now", Answers(*options["compares"], doing=options["on_compare"]))
    monkeypatch.setattr(trial, "main", Answers(*options["mains"], doing=leave_note))
    monkeypatch.setattr(check, "ask_first", Answers(None))


def test_compare_and_the_trial_give_the_exit_codes_and_notes_they_should(monkeypatch, machine):
    compare_helpers(monkeypatch, machine)
    check.check_compare(machine)
    assert health.broken_now.asked == [(0,), (0,), (0, "/var/lib/evenkeel-os/none.json"), (0,)]
    assert trial.main.asked == [(["", "trial"],)] * 3
    assert check.ask_first.asked == [(machine,)]
    assert health.WAIT == 0
    assert machine.answers["grub2-editenv"] == (0, "greenboot_next_deployment_id=abc\nboot_counter=0\n")
    assert machine.answers["loginctl"] == (1, "")
    assert not machine.root.exists()


def test_the_computer_loses_its_sound_and_then_is_another_computer_during_compare(monkeypatch, machine):
    states = []
    compare_helpers(monkeypatch, machine, on_compare=lambda call: states.append(
        ((machine.root / "sys/class/dmi/id/product_uuid").read_text(),
         (machine.root / "sys/class/sound/card0").exists())))
    check.check_compare(machine)
    assert states == [("abc-123", True), ("abc-123", False), ("abc-123", False), ("other-computer", False)]


@pytest.mark.parametrize(("compares", "mains", "message"), [
    ((LOST_SOUND, LOST_SOUND, WORKS, WORKS), (RESTART, RESTART, CLOSED),
     "an unchanged computer fails compare, or leaves a note"),
    ((WORKS, WORKS, WORKS, WORKS), (RESTART, RESTART, CLOSED),
     "lost sound doesn't fail a check by hand, or that leaves a list for the note"),
    ((WORKS, LOST_SOUND, WORKS, WORKS), (CLOSED, RESTART, CLOSED), "a start that isn't on trial is compared"),
    ((WORKS, LOST_SOUND, WORKS, WORKS), (RESTART, CLOSED, CLOSED), "a fallback to the previous version is compared"),
    ((WORKS, LOST_SOUND, WORKS, WORKS), (RESTART, RESTART, RESTART),
     "lost sound doesn't fail the trial, or isn't in the note"),
    ((WORKS, LOST_SOUND, LOST_SOUND, WORKS), (RESTART, RESTART, CLOSED), "no saved list fails compare"),
    ((WORKS, LOST_SOUND, WORKS, LOST_SOUND), (RESTART, RESTART, CLOSED), "a list from another computer fails compare"),
], ids=["compare fails", "lost sound passes compare", "not on trial compared", "fallback compared", "trial passes",
        "no saved list", "other computer"])
def test_an_exit_code_that_is_wrong_fails_the_check_with_what_was_wrong(monkeypatch, machine, compares, mains,
                                                                        message):
    compare_helpers(monkeypatch, machine, compares=compares, mains=mains)
    assert dies(check.check_compare, machine) == f"{FAILED}{message}"


@pytest.mark.parametrize(("call", "message"), [
    (1, "an unchanged computer fails compare, or leaves a note"),
    (2, "lost sound doesn't fail a check by hand, or that leaves a list for the note"),
])
def test_a_note_left_by_compare_fails_the_check(monkeypatch, machine, call, message):
    compare_helpers(monkeypatch, machine,
                    on_compare=lambda number: machine.file(HEALTH_LOST, LOST_SOUND_NOTE) if number == call else None)
    assert dies(check.check_compare, machine) == f"{FAILED}{message}"


def test_a_trial_note_that_does_not_mention_sound_fails_the_check(monkeypatch, machine):
    compare_helpers(monkeypatch, machine, note="1\nWi-Fi\n")
    assert dies(check.check_compare, machine) == f"{FAILED}lost sound doesn't fail the trial, or isn't in the note"


@dataclasses.dataclass
class Call:
    """One call of trial.ask_first as scripted: the windows it opens, what it returns, what it removes or leaves."""

    returns: int = CLOSED
    windows: tuple = ()
    question: str = QUESTION_TEXT
    removes_list: bool = False
    leaves: tuple = ()


class AskScript:
    """trial.ask_first as scripted: each call opens its windows, clears the answer, returns what it was told."""

    def __init__(self, machine, *calls, on_call=None):
        self.machine, self.calls, self.on_call = machine, list(calls), on_call

    def __call__(self):
        if self.on_call:
            self.on_call()
        call = self.calls.pop(0)
        for cmd, cap in call.windows:
            self.machine.file(RESTART_QUESTION, call.question)
            trial.question(cmd, "root", cap)
            (self.machine.root / RESTART_QUESTION).unlink()
        (self.machine.root / RESTART_KEEP).unlink(missing_ok=True)
        if call.removes_list:
            (self.machine.root / HEALTH_LOST).unlink()
        for path in call.leaves:
            self.machine.file(path, "")
        return call.returns


def window(kind="sound", when="last", extra=()):
    """The command of a restart question's window for a kind of start, with extra words before the last two."""
    return [*WINDOW[:-2], *extra, kind, when]


@pytest.fixture
def asking(machine):
    """Asking first as the check sets it up: a Wayland session for root, and a window that restarts."""
    machine.file("run/user/0/wayland-0", "")
    made = check.Asking(machine)
    made.window(RESTART)
    return made


def ask_script(asking, *calls, **options):
    trial.ask_first = AskScript(asking.computer, *calls, **options)


def test_loginctl_names_the_seat_and_session_of_a_person_on_the_screen(asking):
    assert asking.command_output(["loginctl", "show-seat", "seat0"]) == (0, "3\n")
    assert asking.command_output(["loginctl", "show-session", "3"]) == (0, check.SESSION)


def test_loginctl_names_no_session_when_nobody_is_on_the_screen(asking):
    asking.session = ""
    assert asking.command_output(["loginctl", "show-seat", "seat0"]) == (0, "\n")
    assert asking.command_output(["loginctl", "show-session", "3"]) == (0, "")


def test_rpm_ostree_gives_the_made_up_deployments(asking):
    code, text = asking.command_output(["rpm-ostree", "status", "--json"])
    assert code == 0
    assert json.loads(text) == asking.status
    assert [d["checksum"] for d in asking.status["deployments"]] == ["new", "old"]


def test_stopping_the_window_is_noted_and_answered(asking):
    assert asking.command_output(STOP_WINDOW) == (0, "")
    assert asking.stopped == [STOP_WINDOW]


def test_any_other_program_gets_the_computers_answer_with_the_same_time_limit(asking):
    asking.plain = lambda cmd, timeout: ("plain", cmd, timeout)
    answer = asking.command_output(["uupd", "--version"], SHORT_TIMEOUT)
    assert answer == ("plain", ["uupd", "--version"], SHORT_TIMEOUT)
    assert asking.command_output(["systemctl", "start", "x"]) == ("plain", ["systemctl", "start", "x"], DEFAULT_TIMEOUT)


def test_a_window_notes_its_question_and_time_limit_and_leaves_the_answer(asking):
    asking.window(KEPT, "b00t\n")
    asking.computer.file(RESTART_QUESTION, QUESTION_TEXT)
    assert trial.question(["show"], "root", 5) == KEPT
    assert asking.seen == [(["show"], QUESTION_TEXT, 5)]
    assert (asking.computer.root / RESTART_KEEP).read_text() == "b00t\n"


def test_a_window_with_no_answer_to_leave_and_no_question_notes_none(asking):
    assert trial.question(["show"], "root", NO_LIMIT) == RESTART
    assert asking.seen == [(["show"], None, NO_LIMIT)]
    assert not (asking.computer.root / RESTART_KEEP).exists()


def test_a_trial_gives_the_windows_it_opened_and_leaves_the_list_of_lost_things(asking):
    ask_script(asking, Call(returns=RESTART, windows=((["show"], NO_LIMIT),)), Call(returns=RESTART))
    assert asking.trial(RESTART, "first") == [(["show"], QUESTION_TEXT, NO_LIMIT)]
    assert asking.trial(RESTART, "second") == []
    assert (asking.computer.root / HEALTH_LOST).read_text() == "1\nSound (snd_hda_intel)\n"


def test_a_trial_that_gives_another_answer_fails_the_check(asking):
    ask_script(asking, Call(returns=CLOSED))
    assert dies(asking.trial, RESTART, "Keep") == f"{FAILED}asking first: Keep doesn't give {RESTART}"


@pytest.mark.parametrize("left", [RESTART_QUESTION, RESTART_KEEP])
def test_a_trial_that_leaves_the_question_or_the_answer_fails_the_check(asking, left):
    ask_script(asking, Call(leaves=(left,)))
    assert dies(asking.trial, CLOSED, "Keep") == f"{FAILED}asking first: Keep leaves the question or the answer behind"


def test_a_tests_restart_that_opens_the_right_window_without_a_time_limit_passes(asking):
    ask_script(asking, Call(windows=((WINDOW, NO_LIMIT),)))
    check.check_test_restart(asking)


TIME_LIMIT = "asking first: a test's window has a time limit, so Not yet can't hold"
TEST_RESTART_FAULTS = [
    (Call(windows=((WINDOW, check.trial.COUNTDOWN),)), TIME_LIMIT),
    (Call(windows=((["run", *WINDOW[1:]], NO_LIMIT),)), "asking first: the window runs as {cmd}"),
    (Call(windows=((window(when="first"), NO_LIMIT),)), "asking first: the window runs as {cmd}"),
    (Call(windows=(([*WINDOW[:3], *WINDOW[4:]], NO_LIMIT),)),
     "asking first: display, waiting or question wrong: {asked}"),
    (Call(windows=(([w for w in WINDOW if w != "--wait"], NO_LIMIT),)),
     "asking first: display, waiting or question wrong: {asked}"),
    (Call(windows=((WINDOW, NO_LIMIT),), question="other\n"),
     "asking first: display, waiting or question wrong: {asked}"),
    (Call(windows=((window(extra=("--property=RuntimeMaxSec=60",)), NO_LIMIT),)), TIME_LIMIT),
]


@pytest.mark.parametrize(("call", "message"), TEST_RESTART_FAULTS,
                         ids=["limit", "not systemd-run", "not last", "no display", "no waiting", "other question",
                              "property"])
def test_a_tests_restart_with_a_wrong_window_fails_the_check(asking, call, message):
    ask_script(asking, call)
    cmd, question, cap = call.windows[0][0], call.question, call.windows[0][1]
    assert dies(check.check_test_restart, asking) == FAILED + message.format(cmd=cmd, asked=[(cmd, question, cap)])


def test_a_first_bad_start_is_asked_as_the_first_and_the_boot_line_names_the_graphics_test(asking):
    ask_script(asking, Call(windows=((window("graphics", "first"), NO_LIMIT),)))
    check.check_first_bad_start(asking)
    assert (asking.computer.root / "proc/cmdline").read_text() == "root=x evenkeel_os.test_rollback=graphics"
    assert asking.computer.answers["grub2-editenv"] == (0, "greenboot_next_deployment_id=abc\n")


def test_a_first_bad_start_asked_as_the_last_fails_the_check(asking):
    ask_script(asking, Call(windows=((window("graphics", "last"), NO_LIMIT),)))
    assert dies(check.check_first_bad_start, asking) == f"{FAILED}asking first: a first bad start isn't asked as one"


REAL_PROBLEM = window("update", "first", ("--property=RuntimeMaxSec=" + str(check.trial.COUNTDOWN + 120),))
REAL_PROBLEM_LIMIT = check.trial.COUNTDOWN + 180


def keep_calls(**changes):
    """The calls of the Keep answers: Keep with the password, then three that restart."""
    first = Call(returns=RESTART, windows=((REAL_PROBLEM, REAL_PROBLEM_LIMIT),), removes_list=True)
    return [dataclasses.replace(first, **changes), Call(), Call(), Call()]


def test_keep_needs_the_admin_helpers_answer_for_this_start_and_passes_when_it_has_it(asking):
    ask_script(asking, *keep_calls())
    check.check_keep_answers(asking)
    assert asking.computer.cmdline == "root=x"
    assert [cap for _cmd, _question, cap in asking.seen] == [REAL_PROBLEM_LIMIT]


@pytest.mark.parametrize(("changes", "message"), [
    ({"windows": ((window("sound", "first"), REAL_PROBLEM_LIMIT),)},
     "Keep on an update leaves the list for a rollback note"),
    ({"removes_list": False}, "Keep on an update leaves the list for a rollback note"),
    ({"windows": ((window("update", "first"), REAL_PROBLEM_LIMIT),)},
     "a real problem's window has no time limit behind its countdown"),
    ({"windows": ((REAL_PROBLEM, NO_LIMIT),)}, "a real problem's window has no time limit behind its countdown"),
], ids=["not an update", "list left", "no property", "no limit"])
def test_keep_that_misbehaves_fails_the_check(asking, changes, message):
    ask_script(asking, *keep_calls(**changes))
    assert dies(check.check_keep_answers, asking) == f"{FAILED}asking first: {message}"


@pytest.mark.parametrize(("position", "what", "want"), [
    (0, "Keep with the password", 0), (1, "Keep without the answer from the admin helper", 1),
    (2, "Keep from another start", 1), (3, "Restart now with a leftover answer", 1),
])
def test_a_keep_answer_that_gives_the_wrong_result_fails_the_check(asking, position, what, want):
    calls = keep_calls()
    calls[position] = dataclasses.replace(calls[position], returns=1 - want)
    ask_script(asking, *calls)
    assert dies(check.check_keep_answers, asking) == f"{FAILED}asking first: {what} doesn't give {want}"


def screen_calls(**changes):
    """The calls of the screen cases: Boot options opens a window; no Wayland display, X11 and nobody on it do not."""
    boot_options = Call(windows=((window("boot-options", "first"), NO_LIMIT),))
    return [dataclasses.replace(boot_options, **changes), Call(), Call(), Call()]


def test_boot_options_open_a_window_and_a_session_that_cannot_show_one_opens_none(asking):
    states = []
    asking.computer.file("run/user/0/wayland-0", "")
    ask_script(asking, *screen_calls(), on_call=lambda: states.append(
        (asking.session, (asking.computer.root / "run/user/0/wayland-0").exists())))
    check.check_screen_cases(asking)
    assert states == [(check.SESSION, True), (check.SESSION, False), (check.SESSION.replace("wayland", "x11"), True),
                      ("", True)]
    assert asking.session == check.SESSION
    assert asking.status["deployments"][1]["checksum"] == "new"
    assert (asking.computer.root / "run/user/0/wayland-0").exists()


def test_the_same_system_with_other_boot_options_not_asked_as_boot_options_fails_the_check(asking):
    ask_script(asking, *screen_calls(windows=((window("update", "first"), NO_LIMIT),)))
    assert dies(check.check_screen_cases, asking) == (
        f"{FAILED}asking first: the same system with other boot options isn't Boot options")


@pytest.mark.parametrize(("position", "message"), [
    (1, "a session with no Wayland display still opens a window"),
    (2, "an X11 session still opens a window"),
    (3, "nobody on the screen still opens a window"),
])
def test_a_session_that_cannot_show_a_window_but_opens_one_fails_the_check(asking, position, message):
    calls = screen_calls()
    calls[position] = Call(windows=((WINDOW, NO_LIMIT),))
    ask_script(asking, *calls)
    assert dies(check.check_screen_cases, asking) == f"{FAILED}asking first: {message}"


def real_question(asking, give_up=True, close=True, window_answer=None):
    """trial.question as the real one answers: it gives up on a window left open, and gives a window's answer."""
    def question(cmd, name, cap):
        if cmd[0] == "sh":
            return int(cmd[2].removeprefix("exit ")) if window_answer is None else window_answer
        if close:
            health.command_output(STOP_WINDOW)
        return CLOSED if give_up else RESTART
    trial.question = question
    return check.Asking(asking.computer)


def test_a_window_left_open_or_past_its_limit_is_given_up_and_closed_and_its_answer_kept(asking):
    waiting = real_question(asking)
    health.command_output = waiting.command_output
    check.check_real_waiting(waiting)
    assert waiting.stopped[-1:] == [STOP_WINDOW]
    assert waiting.session == check.SESSION
    assert trial.question == waiting.real_question


@pytest.mark.parametrize(("how", "message"), [
    ({"give_up": False}, "a window left open at logout keeps the start waiting"),
    ({"close": False}, "a window given up on isn't closed: []"),
    ({"window_answer": RESTART}, "the time limit or the window's answer is lost"),
], ids=["never gives up", "never closes", "loses the window's answer"])
def test_waiting_that_goes_wrong_fails_the_check(asking, how, message):
    waiting = real_question(asking, **how)
    health.command_output = waiting.command_output
    assert dies(check.check_real_waiting, waiting) == f"{FAILED}asking first: {message}"


def test_a_window_given_up_on_too_late_fails_the_check(asking, monkeypatch):
    waiting = real_question(asking)
    health.command_output = waiting.command_output
    clock = iter([0, GAVE_UP_AFTER_SECONDS])
    monkeypatch.setattr(check, "time", types.SimpleNamespace(monotonic=lambda: next(clock)))
    assert dies(check.check_real_waiting, waiting) == (
        f"{FAILED}asking first: a window left open at logout keeps the start waiting")


def lost_its_sound(monkeypatch, recorded):
    """The recorded computer after it lost its sound, with no waiting."""
    monkeypatch.setattr(health, "WAIT", 0)
    recorded.remove("sys/class/sound/card0")
    recorded.answers["grub2-editenv"] = (0, "greenboot_next_deployment_id=abc\nboot_counter=0\n")


def keep_file_owned_by(monkeypatch, uid):
    """The made-up computer's answer file is reported as owned by uid, whoever runs the tests."""
    class Owned:
        def __init__(self, path):
            self.path = path

        def stat(self):
            return types.SimpleNamespace(st_uid=uid)

        def __getattr__(self, name):
            return getattr(self.path, name)

    real = health.host_path
    monkeypatch.setattr(health, "host_path", lambda path: Owned(real(path)) if str(path) == trial.KEEP else real(path))


def test_asking_first_runs_each_of_its_checks_in_order_and_puts_the_program_answers_back(monkeypatch, recorded):
    lost_its_sound(monkeypatch, recorded)
    steps = []
    for name in ("check_test_restart", "check_first_bad_start", "check_keep_answers", "check_screen_cases"):
        monkeypatch.setattr(check, name, lambda asking, name=name: steps.append(name))
    monkeypatch.setattr(check, "check_real_waiting", lambda asking: steps.append(
        ("check_real_waiting", trial.question is check.question_fails,
         health.command_output == asking.command_output)))
    plain = recorded.command_output
    check.ask_first(recorded)
    assert steps == ["check_test_restart", "check_first_bad_start", "check_keep_answers", "check_screen_cases",
                     ("check_real_waiting", True, True)]
    assert health.command_output == plain


def test_an_answer_file_not_owned_by_root_is_refused(monkeypatch, recorded):
    lost_its_sound(monkeypatch, recorded)
    keep_file_owned_by(monkeypatch, NOT_ROOT)
    assert dies(check.ask_first, recorded) == "ERROR: trial check: asking first: Keep with the password doesn't give 0"


def test_asking_first_passes_for_a_computer_that_lost_its_sound(monkeypatch, recorded, capsys):
    lost_its_sound(monkeypatch, recorded)
    keep_file_owned_by(monkeypatch, 0)
    waited = []
    monkeypatch.setattr(check, "check_real_waiting", lambda asking: waited.append(
        (trial.question is check.question_fails, health.command_output == asking.command_output)))
    plain = recorded.command_output
    check.ask_first(recorded)
    assert waited == [(True, True)]
    assert health.command_output == plain
    assert "Asking first failed (RuntimeError('made up')), so it restarts now." in capsys.readouterr().out
    assert (recorded.root / "run/evenkeel-os/restart-question").exists() is False


def test_the_checks_of_the_trial_run_in_order_and_the_summary_counts_what_was_recorded(monkeypatch, machine, capsys):
    steps = []
    monkeypatch.setattr(check, "setup", lambda: machine)
    monkeypatch.setattr(check, "cmdline", lambda made: steps.append(("cmdline", made is machine)))
    monkeypatch.setattr(health, "record", lambda code: steps.append(("record", code)))
    monkeypatch.setattr(health, "load", lambda: "the record")
    monkeypatch.setattr(check, "check_record", lambda record: steps.append(("record checked", record)))
    monkeypatch.setattr(check, "check_compare", lambda made: steps.append(("compare", made is machine)))
    monkeypatch.setattr(check, "case", lambda *args: steps.append(("case", args[0])))
    for name in ("crash_seen_before", "own_mistake", "service_name", "test_args"):
        monkeypatch.setattr(check, name, lambda name=name: steps.append(name))
    check.main()
    cases = [step[1] for step in steps if step[0] == "case"]
    assert steps[:5] == [("cmdline", True), ("record", 0), ("record checked", "the record"), ("compare", True),
                         ("case", cases[0])]
    assert steps[-4:] == ["crash_seen_before", "own_mistake", "service_name", "test_args"]
    assert capsys.readouterr().out == (
        f"Trial check: {len(check.RECORDED)} kinds of things recorded; {len(cases)} changes, each counted or not as it "
        "should be; test copies get the right driver blocks\n")


@pytest.fixture
def fresh_computers(monkeypatch, tmp_path):
    """Every made-up computer the check sets up gets its own folder."""
    made = []

    def new_folder():
        folder = tmp_path / f"computer{len(made)}"
        folder.mkdir()
        made.append(folder)
        return str(folder)

    monkeypatch.setattr(computer.tempfile, "mkdtemp", new_folder)
    for name in ("ROOT", "command_output", "test_args"):
        monkeypatch.setattr(health, name, getattr(health, name))
    return made


def test_test_copies_block_only_the_real_driver_when_a_basic_startup_screen_sits_next_to_it(fresh_computers):
    assert check.test_args() is None
    assert len(fresh_computers) == 1


def test_a_mistake_in_the_health_code_does_not_count_as_something_lost(monkeypatch, fresh_computers):
    monkeypatch.setattr(health, "WAIT", 0)
    assert check.own_mistake() is None
    assert not fresh_computers[0].exists()


def test_a_mistake_counted_as_something_lost_fails_the_check(monkeypatch, fresh_computers):
    monkeypatch.setattr(health, "broken_now", lambda wait: ["Sound"])
    assert dies(check.own_mistake) == f"{FAILED}a mistake in the check fails the start"


def test_a_startup_screen_that_stops_the_graphics_test_fails_the_check(monkeypatch, fresh_computers):
    real = health.test_args

    def test_args(kind):
        if kind == "graphics" and (health.ROOT / "sys/bus/platform/drivers/simpledrm/module").is_symlink():
            return health.BUILT_IN_DRIVERS
        return real(kind)

    monkeypatch.setattr(health, "test_args", test_args)
    message = dies(check.test_args)
    assert message.startswith(f"{FAILED}a startup screen stops the graphics test: ")


def test_the_made_up_computer_removes_a_whole_folder(machine):
    machine.remove(f"{computer.PCI}/0000:01:00.0")
    assert not (machine.root / computer.PCI / "0000:01:00.0").exists()
