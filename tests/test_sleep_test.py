"""The sleep test: offered at the first login after an update, Wheelhouse's Test sleep, and the admin helper's part."""
import json

import evenkeel_os_health as health
import evenkeel_os_sleep as sleep
import evenkeel_os_tool_notes as notes
import evenkeel_os_tool_updates as updates
import evenkeel_os_trial as trial
import pytest
from shell_stand_ins import BUILD_FILES

WHO = ("matt", "1000", "wayland-0")
BROKEN, UNTESTABLE = 3, 4
UNDO_RESULT = 7


class Ran:
    def __init__(self, returncode, stdout=""):
        self.returncode, self.stdout = returncode, stdout


@pytest.fixture
def testable(computer, monkeypatch):
    """A computer that slept before, with a clock that can wake it, outside a virtual machine."""
    (computer / health.SLEEP_WORKED.lstrip("/")).parent.mkdir(parents=True)
    (computer / health.SLEEP_WORKED.lstrip("/")).write_text("")
    rtc = computer / "sys/class/rtc/rtc0/device/power/wakeup"
    rtc.parent.mkdir(parents=True)
    rtc.write_text("enabled\n")
    monkeypatch.setattr(health, "command_output", lambda cmd, timeout=30: (1, ""))
    return computer


def test_sleep_is_testable_only_after_it_worked_with_a_clock_that_wakes_it_outside_a_virtual_machine(testable,
                                                                                                     monkeypatch):
    assert health.sleep_testable()
    monkeypatch.setattr(health, "command_output", lambda cmd, timeout=30: (0, ""))
    assert not health.sleep_testable()
    monkeypatch.setattr(health, "command_output", lambda cmd, timeout=30: (1, "masked\nstatic\n"))
    assert not health.sleep_testable()
    monkeypatch.setattr(health, "command_output", lambda cmd, timeout=30: (1, ""))
    (testable / "sys/class/rtc/rtc0/device/power/wakeup").write_text("disabled\n")
    assert not health.sleep_testable()
    (testable / health.SLEEP_WORKED.lstrip("/")).unlink()
    assert not health.sleep_testable()


def test_the_sleep_rollback_test_needs_a_computer_where_sleep_can_be_tested(testable, monkeypatch):
    assert health.test_args("sleep") == []
    monkeypatch.setattr(health, "sleep_testable", lambda: False)
    assert health.test_args("sleep") == health.NOTHING_TO_BREAK


def test_what_comes_back_after_the_wake_isnt_missing(monkeypatch):
    seen = iter([{}, {"wifi:a": {}}])
    monkeypatch.setattr(health, "gather", lambda: next(seen))
    monkeypatch.setattr(health, "failed_services", lambda: {"cups.service"})
    monkeypatch.setattr(health.time, "sleep", lambda _s: None)
    monkeypatch.setattr(health.time, "monotonic", iter([0, 10, 100]).__next__)
    before = {"wifi:a": {"name": "Wi-Fi (a)"}, "service:cups.service": {"name": "Printing"}}
    assert sleep.missing_after(before, 60) == ["Printing"]
    monkeypatch.setattr(health, "gather", dict)
    monkeypatch.setattr(health.time, "monotonic", iter([0, 100]).__next__)
    assert sleep.missing_after(before, 60) == ["Wi-Fi (a)", "Printing"]


NEW = {"osname": "default", "checksum": "new", "serial": 0, "timestamp": 200, "booted": True}
OLD = {"osname": "default", "checksum": "old", "serial": 0, "timestamp": 100}


class Computer:
    """A computer just started on version "new" after "old", with matt on the screen; notes what is done to it."""

    def __init__(self, root):
        self.root, self.versions = root, [NEW, OLD]
        self.kernels = {"new": "kernel-core 7.4-1", "old": "kernel-core 7.3-1"}
        self.window, self.broke = [sleep.RAN, sleep.RAN], []
        self.done = []
        self.failing = ()

    def program(self, cmd, _timeout=30):
        self.done.append(cmd)
        if cmd[0] == "rpm":
            return 0, next((k for v, k in self.kernels.items() if f"/{v}.0/" in cmd[2]), "") + "\nother 1\n"
        return (1, "no") if cmd[1] in self.failing else (0, "")

    def execute(self, cmd, check):
        assert check is False
        self.done.append(cmd)
        return Ran(0)

    def file(self, path):
        return self.root / path.lstrip("/")

    def commands(self, *words):
        return [cmd for cmd in self.done if cmd[:len(words)] == list(words)]


@pytest.fixture
def clock(monkeypatch):
    """Time that passes only while the program waits."""
    now = [0]
    monkeypatch.setattr(sleep.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(sleep.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return now


@pytest.fixture
def pc(computer, monkeypatch, clock):
    fake = Computer(computer)
    (computer / "var/lib/evenkeel-os").mkdir(parents=True)
    monkeypatch.setattr(health, "deployments", lambda: fake.versions)
    monkeypatch.setattr(health, "command_output", fake.program)
    monkeypatch.setattr(health, "running_test", lambda: None)
    monkeypatch.setattr(health, "sleep_testable", lambda: True)
    monkeypatch.setattr(sleep.subprocess, "run", fake.execute)
    monkeypatch.setattr(sleep.os, "sync", lambda: None)
    monkeypatch.setattr(sleep.time, "time", lambda: 5000)
    monkeypatch.setattr(sleep, "test_sleep_once", lambda: fake.broke)
    monkeypatch.setattr(trial, "desktop_user", lambda: WHO)
    monkeypatch.setattr(trial, "question", lambda cmd, name, cap, unit: fake.done.append(cmd) or fake.window.pop(0))
    monkeypatch.setattr(sleep.signal, "signal", lambda *_a: None)
    return fake


def test_a_sleep_that_works_keeps_the_update_and_isnt_offered_twice(pc):
    assert sleep.offer() == 0
    assert not pc.commands("rpm-ostree") and not pc.file(sleep.STATE).exists()
    pc.done.clear()
    assert sleep.offer() == 0
    assert not pc.commands("systemd-run")


@pytest.mark.parametrize("change", [
    {"kernels": {"new": "kernel-core 7.3-1", "old": "kernel-core 7.3-1"}}, {"kernels": {"new": "kernel-core 7.4-1"}},
    {"versions": [NEW]}, {"versions": None}, {"versions": [NEW, {**OLD, "timestamp": 300}]},
    {"versions": [NEW, {**OLD, "checksum": "new", "serial": 1}]}, {"versions": [NEW, {**OLD, "staged": True}]}])
def test_no_offer_without_an_update_to_what_sleep_depends_on_and_a_version_to_go_back_to(pc, change):
    vars(pc).update(change)
    assert sleep.offer() == 0
    assert not pc.commands("systemd-run")


def test_no_offer_where_sleep_cant_be_tested(pc, monkeypatch):
    monkeypatch.setattr(health, "sleep_testable", lambda: False)
    assert sleep.offer() == 0
    assert pc.done == []


def test_no_thanks_keeps_the_update_without_sleeping(pc):
    pc.window, pc.broke = [sleep.NO_THANKS], ["never tested"]
    assert sleep.offer() == 0
    assert pc.file(sleep.ASKED).read_text() == "new.0\n" and not pc.commands("rpm-ostree")


def test_logging_out_without_an_answer_offers_it_at_the_next_login(pc, monkeypatch):
    people = [None, WHO, None, WHO]
    monkeypatch.setattr(trial, "desktop_user", lambda: people.pop(0))
    pc.window = [1, sleep.NO_THANKS]
    assert sleep.offer() == 0
    assert people == [] and pc.window == []


def test_a_freeze_is_known_before_the_computer_sleeps(pc, monkeypatch):
    seen = []
    monkeypatch.setattr(sleep, "test_sleep_once", lambda: seen.append(json.loads(health.read(sleep.STATE))) or [])
    sleep.offer()
    assert seen == [{"step": "testing", "name": "new.0", "kind": "update", "broke": [sleep.FROZE]}]


def test_broken_sleep_goes_back_to_the_version_before(pc):
    pc.broke = ["Wi-Fi (a)"]
    assert sleep.offer() == 0
    assert pc.commands("systemd-run")[-1][-2:] == ["sleep-broken", "Wi-Fi (a)"]
    assert [cmd[1:] for cmd in pc.done[-2:]] == [["rollback"], ["reboot"]]
    assert json.loads(pc.file(sleep.STATE).read_text()) == {"step": "went-back", "name": "new.0", "kind": "update",
                                                             "broke": ["Wi-Fi (a)"]}


def test_keeping_the_update_after_broken_sleep_changes_nothing(pc):
    pc.broke, pc.window = ["Wi-Fi (a)"], [sleep.RAN, 1, sleep.NO_THANKS]
    assert sleep.offer() == 0
    assert not pc.commands("rpm-ostree") and not pc.commands("systemctl")


def test_what_was_kept_once_isnt_held_against_the_next_update(pc):
    pc.file(sleep.KNOWN).write_text('["Wi-Fi (a)"]')
    pc.broke = ["Wi-Fi (a)"]
    assert sleep.offer() == 0
    assert pc.commands("systemd-run")[-1][-2:] == ["sleep-told", "same"]
    assert json.loads(pc.file(sleep.KNOWN).read_text()) == ["Wi-Fi (a)"]


def test_what_works_again_counts_again(pc):
    pc.file(sleep.KNOWN).write_text('["Wi-Fi (a)"]')
    sleep.offer()
    assert json.loads(pc.file(sleep.KNOWN).read_text()) == []


def test_the_note_on_the_disk_stays_until_the_window_after_the_wake_is_seen(pc, monkeypatch):
    seen = []
    monkeypatch.setattr(trial, "question", lambda cmd, name, cap, unit: seen.append(
        (cmd[-2:], cap, pc.file(sleep.STATE).exists())) or 0)
    sleep.offer()
    assert seen == [(["sleep-offer", "update"], None, False), (["sleep-told", "fine"], sleep.SEE_TIME, True)]
    assert not pc.file(sleep.STATE).exists()


def test_with_the_desktop_gone_after_the_wake_the_note_stays_for_the_whole_time(pc, monkeypatch):
    notes_seen = []
    pc.window = [sleep.RAN]
    monkeypatch.setattr(sleep, "show", lambda *words, cap=None: pc.window.pop(0) if pc.window else notes_seen.append(
        pc.file(sleep.STATE).exists()) or 1)
    assert sleep.offer() == 0
    assert notes_seen == [True] * (sleep.SEE_TIME // 5)
    assert not pc.file(sleep.STATE).exists() and not pc.file(sleep.ASKED).exists()


def test_a_restart_that_is_refused_says_to_restart(pc, monkeypatch):
    pc.broke = ["Wi-Fi (a)"]
    monkeypatch.setattr(sleep.subprocess, "run", lambda cmd, check: Ran(1))
    pc.window.append(0)
    assert sleep.offer() == 0
    assert pc.commands("systemd-run")[-1][-2:] == ["sleep-told", "restart"]


def test_a_broken_sleep_nobody_answered_is_asked_again(pc):
    pc.broke, pc.window = ["Wi-Fi (a)"], [sleep.RAN, *[1] * 200, sleep.NO_THANKS]
    assert sleep.offer() == 0
    assert pc.window == [] and json.loads(pc.file(sleep.KNOWN).read_text()) == ["Wi-Fi (a)"]


def test_a_restart_during_the_test_isnt_taken_for_a_freeze(pc):
    sleep.save_state(step="testing", name="new.0", kind="update", broke=[sleep.FROZE])
    with pytest.raises(SystemExit):
        sleep.forget_when_stopped(None, None)
    assert not pc.file(sleep.STATE).exists()


STAGED = {"checksum": "next", "serial": 0, "staged": True}


@pytest.mark.parametrize(("versions", "worked", "asked"), [
    ([NEW, OLD], True, ["rollback"]), ([STAGED, NEW, OLD], True, ["cleanup", "rollback"]),
    ([OLD, NEW], True, []), ([STAGED, OLD, NEW], False, []), (None, False, [])])
def test_going_back_never_removes_the_version_it_goes_back_to(pc, versions, worked, asked):
    pc.versions = versions
    assert sleep.set_previous(2) is worked
    assert [cmd[1] for cmd in pc.commands("rpm-ostree")] == asked


def test_no_thanks_ends_the_freeze_test_at_the_next_restart(pc, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: "sleep")
    pc.window = [sleep.NO_THANKS]
    assert sleep.offer() == 0
    assert pc.commands("rpm-ostree", "rollback") and not pc.commands("systemctl")
    pc.versions = [{**OLD, "booted": True}, {**NEW, "booted": False}]
    sleep.follow_up()
    assert pc.commands("rpm-ostree", "cleanup", "-r") and not pc.file(sleep.NOTE).exists()
    monkeypatch.setattr(sleep, "set_previous", lambda _tries: False)
    assert sleep.end_test("new.0") == 1


def test_going_back_that_fails_is_told_and_the_test_is_offered_again(pc):
    pc.broke, pc.failing, pc.window = ["Wi-Fi (a)"], ("rollback",), [sleep.RAN, sleep.RAN, 0]
    assert sleep.offer() == 0
    assert not pc.commands("systemctl", "reboot") and pc.commands("systemd-run")[-1][-2:] == ["sleep-told", "stays"]
    assert not pc.file(sleep.STATE).exists() and not pc.file(sleep.ASKED).exists()


def test_the_start_after_a_freeze_goes_back_by_itself(pc):
    sleep.save_state(step="testing", name="new.0", kind="update", broke=[sleep.FROZE])
    assert sleep.follow_up() == 0
    assert pc.commands("rpm-ostree", "rollback") and pc.commands("systemctl", "reboot")


def test_the_start_after_going_back_leaves_the_note_and_pauses_updates(pc):
    sleep.save_state(step="went-back", name="new.0", kind="update", broke=[sleep.FROZE])
    pc.versions = [{**OLD, "booted": True}, {**NEW, "booted": False}]
    assert sleep.follow_up() == 0
    assert pc.file(sleep.NOTE).read_text() == "update 5000\n"
    assert pc.file(sleep.WHY).read_text() == f"5000\n{sleep.FROZE}\n"
    assert pc.commands(sleep.SAFE_PROGRAM, "updates", "pause")
    assert not pc.file(sleep.STATE).exists() and not pc.commands("systemctl", "reboot")


def test_updates_that_are_off_arent_paused(pc):
    pc.failing = ("is-enabled",)
    sleep.leave_note("update", [])
    assert not pc.commands(sleep.SAFE_PROGRAM)


def test_the_freeze_test_copy_goes_back_once_and_is_removed(pc, monkeypatch):
    monkeypatch.setattr(health, "running_test", lambda: "sleep")
    copy = {**NEW, "serial": 1}
    pc.versions = [copy, {**NEW, "booted": False}]
    pc.kernels = {}
    pc.broke = [sleep.FROZE]
    sleep.offer()
    assert pc.commands("systemd-run")[0][-1] == "sleep" and pc.commands("systemctl", "reboot")
    pc.versions = [NEW, {**copy, "booted": False}]
    sleep.follow_up()
    assert pc.commands("rpm-ostree", "cleanup", "-r")
    assert pc.file(sleep.NOTE).read_text() == "test 5000\n"


@pytest.mark.parametrize(("state", "versions"), [
    ("{", [NEW, OLD]), ('{"step": "testing"}', [NEW, OLD]),
    ('{"step": "testing", "name": "gone.0", "kind": "update", "broke": []}', [NEW, OLD]),
    ('{"step": "testing", "name": "new.0", "kind": "update", "broke": []}', [NEW]),
    ('{"step": "went-back", "name": "new.0", "kind": "update", "broke": []}', [NEW, OLD])])
def test_a_note_that_doesnt_fit_this_start_is_dropped(pc, state, versions):
    pc.file(sleep.STATE).write_text(state)
    pc.versions = versions
    assert sleep.follow_up() == 0
    assert not pc.file(sleep.STATE).exists() and not pc.file(sleep.NOTE).exists()
    assert not pc.commands("rpm-ostree")


def test_a_note_waits_when_the_versions_cant_be_read(pc):
    sleep.save_state(step="testing", name="new.0", kind="update", broke=[sleep.FROZE])
    pc.versions = None
    assert sleep.follow_up() == 0
    assert pc.file(sleep.STATE).exists() and not pc.commands("rpm-ostree", "rollback")


def test_a_way_back_that_fails_holds_up_only_one_start(pc):
    sleep.save_state(step="testing", name="new.0", kind="update", broke=[sleep.FROZE])
    pc.failing = ("rollback",)
    assert sleep.follow_up() == 0
    assert len(pc.commands("rpm-ostree", "rollback")) == 1 and not pc.file(sleep.STATE).exists()


def test_one_sleep_names_what_is_gone_after_it(monkeypatch):
    logs = iter([{"oops": "old"}, {"oops": "old", "graphics-hang": "GPU Recovery Failed: -110"}])
    monkeypatch.setattr(health, "gather", dict)
    monkeypatch.setattr(health, "crashes", lambda: next(logs))
    monkeypatch.setattr(sleep, "missing_after", lambda before, wait: ["Wi-Fi (a)"])
    monkeypatch.setattr(sleep.subprocess, "run", lambda cmd, check: Ran(1))
    assert sleep.test_sleep_once() == [sleep.FAILED, "Wi-Fi (a)",
                                       "The graphics chip stopped answering: GPU Recovery Failed: -110"]


class Windows:
    """Stands in for zenity: the text and buttons of each window, and the result it gives."""

    def __init__(self):
        self.windows, self.options, self.result = [], [], Ran(0)

    def zenity(self, *args, title):
        assert title == "Sleep test"
        self.options += args
        self.windows.append([a.split("=", 1)[1] for a in args if "=" in a])
        return self.result


@pytest.fixture
def offered(monkeypatch, tmp_path):
    fake = Windows()
    monkeypatch.setattr(notes, "GUI", True)
    monkeypatch.setattr(notes.jobs, "STATE", tmp_path)
    monkeypatch.setattr(notes.jobs, "SLEEP_OFFER_OFF", tmp_path / "off")
    monkeypatch.setattr(notes.ui, "zenity", fake.zenity)
    return fake


@pytest.mark.parametrize(("result", "want"), [
    (Ran(0), sleep.RAN), (Ran(4), sleep.NO_THANKS), (Ran(9), sleep.NO_THANKS), (Ran(1), 1)])
def test_the_offer_window_says_what_happens_and_a_lost_window_is_no_answer(offered, result, want):
    offered.result = result
    assert notes.sleep_offer("update") == want
    text, *buttons = offered.windows[0]
    assert "20 seconds" in text and "hold the power button" in text
    assert buttons == ["Test now", "No thanks", "Don't ask again"]


def test_dont_ask_again_holds_for_updates_but_not_for_the_rollback_test(offered):
    offered.result = Ran(1, "Don't ask again\n")
    assert [notes.sleep_offer("update") for _again in range(2)] == [sleep.NO_THANKS] * 2
    assert len(offered.windows) == 1
    notes.sleep_offer("sleep")
    assert offered.windows[1:] != []


@pytest.mark.parametrize(("code", "want"), [(0, sleep.RAN), (4, sleep.NO_THANKS), (9, 1), (1, 1)])
def test_the_window_after_a_broken_sleep_goes_back_only_on_a_click(offered, code, want):
    offered.result = Ran(code)
    assert notes.sleep_broken(["Wi-Fi (a)"]) == want
    text, *buttons = offered.windows[0]
    assert "\u2022 Wi-Fi (a)" in text and buttons == ["Go back now", "Keep this update"]
    assert "--default-cancel" in offered.options


def test_no_sleep_window_shows_without_a_desktop(offered, monkeypatch):
    monkeypatch.setattr(notes, "GUI", False)
    assert notes.sleep_offer("update") == notes.sleep_broken(["x"]) == notes.sleep_told("fine") == 1
    assert offered.windows == []


def test_each_sleep_window_opens_by_its_name(offered):
    assert notes.sleep_window("sleep-offer", ["update"]) == notes.sleep_window("sleep-broken", ["Wi-Fi (a)"]) == 0
    assert offered.windows[0][1] == "Test now" and offered.windows[1][1] == "Go back now"


@pytest.mark.parametrize(("what", "words"), [
    ("fine", "Sleep works"), ("same", "Nothing new"), ("stays", "Going back"), ("restart", "Restart your")])
@pytest.mark.parametrize(("code", "seen"), [(0, 0), (4, 0), (9, 0), (1, 1)])
def test_how_the_sleep_test_ended_is_told_and_only_a_window_that_showed_counts(offered, what, words, code, seen):
    offered.result = Ran(code)
    assert notes.sleep_window("sleep-told", [what]) == seen
    assert offered.windows[0][0].startswith(words)


@pytest.fixture
def button(monkeypatch, tmp_path):
    """Wheelhouse's Test sleep, with Test sleep clicked and the windows noted."""
    monkeypatch.setattr(updates.jobs, "SLEEP_OFFER_OFF", tmp_path / "off")
    said = []
    monkeypatch.setattr(updates, "ask", lambda text, **k: said.append(text) or "ok")
    monkeypatch.setattr(updates, "say", lambda text, *a, **k: said.append(text))
    monkeypatch.setattr(updates.common, "busy", lambda *_a: None)
    monkeypatch.setattr(updates.ui, "finish", lambda _bar: None)
    return said


def test_test_sleep_says_when_everything_still_works(button, monkeypatch):
    monkeypatch.setattr(updates.ui, "answer", lambda cmd, timeout: Ran(0))
    assert updates.test_sleep() == 0
    assert button[-1].startswith("Sleep works")


def test_test_sleep_lists_what_broke_and_offers_undo(button, monkeypatch):
    monkeypatch.setattr(updates.ui, "answer", lambda cmd, timeout: Ran(BROKEN, "Wi-Fi (a)\n"))
    monkeypatch.setattr(updates, "undo_update", lambda: UNDO_RESULT)
    assert updates.test_sleep() == UNDO_RESULT
    assert "\u2022 Wi-Fi (a)" in button[-1] and "Undo the last update" in button[-1]


def test_test_sleep_closed_without_undo(button, monkeypatch):
    monkeypatch.setattr(updates.ui, "answer", lambda cmd, timeout: Ran(BROKEN, "Wi-Fi (a)\n"))
    monkeypatch.setattr(updates, "ask", lambda text, **k: "ok" if text.startswith("The computer sleeps") else None)
    assert updates.test_sleep() == 1


def test_test_sleep_says_when_sleep_cant_be_tested_or_it_failed(button, monkeypatch):
    monkeypatch.setattr(updates.ui, "answer", lambda cmd, timeout: Ran(UNTESTABLE))
    assert updates.test_sleep() == 1
    assert button[-1].startswith("Sleep can't be tested")
    failed = []
    monkeypatch.setattr(updates.common, "not_changed", lambda w, rc: failed.append(rc))
    monkeypatch.setattr(updates.ui, "answer", lambda cmd, timeout: None)
    assert updates.test_sleep() == 1
    assert failed == [1]


def test_test_sleep_can_turn_the_offer_after_updates_on_again(button, monkeypatch):
    updates.jobs.SLEEP_OFFER_OFF.write_text("")
    monkeypatch.setattr(updates, "ask", lambda text, **k: "extra" if k["extra"] == "Ask after updates again" else None)
    assert updates.test_sleep() == 0
    assert not updates.jobs.SLEEP_OFFER_OFF.exists()


@pytest.mark.usefixtures("button")
def test_test_sleep_can_be_cancelled(monkeypatch):
    monkeypatch.setattr(updates, "ask", lambda text, **k: None)
    assert updates.test_sleep() == 1


SLEPT, REFUSED = "success", "fail"


@pytest.fixture
def counters(box):
    """The kernel's counts of sleeps that worked and failed, in the box."""
    for name in (SLEPT, REFUSED):
        (box.root / name).write_text("4\n")
    return box


@pytest.mark.parametrize(("ends", "code", "tries"), [
    ([SLEPT], 0, 1), ([REFUSED, SLEPT], 0, 2), ([REFUSED, REFUSED], 1, 2), ([], 1, 1)])
def test_a_sleep_counts_only_when_the_computer_really_slept(counters, ends, code, tries):
    counters.stand_in("sleep")
    counters.stand_in("rtcwake")
    (counters.root / "ends").write_text("".join(f"{end}\n" for end in ends))
    counters.stand_in("systemctl", """
[ "$1" = suspend ] || exit 3
end=$(head -1 "$HOME/ends"); sed -i 1d "$HOME/ends"
[ -z "$end" ] || echo 5$(cat "$HOME/$end") > "$HOME/$end\"""")
    program = counters.program(BUILD_FILES / "evenkeel-os-sleep-test", {"/sys/power/suspend_stats": counters.root})
    assert counters.execute(program).returncode == code
    assert counters.calls().count("systemctl suspend --check-inhibitors=no") == tries


@pytest.mark.parametrize(("slept", "args", "testing", "result"), [
    ("3", "quiet", "testing", (False, True)), ("0", "quiet", "testing", (False, False)),
    ("3", "evenkeel_os.test_rollback=sleep", "testing", (True, True)),
    ("3", "evenkeel_os.test_rollback=sleep", None, (False, True)),
    ("3", "evenkeel_os.test_rollback=sleep", "went-back", (False, True))])
def test_the_after_wake_hook_notes_a_real_sleep_and_crashes_only_in_its_test(counters, slept, args, testing, result):
    root = counters.root
    (root / "cmdline").write_text(args)
    (root / SLEPT).write_text(slept)
    (root / "crash").write_text("")
    (root / "state").mkdir()
    if testing:
        (root / "state/sleep-test").write_text(json.dumps({"step": testing}))
    hook = counters.program(BUILD_FILES / "greenboot/evenkeel-os-sleep-hook", {
        "/proc/cmdline": root / "cmdline", "/proc/sysrq-trigger": root / "crash",
        "/sys/power/suspend_stats": root, "/var/lib/evenkeel-os": root / "state"})
    assert counters.execute(hook, "pre", "suspend").returncode == 0
    assert not (root / "crash").read_text() and not (root / "state/sleep-worked").exists()
    assert counters.execute(hook, "post", "suspend").returncode == 0
    assert (bool((root / "crash").read_text()), (root / "state/sleep-worked").exists()) == result


def test_the_after_wake_hook_and_the_sleep_test_are_in_the_image():
    hook = (BUILD_FILES / "greenboot/evenkeel-os-sleep-hook").read_text()
    assert "evenkeel_os.test_rollback=sleep" in hook and "sleep-worked" in hook
    startup = (BUILD_FILES / "build-steps/30-startup.sh").read_text()
    assert "/usr/libexec/evenkeel-os-sleep-test" in startup and "system-sleep/evenkeel-os-sleep-hook" in startup
