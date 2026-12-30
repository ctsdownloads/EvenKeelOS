"""The trial start's parts no other test reaches: test refusals, the boot counter, the question window, the program."""
import runpy
import sys

import evenkeel_os_crashes as crashes
import evenkeel_os_health as health
import evenkeel_os_screen as screen
import evenkeel_os_trial as trial
import pytest
from shell_stand_ins import BUILD_FILES

NOT_TURNED_ON, A_TEST_COPY, WAITING, UNREADABLE, USAGE_EXIT = 4, 6, 5, 1, 2
CLOSED, KEPT = 1, 3
SESSION = "Name=matt\nUser=1000\nType=wayland\nClass=user\nState=active\n"


@pytest.fixture
def ready(computer, monkeypatch):
    """A computer where a rollback test can start: rollback on, a counter in the menu, no test, no update waiting."""
    (computer / trial.GREENBOOT_ON.lstrip("/")).parent.mkdir(parents=True)
    (computer / trial.GREENBOOT_ON.lstrip("/")).write_text("")
    (computer / "boot/grub2").mkdir(parents=True)
    (computer / "boot/grub2/grub.cfg").write_text("set boot_counter=3\n")
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "enabled\n"))
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(health, "deployments", lambda: [{"booted": True}])
    return computer


def test_a_test_can_start_and_gets_the_system_versions(ready):
    assert trial.test_refusal() == (0, "", [{"booted": True}])


def test_rollback_switched_off_or_masked_refuses_a_test(ready, monkeypatch):
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "masked\n"))
    assert trial.test_refusal()[0] == NOT_TURNED_ON
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "enabled\n"))
    (ready / trial.GREENBOOT_ON.lstrip("/")).unlink()
    assert trial.test_refusal() == (NOT_TURNED_ON, "Automatic rollback is not turned on in this version, or it was "
                                                   "switched off (masked).", [])


def test_a_menu_without_the_rollback_counter_refuses_a_test(ready):
    (ready / "boot/grub2/grub.cfg").write_text("menuentry x\n")
    assert trial.test_refusal() == (NOT_TURNED_ON, "The boot menu has no rollback counter: this computer was "
                                                   "installed before automatic rollback.", [])


@pytest.mark.parametrize(("change", "want"), [
    (("running_test", lambda: "sound"), (A_TEST_COPY, "This start is a test copy; take its test marker off first.")),
    (("deployments", lambda: None), (UNREADABLE, "The system versions couldn't be read.")),
    (("deployments", lambda: [{"booted": True}, {"staged": True}]), (WAITING, "An update is waiting for a restart."))])
def test_a_test_copy_unreadable_versions_or_a_waiting_update_refuse_a_test(ready, monkeypatch, change, want):
    monkeypatch.setattr(health, *change)
    assert trial.test_refusal() == (*want, [])


@pytest.mark.parametrize(("settings", "last"), [
    ("boot_counter=0\n", True), ("boot_counter=2\n", False), ("boot_counter=x\n", False), ("other=1\n", False)])
def test_the_last_start_is_the_one_whose_retries_are_used_up(monkeypatch, settings, last):
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, settings))
    assert trial.last_start() is last


@pytest.mark.parametrize("session", [SESSION.replace("Name=matt", "Name="), SESSION.replace("User=1000", "User=x")])
def test_a_session_with_no_name_or_user_number_is_nobody_on_the_screen(computer, monkeypatch, session):
    monkeypatch.setattr(health, "command_output", lambda cmd: (0, "3\n") if "show-seat" in cmd else (0, session))
    assert trial.desktop_user() is None


class Window:
    """A stand-in question window that stays open for `open_polls` checks, then ends with `code`."""

    def __init__(self, open_polls, code=KEPT):
        self.open_polls, self.code, self.killed = open_polls, code, False
        self.returncode = None

    def poll(self):
        if self.killed or self.open_polls == 0:
            self.returncode = self.returncode if self.killed else self.code
            return self.returncode
        self.open_polls -= 1
        return None

    def kill(self):
        self.killed, self.returncode = True, -9

    def wait(self):
        return self.returncode


@pytest.fixture
def window(monkeypatch):
    """The question's window and the clock are stand-ins; the stop commands sent are noted."""
    stopped, clock = [], [0.0]
    monkeypatch.setattr(trial.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(trial.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(health, "command_output", lambda cmd: stopped.append(cmd) or (0, ""))
    monkeypatch.setattr(trial, "desktop_user", lambda: ("matt", "1000", "wayland-0"))
    return stopped


def test_a_window_that_cannot_start_counts_as_no_answer(window, monkeypatch):
    def cannot_start(*_args, **_kwargs):
        raise OSError("no such program")
    monkeypatch.setattr(trial.subprocess, "Popen", cannot_start)
    assert trial.question(["show"], "matt", None) == CLOSED


def test_a_window_answered_in_time_gives_its_answer(window, monkeypatch):
    monkeypatch.setattr(trial.subprocess, "Popen", lambda *_a, **_k: Window(open_polls=2))
    assert trial.question(["show"], "matt", 60) == KEPT
    assert window == []


def test_a_window_past_its_time_limit_is_closed_and_counts_as_no_answer(window, monkeypatch):
    monkeypatch.setattr(trial.subprocess, "Popen", lambda *_a, **_k: Window(open_polls=100))
    assert trial.question(["show"], "matt", 12) == CLOSED
    assert window == [["systemctl", "--machine=matt@.host", "--user", "stop", "evenkeel-os-restart-question.service"]]


def test_a_window_still_open_when_the_person_logs_out_is_closed(window, monkeypatch):
    monkeypatch.setattr(trial.subprocess, "Popen", lambda *_a, **_k: Window(open_polls=100))
    monkeypatch.setattr(trial, "desktop_user", lambda: None)
    assert trial.question(["show"], "matt", None) == CLOSED


@pytest.mark.parametrize(("words", "settle"), [(["record"], 240), (["record", "--now"], 0)])
def test_record_saves_what_works_now_or_after_the_wait(monkeypatch, capsys, words, settle):
    monkeypatch.setattr(health, "record", lambda wait: 31 if wait == settle else 0)
    assert trial.main(["evenkeel-os-health", *words]) == 0
    assert capsys.readouterr().out == "Saved 31 things that work.\n"


def test_it_runs_as_a_program(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evenkeel-os-health"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(BUILD_FILES / "evenkeel_os_trial.py"), run_name="__main__")
    assert stopped.value.code == USAGE_EXIT
    assert capsys.readouterr().out == trial.USAGE + "\n"


GRAPHICS_LINE = "amdgpu: GPU Recovery Failed: -110"


@pytest.fixture
def on_trial(ready, monkeypatch):
    """A new version on trial after a good start whose list covers the graphics chip; the log's lines and the waits."""
    saved = {"machine": "this one", "crashes": {}, "crash_kinds": sorted(crashes.CRASHES | crashes.SCREEN_ERRORS)}
    fake = {"log": [], "saved": saved, "waits": [], "root": ready}
    monkeypatch.setattr(trial, "on_trial", lambda: True)
    monkeypatch.setattr(health, "load", lambda *_a: fake["saved"])
    monkeypatch.setattr(health, "machine", lambda: "this one")
    monkeypatch.setattr(health, "command_output", lambda *_a: (0, fake["log"].pop(0) if fake["log"] else ""))
    monkeypatch.setattr(trial.time, "sleep", fake["waits"].append)
    monkeypatch.setattr(trial, "ask_first", lambda: 1)
    return fake


def test_a_graphics_chip_that_stops_answering_fails_the_trial_and_is_named(on_trial):
    on_trial["log"] = ["", GRAPHICS_LINE]
    assert trial.main(["evenkeel-os-health", "graphics"]) == 1
    assert health.read(health.LOST).splitlines()[1] == f"The graphics chip stopped answering: {GRAPHICS_LINE}"
    assert on_trial["waits"] == [5]


@pytest.mark.parametrize("line", ["", "Oops: 0002", "amdgpu: GPU reset end with ret = 0",
                                  "amdgpu 0000:03:00.0: [drm] device wedged, but recovered through reset"])
def test_a_graphics_chip_that_works_or_recovers_passes(on_trial, line):
    on_trial["log"] = [line] * trial.GRAPHICS_LOOKS
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0
    assert len(on_trial["waits"]) == trial.GRAPHICS_LOOKS + trial.SCREEN_LOOKS


@pytest.mark.parametrize("saved", [
    None, {"machine": "another"}, {"machine": "this one"},
    {"machine": "this one", "crash_kinds": ["graphics-hang"], "crashes": {"graphics-hang": GRAPHICS_LINE}}])
def test_no_list_an_older_list_or_the_same_failure_before_never_undoes_an_update(on_trial, saved):
    on_trial["saved"], on_trial["log"] = saved, [GRAPHICS_LINE] * trial.GRAPHICS_LOOKS
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0


def test_graphics_are_not_judged_outside_a_trial(on_trial, monkeypatch):
    monkeypatch.setattr(trial, "on_trial", lambda: False)
    on_trial["log"] = [GRAPHICS_LINE]
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0
    assert on_trial["log"] == [GRAPHICS_LINE]


LINK_LINE = "amdgpu 0000:c1:00.0: [drm] enabling link 0 failed: 15"
LINK_WORDS = f"The connection to the screen failed: {LINK_LINE}"
WHO = ("matt", "1000", "wayland-0")


@pytest.fixture
def dark(on_trial, monkeypatch):
    """A new version on trial with a new screen error in its log; who logs in, look by look."""
    on_trial["people"] = []
    monkeypatch.setattr(health, "crashes", dict)
    monkeypatch.setattr(health, "screen_errors", lambda: {"screen-link": LINK_LINE})
    monkeypatch.setattr(trial, "desktop_user", lambda: on_trial["people"].pop(0) if on_trial["people"] else None)
    monkeypatch.setattr(screen, "someone_logged_in", lambda: trial.desktop_user() is not None)
    return on_trial


def test_a_screen_error_with_no_login_for_5_minutes_counts_as_a_black_screen(dark):
    assert trial.main(["evenkeel-os-health", "graphics"]) == 1
    assert health.read(health.LOST).splitlines()[1] == LINK_WORDS
    assert sum(dark["waits"][trial.GRAPHICS_LOOKS:]) == 5 * 60


def test_a_login_keeps_an_update_with_a_screen_error(dark):
    dark["people"] = [None, WHO]
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0
    assert not health.host_path(health.LOST).exists()


@pytest.mark.parametrize("setting", ["AutomaticLoginEnable=True", "TimedLoginEnable = true"])
def test_a_computer_that_logs_in_by_itself_asks(dark, setting):
    dark["people"] = [WHO]
    settings = health.host_path(screen.LOGIN_SETTINGS)
    settings.parent.mkdir(parents=True)
    settings.write_text(f"[daemon]\n{setting}\n")
    assert trial.main(["evenkeel-os-health", "graphics"]) == 1
    assert len(dark["waits"]) == trial.GRAPHICS_LOOKS


def test_a_screen_error_that_was_there_before_the_update_never_counts(dark):
    dark["saved"]["crashes"] = {"screen-link": LINK_LINE}
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0
    assert sum(dark["waits"]) == 2 * 60


def test_the_look_for_screen_errors_ends_at_a_login(dark, monkeypatch):
    monkeypatch.setattr(health, "screen_errors", dict)
    dark["people"] = [None, WHO]
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0
    assert len(dark["waits"]) == trial.GRAPHICS_LOOKS + 1


@pytest.mark.parametrize(("kind", "left"), [("update", True), ("boot-options", False)])
def test_an_update_that_stays_with_a_screen_error_leaves_a_note_for_the_login(dark, monkeypatch, kind, left):
    running = {"checksum": "new", "serial": 0, "booted": True}
    dark["people"] = [WHO]
    monkeypatch.setattr(health, "broken_now", list)
    monkeypatch.setattr(health, "deployments", lambda: [running])
    monkeypatch.setattr(trial, "trial_kind", lambda: kind)
    assert trial.main(["evenkeel-os-health", "trial"]) == 0
    assert (screen.read_note() is not None) is left
    if left:
        stamp, errors = screen.read_note()
        assert stamp.isdigit() and errors == [LINK_WORDS]
        running["checksum"] = "newer"
        assert screen.read_note() is None


def test_a_screen_error_up_to_two_minutes_in_counts_and_a_later_one_doesnt(dark, monkeypatch):
    seen = iter([{}] * (trial.SCREEN_LOOKS - 1) + [{"screen-link": LINK_LINE}])
    monkeypatch.setattr(health, "screen_errors", lambda: next(seen))
    monkeypatch.setattr(health, "broken_now", list)
    assert trial.main(["evenkeel-os-health", "graphics"]) == 1
    monkeypatch.setattr(health, "screen_errors", lambda: {"screen-link": LINK_LINE})
    assert trial.main(["evenkeel-os-health", "trial"]) == 0
    assert screen.read_note() is None


def test_a_login_during_the_wait_keeps_the_update_and_leaves_the_note(dark, monkeypatch):
    monkeypatch.setattr(health, "broken_now", list)
    monkeypatch.setattr(health, "deployments", lambda: [{"checksum": "new", "serial": 0, "booted": True}])
    monkeypatch.setattr(trial, "trial_kind", lambda: "update")
    dark["people"] = [None, None, WHO, WHO]
    assert trial.main(["evenkeel-os-health", "graphics"]) == trial.main(["evenkeel-os-health", "trial"]) == 0
    assert screen.read_note()[1] == [LINK_WORDS]


def test_a_real_failure_still_goes_back_when_the_disk_is_full(on_trial, monkeypatch):
    def full(*_args):
        raise OSError("disk full")
    monkeypatch.setattr(health, "write", full)
    on_trial["log"] = [GRAPHICS_LINE]
    assert trial.main(["evenkeel-os-health", "graphics"]) == 1


@pytest.mark.parametrize("step", ["graphics", "trial"])
def test_a_mistake_in_the_screen_check_never_counts_against_an_update(dark, monkeypatch, capsys, step):
    def mistake():
        raise OSError("disk full")
    monkeypatch.setattr(health, "broken_now", list)
    monkeypatch.setattr(health, "screen_errors", mistake)
    assert trial.main(["evenkeel-os-health", step]) == 0
    assert "disk full" in capsys.readouterr().out


def test_a_list_saved_before_the_screen_check_counts_nothing(dark):
    dark["saved"]["crash_kinds"] = sorted(crashes.CRASHES)
    assert trial.main(["evenkeel-os-health", "graphics"]) == 0


@pytest.mark.parametrize(("log", "someone"), [("New session 2 of user matt.\n", True), ("", False)])
def test_a_login_since_the_start_is_read_from_the_log(monkeypatch, log, someone):
    asked = []
    monkeypatch.setattr(health, "command_output", lambda cmd, _timeout: asked.append(cmd) or (0, log))
    assert screen.someone_logged_in() is someone
    assert {"-b", "CLASS=user", f"MESSAGE_ID={screen.NEW_SESSION}"} <= set(asked[0])


def test_an_update_without_screen_errors_leaves_no_note(dark, monkeypatch):
    monkeypatch.setattr(health, "broken_now", list)
    monkeypatch.setattr(health, "screen_errors", dict)
    monkeypatch.setattr(trial, "trial_kind", lambda: "update")
    assert trial.main(["evenkeel-os-health", "trial"]) == 0
    assert screen.read_note() is None


@pytest.mark.parametrize(("line", "kind"), [
    ("amdgpu 0000:c1:00.0: Direct firmware load for amdgpu/dcn_dmcub.bin failed with error -2", "screen-firmware"),
    ("[drm] *ERROR* [CRTC:80:crtc-0] flip_done timed out", "screen-stuck"),
    ("amdgpu 0000:03:00.0: amdgpu: device lost from bus!", "screen-lost"),
    ("Failed to post KMS update: Invalid argument", "screen-draw"),
    ("iwlwifi 0000:01:00.0: Direct firmware load for iwlwifi-x.ucode failed with error -2", None)])
def test_only_errors_about_the_screen_are_screen_errors(monkeypatch, line, kind):
    asked = []
    monkeypatch.setattr(health, "command_output", lambda cmd, _timeout: asked.append(cmd) or (0, line))
    assert health.screen_errors() == ({kind: line} if kind else {})
    assert asked[0][-3:] == ["_TRANSPORT=kernel", "+", "_COMM=gnome-shell"]
