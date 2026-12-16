"""The touchpad steps: what each asks for with GNOME's settings, and how the helper's lines lead to the results."""
import importlib
import json
import sys
import types

import pytest
from conftest import ISO_SRC
from panel_fakes import Widget, fresh_modules, install_toolkit

DEFAULTS = {"tap-to-click": True, "tap-button-map": "default", "tap-and-drag": True, "click-method": "fingers",
            "two-finger-scrolling-enabled": True, "edge-scrolling-enabled": False, "left-handed": "mouse",
            "middle-click-emulation": False, "send-events": "enabled"}        # GNOME's own defaults
# The touchpad as the helper program describes it.
PAD = {"name": "Touchpad", "tap-fingers": 3, "off-with-mouse": False, "clickpad": True, "tap": True,
       "tap-map": "lrm", "click": "fingers", "scroll": "two-finger", "left-handed": False}
RIGHT_HANDED = {"left-handed": False}


class Settings:
    """A stand-in for Gio.Settings with the values given."""

    def __init__(self, values):
        self.values = values

    def value(self, key):
        return self.values[key]

    get_boolean = get_string = value


@pytest.fixture
def module(monkeypatch):
    toolkit = install_toolkit(monkeypatch)
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.setitem(sys.modules, "langtable", types.ModuleType("langtable"))
    with fresh_modules(["fitcheck", "i18n", "touchpad_check", "touchpad_picture"]):
        loaded = importlib.import_module("touchpad_check")
        loaded.toolkit = toolkit
        yield loaded


def fake_start(world):
    """A stand-in for starting the helper: notes its command line, and its input closing."""
    def start(argv, _flags):
        world.started.append(argv)
        proc, pipe = Widget(), Widget()
        pipe.close = lambda _cancel: world.closed.append(True)
        proc.get_stdin_pipe = lambda: pipe
        return proc
    return start


def make(module, world, values=None, after_sleep=True):
    module.toolkit.GLib.timeout_add = lambda ms, call: world.timers.append((ms, call)) or len(world.timers)
    module.toolkit.Gio.Subprocess.new = fake_start(world)
    return module.TouchpadCheck(Widget(), after_sleep, lambda found: setattr(world, "results", found),
                                (Settings({**DEFAULTS, **(values or {})}), Settings(RIGHT_HANDED)))


@pytest.fixture
def check(module):
    """A check with GNOME's default settings; gives (check, world)."""
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    return make(module, world), world


def text(label):
    return label.told("set_label")[-1][0]


def ready(made, **changes):
    made.heard({"ready": True, "touchpads": [{**PAD, **changes}], "mice": 0})


def found(world):
    return [(level, part.english, words.english) for level, part, words, _why in world.results]


@pytest.mark.parametrize(("changed", "expected"), [
    ({}, ["tap=on", "tap-map=default", "drag=on", "click=fingers", "two-finger=on", "edge=off", "left-handed=off",
          "middle=off", "send-events=enabled"]),
    ({"left-handed": "left", "click-method": "areas", "tap-to-click": False},
     ["tap=off", "tap-map=default", "drag=on", "click=areas", "two-finger=on", "edge=off", "left-handed=on",
      "middle=off", "send-events=enabled"])])
def test_gnome_settings_become_the_helpers_arguments(module, changed, expected):
    assert module.arguments(Settings({**DEFAULTS, **changed}), Settings(RIGHT_HANDED)) == expected


@pytest.mark.parametrize(("touchpad_hand", "mouse_left", "left_handed"), [
    ("mouse", True, "on"), ("mouse", False, "off"), ("right", True, "off"), ("left", False, "on")])
def test_left_handed_follows_the_mouse_unless_the_touchpad_has_its_own(module, touchpad_hand, mouse_left, left_handed):
    given = module.arguments(Settings({**DEFAULTS, "left-handed": touchpad_hand}),
                             Settings({"left-handed": mouse_left}))
    assert f"left-handed={left_handed}" in given


def sentences(step):
    picture, said = step
    return picture, [str(sentence) for sentence in said]


@pytest.mark.parametrize(("changes", "picture", "said"), [
    ({}, "tap1", ["Tap the touchpad once with one finger.",
                  "Or press the middle of it down with one finger until it clicks."]),
    ({"tap": False}, "press1", ["Press the middle of the touchpad down with one finger until it clicks."]),
    ({"clickpad": False}, "tap1", ["Tap the touchpad once with one finger.", "Or press the left button below it."]),
    ({"clickpad": False, "tap": False}, "button-left", ["Press the left button below the touchpad."]),
    ({"clickpad": False, "tap": False, "left-handed": True}, "button-right",
     ["Press the right button below the touchpad."])])
def test_the_left_click_step_asks_for_what_the_settings_make_a_left_click(module, changes, picture, said):
    assert sentences(module.left_step({**PAD, **changes})) == (picture, said)


@pytest.mark.parametrize(("changes", "picture", "said"), [
    ({}, "tap2", ["Tap the touchpad with two fingers at the same time.",
                  "Or press it down with two fingers until it clicks."]),
    ({"tap": False}, "press2", ["Press the touchpad down with two fingers until it clicks."]),
    ({"tap": False, "click": "areas"}, "corner-right",
     ["Press down the bottom-right corner of the touchpad until it clicks."]),
    ({"tap": False, "click": "areas", "left-handed": True}, "corner-left",
     ["Press down the bottom-left corner of the touchpad until it clicks."]),
    ({"click": "areas", "left-handed": True}, "tap2", ["Tap the touchpad with two fingers at the same time.",
                                                        "Or press down its bottom-left corner until it clicks."]),
    ({"tap": False, "clickpad": False}, "button-right", ["Press the right button below the touchpad."]),
    ({"tap": False, "clickpad": False, "left-handed": True}, "button-left",
     ["Press the left button below the touchpad."]),
    ({"tap-map": "lmr"}, "press2", ["Press the touchpad down with two fingers until it clicks."]),
    ({"tap-fingers": 1}, "press2", ["Press the touchpad down with two fingers until it clicks."])])
def test_the_right_click_step_asks_for_what_the_settings_make_a_right_click(module, changes, picture, said):
    assert sentences(module.right_step({**PAD, **changes})) == (picture, said)


@pytest.mark.parametrize(("changes", "said"), [
    ({"tap": False, "click": "none"}, "Not tested: this touchpad's settings give it no right click."),
    ({"tap-fingers": 1, "click": "none"}, "Not tested: this touchpad's settings give it no right click."),
    ({"tap-map": "lmr", "click": "none"},
     "Not tested: right click is set to a three-finger tap, which this test doesn't ask for.")])
def test_settings_that_give_no_right_click_step_leave_it_out_with_the_reason(module, changes, said):
    assert module.right_step({**PAD, **changes}) is None
    _part, wanted, _picture, reason = module.plan({**PAD, **changes})[1]
    assert (wanted, reason) == (None, said)


def test_a_touchpad_that_cant_scroll_with_two_fingers_says_so_not_that_settings_switched_it_off(module):
    _part, wanted, _picture, reason = module.plan({**PAD, "scroll": "none"}, ["two-finger=on", "edge=off"])[2]
    assert (wanted, reason) == (None, "Not tested: this touchpad can't scroll with two fingers, and edge scrolling "
                                      "is off in Settings.")
    assert module.plan({**PAD, "scroll": "none"}, ["two-finger=off"])[2][3] == (
        "Not tested: scrolling is switched off in Settings.")


@pytest.mark.parametrize(("scroll", "expected"), [
    ("two-finger", ("slide2", ["Put two fingers on the touchpad and slide them up and down."])),
    ("edge", ("edge", ["Slide one finger up and down along the right edge of the touchpad."])), ("none", None)])
def test_the_scrolling_step_follows_the_scroll_setting(module, scroll, expected):
    step = module.scroll_step({**PAD, "scroll": scroll})
    assert (sentences(step) if step else None) == expected


def test_the_helper_runs_as_root_with_gnomes_settings(check):
    _made, world = check
    argv, = world.started
    assert argv[:2] == ["pkexec", "/usr/libexec/evenkeel-os-touchpad-test"]
    assert "click=fingers" in argv and "tap=on" in argv


def test_each_step_shows_its_picture_and_what_to_do_and_waits(check):
    made, _world = check
    ready(made)
    assert text(made.title) == "Touchpad, step 1 of 3: Left click."
    assert made.picture.kind == "tap1"
    assert text(made.how) == ("Tap the touchpad once with one finger. Or press the middle of it down with one finger "
                              "until it clicks.")
    assert text(made.status) == "Waiting. Nothing sensed from the touchpad yet."
    assert made.keys.kwargs["label"] == ("Press the space bar if this isn't working. Press Esc to skip the touchpad "
                                         "test.")
    assert made.pointer.kwargs["label"].startswith("Keep the pointer inside this window")


def test_a_touch_says_the_touchpad_feels_it_and_something_else_says_so(check):
    made, world = check
    ready(made)
    made.heard({"sensed": "touch"})
    assert text(made.status) == "The touchpad feels your finger."
    made.heard({"sensed": "right"})
    assert text(made.status) == "That was a right click, not what this step asks for."
    assert made.status.told("set_css_classes")[-1] == (["heading", "warning"],)
    made.heard({"sensed": "touch"})             # a touch after that doesn't hide what was said
    assert text(made.status) == "That was a right click, not what this step asks for."
    assert world.timers == [] and world.results is None        # still waiting: only its own action ends a step


def test_the_wanted_action_passes_the_step_then_the_next_follows(check):
    made, world = check
    ready(made)
    made.heard({"sensed": "left"})
    assert text(made.status) == "Sensed. It works."
    assert made.status.told("set_css_classes")[-1] == (["heading", "success"],)
    made.heard({"sensed": "right"})             # during the pause: not yet the right-click step
    (ms, next_step), = world.timers
    assert ms == type(made).__init__.__globals__["PAUSE"]         # "Sensed. It works." stays a moment
    next_step()
    assert text(made.title) == "Touchpad, step 2 of 3: Right click."
    assert made.picture.kind == "tap2"
    made.heard({"sensed": "right"})
    world.timers[-1][1]()
    made.heard({"sensed": "scroll"})
    world.timers[-1][1]()
    assert found(world) == [("good", part, "Works after waking up.") for part in ("Left click", "Right click",
                                                                                  "Scrolling")]
    assert world.closed == [True]                   # the helper stops when its input closes


def test_without_a_wake_up_the_results_dont_mention_waking_up(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    made = make(module, world, after_sleep=False)
    ready(made, scroll="none")
    made.heard({"sensed": "left"})
    world.timers[-1][1]()
    made.not_working()
    assert found(world)[:2] == [("good", "Left click", "Works."), ("bad", "Right click", "Didn't work.")]


def test_the_space_bar_marks_a_step_as_not_working(check):
    made, world = check
    ready(made, scroll="none")
    made.not_working()
    assert text(made.title) == "Touchpad, step 2 of 2: Right click."
    made.not_working()
    assert found(world) == [("bad", "Left click", "Didn't work after waking up."),
                            ("bad", "Right click", "Didn't work after waking up."),
                            ("skipped", "Scrolling", "Not tested: this touchpad can't scroll with two fingers, and "
                                                     "edge scrolling is off in Settings.")]


def test_esc_skips_what_is_left_even_during_the_pause(check):
    made, world = check
    ready(made)
    made.heard({"sensed": "left"})
    made.skip()
    world.timers[-1][1]()                       # the pause ending after the skip changes nothing
    assert found(world) == [("good", "Left click", "Works after waking up."),
                            ("skipped", "Right click", "Not tested: you skipped it."),
                            ("skipped", "Scrolling", "Not tested: you skipped it.")]


def test_with_a_mouse_switching_the_touchpad_off_it_says_to_unplug_the_mouse(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    made = make(module, world, {"send-events": "disabled-on-external-mouse"})
    made.heard({"ready": True, "touchpads": [{**PAD, "off-with-mouse": True}], "mice": 1})
    assert text(made.status).startswith("The touchpad is switched off while a mouse is connected")
    made.heard({"sensed": "left"})              # unplugged: the touchpad senses again
    world.timers[-1][1]()
    assert text(made.status) == "Waiting. Nothing sensed from the touchpad yet."


def test_a_mouse_doesnt_matter_when_the_touchpad_stays_on(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    made = make(module, world)
    made.heard({"ready": True, "touchpads": [PAD], "mice": 1})
    assert text(made.status) == "Waiting. Nothing sensed from the touchpad yet."


def test_a_touchpad_switched_off_in_settings_isnt_tested_and_the_helper_isnt_run(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    made = make(module, world, {"send-events": "disabled"})
    assert world.started == []
    assert {(level, words) for level, _part, words in found(world)} == {
        ("skipped", "Not tested: the touchpad is switched off in Settings.")}
    assert made.finished


def test_no_touchpad_found_by_libinput_says_so(check):
    made, world = check
    made.heard({"ready": True, "touchpads": [], "mice": 0})
    assert {words for _level, _part, words in found(world)} == {"Not tested: no touchpad was found to test."}


@pytest.mark.parametrize(("started", "words"), [(False, "Not tested: the touchpad test couldn't start."),
                                                (True, "Not tested: the touchpad test stopped.")])
def test_a_helper_that_stops_says_why(check, started, words):
    made, world = check
    if started:
        ready(made)
    made.proc.get_stderr_pipe = lambda: types.SimpleNamespace(
        read_bytes=lambda _n, _c: types.SimpleNamespace(get_data=lambda: b"Not authorized\n"))
    made.ended()
    assert {(level, said, why) for level, _p, said, why in [(r[0], r[1], r[2].english, r[3]) for r in world.results]
            } == {("limited", words, "Not authorized")}


def test_only_json_objects_from_the_helper_count(module):
    assert module.parsed(json.dumps({"sensed": "left"})) == {"sensed": "left"}
    assert module.parsed("pkexec: some message") == {}
    assert module.parsed("[1, 2]") == {}


class Lines:
    """A stand-in for the helper's output: each read gives the next line, or None at the end."""

    def __init__(self, lines, error=None):
        self.lines, self.error, self.reads = list(lines), error, 0

    def read_line_async(self, _priority, _cancel, callback):
        self.reads += 1
        self.callback = callback

    def read_line_finish_utf8(self, _result):
        if self.error:
            raise self.error
        line = self.lines.pop(0) if self.lines else None
        return line, len(line or "")


def test_the_helpers_lines_are_read_one_after_another_until_it_ends(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    stream = Lines([json.dumps({"ready": True, "touchpads": [PAD], "mice": 0}), "not json",
                    json.dumps({"sensed": "touch"})])
    module.toolkit.Gio.DataInputStream = lambda **_kwargs: stream
    made = make(module, world)
    assert stream.reads == 1
    lines = len(stream.lines)
    for _ in range(lines):
        made.got_line(stream, None)
    assert stream.reads == 1 + lines and text(made.status) == "The touchpad feels your finger."
    made.proc.get_stderr_pipe = lambda: types.SimpleNamespace(
        read_bytes=lambda _n, _c: types.SimpleNamespace(get_data=lambda: None))
    made.got_line(stream, None)                 # the end: it stopped before the steps were done
    assert {(r[0], r[2].english, r[3]) for r in world.results} == {
        ("limited", "Not tested: the touchpad test stopped.", "")}


def test_a_read_error_counts_as_the_helper_stopping(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    stream = Lines([], error=module.toolkit.GLib.Error())
    module.toolkit.Gio.DataInputStream = lambda **_kwargs: stream
    made = make(module, world)
    made.proc = None
    made.got_line(stream, None)
    assert {r[2].english for r in world.results} == {"Not tested: the touchpad test couldn't start."}
    made.ended()                                # once finished, a late end changes nothing
    assert len(world.results) == len(module.PARTS)


def test_a_helper_that_cant_be_started_says_why(module):
    world = types.SimpleNamespace(results=None, timers=[], started=[], closed=[])
    error = module.toolkit.GLib.Error()
    error.message = "pkexec is missing"

    def fail(_argv, _flags):
        raise error
    module.toolkit.GLib.timeout_add = lambda ms, call: world.timers.append((ms, call))
    module.toolkit.Gio.Subprocess.new = fail
    module.TouchpadCheck(Widget(), True, lambda found: setattr(world, "results", found),
                         (Settings(DEFAULTS), Settings(RIGHT_HANDED)))
    assert {(r[0], r[2].english, r[3]) for r in world.results} == {
        ("limited", "Not tested: the touchpad test couldn't start.", "pkexec is missing")}


def test_ending_twice_changes_nothing(check):
    made, world = check
    ready(made)
    made.skip()
    made.skip()
    made.finish()
    assert len(world.results) == len(made.steps) and world.closed == [True]
