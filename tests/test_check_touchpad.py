"""The GitHub touchpad check's own parts, with stand-ins for the virtual devices and the touchpad program."""
import contextlib
import importlib.util
import runpy
import os
import subprocess
import sys
import types

import pytest
from shell_stand_ins import BUILD_FILES, REAL_POPEN

CODES = {"EV_KEY": 1, "EV_ABS": 3, "EV_REL": 2, "BTN_LEFT": 272, "BTN_RIGHT": 273, "BTN_MIDDLE": 274,
         "BTN_TOOL_FINGER": 325, "BTN_TOOL_DOUBLETAP": 333, "BTN_TOOL_TRIPLETAP": 334, "BTN_TOUCH": 330,
         "ABS_X": 0, "ABS_Y": 1, "ABS_MT_SLOT": 47, "ABS_MT_POSITION_X": 53, "ABS_MT_POSITION_Y": 54,
         "ABS_MT_TRACKING_ID": 57, "INPUT_PROP_POINTER": 0, "INPUT_PROP_BUTTONPAD": 2, "BUS_I8042": 17,
         "BUS_USB": 3, "REL_X": 0, "REL_Y": 1, "REL_WHEEL": 8}


class Device(contextlib.ExitStack):
    """A stand-in for evdev's UInput: what it was made with and what's written to it."""

    made = []

    def __init__(self, events, **details):
        super().__init__()                      # with ... as device: gives the device back
        self.events, self.details, self.written = events, details, []
        self.device = types.SimpleNamespace(path=f"/dev/input/event{len(Device.made) + 20}")
        Device.made.append(self)

    def write(self, kind, code, value):
        self.written.append((kind, code, value))

    def syn(self):
        self.written.append("syn")


@pytest.fixture
def check(monkeypatch):
    evdev = types.ModuleType("evdev")
    evdev.AbsInfo = lambda *values: values
    evdev.UInput = Device
    evdev.ecodes = types.SimpleNamespace(**CODES)
    monkeypatch.setitem(sys.modules, "evdev", evdev)
    spec = importlib.util.spec_from_file_location("check_touchpad", BUILD_FILES / "check-touchpad.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.time, "sleep", lambda _seconds: None)
    Device.made.clear()
    return module


def touches(device):
    """Each frame's fingers down: the tracking ids given and the tool key on."""
    frames, frame = [], []
    for event in device.written:
        if event == "syn":
            frames.append(frame)
            frame = []
        else:
            frame.append(event)
    return frames


def test_a_clickpad_and_a_touchpad_with_buttons_are_made_as_the_kernel_drivers_make_them(check):
    check.touchpad()
    check.touchpad(check.BUTTONS)
    clickpad, buttons = Device.made
    assert clickpad.details["input_props"] == [CODES["INPUT_PROP_POINTER"], CODES["INPUT_PROP_BUTTONPAD"]]
    assert buttons.details["input_props"] == [CODES["INPUT_PROP_POINTER"]]
    assert CODES["BTN_RIGHT"] in buttons.events[CODES["EV_KEY"]]
    assert CODES["BTN_RIGHT"] not in clickpad.events[CODES["EV_KEY"]]
    axes = dict(clickpad.events[CODES["EV_ABS"]])
    assert axes[CODES["ABS_X"]][-1] == check.UNITS            # each axis has its resolution, as libinput wants
    check.mouse()
    assert Device.made[-1].details["bustype"] == CODES["BUS_USB"]


def test_a_two_finger_tap_puts_two_tracked_fingers_down_then_lifts_both(check):
    pad = check.touchpad()
    check.Fingers(pad).tap([check.CENTRE, check.BESIDE])
    down, up = touches(pad)
    assert (CODES["EV_ABS"], CODES["ABS_MT_TRACKING_ID"], 1) in down
    assert (CODES["EV_ABS"], CODES["ABS_MT_TRACKING_ID"], 2) in down
    assert (CODES["EV_KEY"], CODES["BTN_TOOL_DOUBLETAP"], 1) in down
    assert (CODES["EV_KEY"], CODES["BTN_TOUCH"], 1) in down
    assert up.count((CODES["EV_ABS"], CODES["ABS_MT_TRACKING_ID"], -1)) == len([check.CENTRE, check.BESIDE])
    assert (CODES["EV_KEY"], CODES["BTN_TOUCH"], 0) in up


def test_a_press_clicks_while_the_finger_is_down_and_a_slide_moves_it(check):
    pad = check.touchpad()
    fingers = check.Fingers(pad)
    check.act(fingers, ("press", [check.CORNER_RIGHT]))
    assert (CODES["EV_KEY"], CODES["BTN_LEFT"], 1) in pad.written
    pressed = pad.written.index((CODES["EV_KEY"], CODES["BTN_LEFT"], 1))
    assert (CODES["EV_ABS"], CODES["ABS_MT_TRACKING_ID"], -1) not in pad.written[:pressed]
    pad.written.clear()
    check.act(fingers, ("slide", [check.CENTRE]))
    places = [value for kind, code, value in (e for e in pad.written if e != "syn")
              if code == CODES["ABS_MT_POSITION_Y"]]
    assert places[0] < places[-1] and len(set(places)) > 1
    pad.written.clear()
    check.act(fingers, ("button", CODES["BTN_RIGHT"]))
    assert [event for event in pad.written if event != "syn"] == [(CODES["EV_KEY"], CODES["BTN_RIGHT"], 1),
                                                                  (CODES["EV_KEY"], CODES["BTN_RIGHT"], 0)]
    pad.written.clear()
    check.act(fingers, ("tap", [check.CENTRE]))
    assert (CODES["EV_KEY"], CODES["BTN_TOOL_FINGER"], 1) in pad.written


@pytest.fixture
def program(check, tmp_path, monkeypatch):
    """The check run against a stand-in touchpad program that prints the lines given (a real, small program)."""
    monkeypatch.setattr(subprocess, "Popen", REAL_POPEN)

    def with_lines(*lines, stays=True):
        script = tmp_path / "program.py"
        script.write_text("import sys\n" + "".join(f"print({line!r}, flush=True)\n" for line in lines)
                          + ("sys.stdin.read()\n" if stays else ""))
        check.HELPER = str(script)
        check.WAIT = 0.3
    return with_lines


def test_the_program_is_read_line_by_line_and_touch_lines_dont_count(check, program):
    program('{"ready": true, "touchpads": [], "mice": 0}\n{"sensed": "touch"}\n{"sensed": "left"}')
    started = check.HelperProgram({})
    assert started.ready == {"ready": True, "touchpads": [], "mice": 0}
    assert started.sensed() == ["left"]
    started.stop()


def test_a_program_that_doesnt_start_fails_the_check(check, program):
    program()
    with pytest.raises(SystemExit, match="the helper didn't start"):
        check.HelperProgram({})


def test_a_case_passes_only_when_every_action_senses_what_it_should(check, monkeypatch, capsys):
    sensed = iter([["left"], ["middle"]])
    stopped = []

    class Stand:
        def __init__(self, changed):
            self.ready = {"touchpads": [{"tap": True, "click": "fingers"}], "mice": 0}

        def sensed(self):
            return next(sensed)

        def stop(self):
            stopped.append(True)
    monkeypatch.setattr(check, "HelperProgram", Stand)
    monkeypatch.setattr(check, "settle", lambda _device: None)
    failures = check.run_case("Case", {}, check.CLICKPAD, {"tap": True, "click": "areas"},
                              [(check.TAP1, ["left"]), (check.TAP2, ["right"])])
    printed = capsys.readouterr().out
    assert "PASS  Case: tap" in printed and "FAIL  Case: tap" in printed
    assert failures == ["Case: click is 'fingers', not 'areas'",
                        "Case: ('tap', [(50, 30), (70, 30)]) sensed ['middle'], wanted ['right']"]
    assert stopped == [True]


def test_a_case_with_the_wrong_number_of_touchpads_fails(check, monkeypatch):
    class Stand:
        def __init__(self, changed):
            self.ready = {"touchpads": [], "mice": 0}

        def stop(self):
            pass
    monkeypatch.setattr(check, "HelperProgram", Stand)
    monkeypatch.setattr(check, "settle", lambda _device: None)
    assert check.run_case("Case", {}, check.CLICKPAD, {}, []) == ["Case: the helper found 0 touchpads, not 1"]


def test_with_a_mouse_plugged_in_the_touchpad_must_go_quiet_only_when_set_to(check, monkeypatch, capsys):
    answers = {"disabled-on-external-mouse": (1, []), "enabled": (0, ["left"])}

    class Stand:
        def __init__(self, changed):
            mice, self.found = answers[changed["send-events"]]
            self.ready = {"mice": mice}

        def sensed(self):
            return self.found

        def stop(self):
            pass
    monkeypatch.setattr(check, "HelperProgram", Stand)
    monkeypatch.setattr(check, "settle", lambda _device: None)
    assert check.run_mouse_cases() == []
    answers["disabled-on-external-mouse"] = (1, ["left"])
    assert check.run_mouse_cases() == ["send-events disabled-on-external-mouse: mice 1, sensed ['left']"]
    assert capsys.readouterr().out.count("FAIL") == 1


def test_a_device_is_used_once_udev_has_its_data(check, monkeypatch, tmp_path):
    monkeypatch.setattr(check.os, "stat", lambda _path: types.SimpleNamespace(st_rdev=os.makedev(13, 70)))
    found, polls_before_udev = [], 2
    monkeypatch.setattr(check.os.path, "exists", lambda path: found.append(path) or len(found) > polls_before_udev)
    check.settle(Device({}))
    assert found[-1] == "/run/udev/data/c13:70"
    monkeypatch.setattr(check.os.path, "exists", lambda _path: False)
    with pytest.raises(SystemExit, match="udev never saw"):
        check.settle(Device({}))


def test_the_check_needs_uinput_and_fails_if_any_case_fails(check, monkeypatch, capsys):
    monkeypatch.setattr(check.os.path, "exists", lambda _path: False)
    assert check.main() == 1
    assert "uinput is missing" in capsys.readouterr().out
    monkeypatch.setattr(check.os.path, "exists", lambda _path: True)
    monkeypatch.setattr(check, "packages", lambda: "libinput-1.31.3")
    monkeypatch.setattr(check, "run_case", lambda *_case: [])
    monkeypatch.setattr(check, "run_mouse_cases", list)
    assert check.main() == 0
    assert capsys.readouterr().out.endswith("Touchpad check: every case passed\n")
    monkeypatch.setattr(check, "run_mouse_cases", lambda: ["one"])
    assert check.main() == 1
    assert "Touchpad check: FAILED one" in capsys.readouterr().out


def test_the_versions_tested_come_from_rpm(check, monkeypatch):
    monkeypatch.setattr(check.subprocess, "run", lambda *_a, **_k: types.SimpleNamespace(
        stdout="libinput-1.31.3-2.fc45.x86_64\npython3-evdev-1.9.2-1.fc45.x86_64\n"))
    assert check.packages() == "libinput-1.31.3-2.fc45.x86_64, python3-evdev-1.9.2-1.fc45.x86_64"
    monkeypatch.setattr(check.subprocess, "run", lambda *_a, **_k: types.SimpleNamespace(stdout=""))
    assert check.packages() == "(versions unknown)"


def test_a_program_that_stops_early_senses_nothing_more(check, program):
    program('{"ready": true, "touchpads": [], "mice": 0}', stays=False)
    started = check.HelperProgram({})
    assert started.sensed() == []
    started.stop()


def test_run_as_a_program_it_exits_with_mains_answer(monkeypatch, check):
    monkeypatch.setattr(os.path, "exists", lambda _path: False)
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(BUILD_FILES / "check-touchpad.py"), run_name="__main__")
    assert stopped.value.code == 1
