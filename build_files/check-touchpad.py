#!/usr/bin/python3
"""Checks the touchpad test's helper with real libinput: taps, presses and slides on virtual touchpads (uinput)."""
import json
import os
import select
import subprocess
import sys
import time

from evdev import AbsInfo, UInput, ecodes as e

HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "iso", "src", "evenkeel-os-touchpad-test")
UNITS = 40                      # touchpad units per millimetre (its resolution)
WIDE, HIGH = 100, 60            # the virtual touchpad's size in millimetres
DEFAULTS = {"tap": "on", "tap-map": "default", "drag": "on", "click": "fingers", "two-finger": "on", "edge": "off",
            "left-handed": "off", "middle": "off", "send-events": "enabled"}       # GNOME's own defaults
CENTRE, BESIDE = (50, 30), (70, 30)     # millimetres: one finger, and a second one beside it
# Corners: inside the bottom 9 mm (the button areas) but off the side 8 mm where libinput ignores palms.
CORNER_RIGHT, CORNER_LEFT, RIGHT_EDGE = (85, 56), (15, 56), (97, 30)
CLICKPAD, BUTTONS = "clickpad", "buttons"     # the two kinds of touchpad
WAIT = 1.5                      # seconds to let libinput decide (a tap waits for a possible double tap)


def touchpad(kind=CLICKPAD):
    """A virtual touchpad: a clickpad (the whole pad presses down) or one with left and right buttons below it."""
    clickpad = kind == CLICKPAD
    keys = [e.BTN_LEFT, e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP, e.BTN_TOOL_TRIPLETAP, e.BTN_TOUCH]
    if not clickpad:
        keys.append(e.BTN_RIGHT)
    axes = [(e.ABS_X, AbsInfo(0, 0, WIDE * UNITS, 0, 0, UNITS)), (e.ABS_Y, AbsInfo(0, 0, HIGH * UNITS, 0, 0, UNITS)),
            (e.ABS_MT_SLOT, AbsInfo(0, 0, 4, 0, 0, 0)),
            (e.ABS_MT_POSITION_X, AbsInfo(0, 0, WIDE * UNITS, 0, 0, UNITS)),
            (e.ABS_MT_POSITION_Y, AbsInfo(0, 0, HIGH * UNITS, 0, 0, UNITS)),
            (e.ABS_MT_TRACKING_ID, AbsInfo(0, 0, 65535, 0, 0, 0))]
    props = [e.INPUT_PROP_POINTER] + ([e.INPUT_PROP_BUTTONPAD] if clickpad else [])
    return UInput({e.EV_KEY: keys, e.EV_ABS: axes}, name="EvenKeelOS check touchpad", vendor=0x1234,
                  product=0x5678, bustype=e.BUS_I8042, input_props=props)


def mouse():
    return UInput({e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE], e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL]},
                  name="EvenKeelOS check mouse", vendor=0x1234, product=0x5679, bustype=e.BUS_USB)


class Fingers:
    """Puts fingers on a virtual touchpad, frame by frame, like the kernel driver of a real one."""

    TOOLS = {1: e.BTN_TOOL_FINGER, 2: e.BTN_TOOL_DOUBLETAP, 3: e.BTN_TOOL_TRIPLETAP}

    def __init__(self, pad):
        self.pad, self.down, self.next_id = pad, {}, 1

    def frame(self, places):
        """One moment: each finger's place in millimetres (fingers missing from places are lifted)."""
        for slot in sorted(set(self.down) | set(range(len(places)))):
            self.pad.write(e.EV_ABS, e.ABS_MT_SLOT, slot)
            if slot < len(places):
                if slot not in self.down:
                    self.pad.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, self.next_id)
                    self.next_id += 1
                x, y = places[slot]
                self.pad.write(e.EV_ABS, e.ABS_MT_POSITION_X, round(x * UNITS))
                self.pad.write(e.EV_ABS, e.ABS_MT_POSITION_Y, round(y * UNITS))
                self.down[slot] = places[slot]
            elif slot in self.down:
                self.pad.write(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
                del self.down[slot]
        for count, tool in self.TOOLS.items():
            self.pad.write(e.EV_KEY, tool, 1 if len(places) == count else 0)
        self.pad.write(e.EV_KEY, e.BTN_TOUCH, 1 if places else 0)
        if places:
            self.pad.write(e.EV_ABS, e.ABS_X, round(places[0][0] * UNITS))
            self.pad.write(e.EV_ABS, e.ABS_Y, round(places[0][1] * UNITS))
        self.pad.syn()
        time.sleep(0.012)

    def button(self, code, state):
        self.pad.write(e.EV_KEY, code, state)
        self.pad.syn()
        time.sleep(0.012)

    def tap(self, places):
        self.frame(places)
        time.sleep(0.04)
        self.frame([])

    def press(self, places, code=e.BTN_LEFT):
        """Fingers down, the pad (or a button) pressed and let go, fingers up."""
        self.frame(places)
        for _ in range(3):
            self.frame(places)
        self.click(code)
        self.frame([])

    def click(self, code):
        """A button pressed and let go and nothing else: a button below the touchpad needs no finger on it."""
        self.button(code, 1)
        time.sleep(0.05)
        self.button(code, 0)

    def slide(self, places, millimetres=20, steps=30):
        """Fingers slide down together, then lift."""
        for step in range(steps + 1):
            self.frame([(x, y - millimetres / 2 + millimetres * step / steps) for x, y in places])
        self.frame([])


class HelperProgram:
    """The touchpad test's helper, run with these settings, and what it prints."""

    def __init__(self, changed):
        wanted = {**DEFAULTS, **changed}
        self.proc = subprocess.Popen([sys.executable, HELPER, *(f"{k}={v}" for k, v in wanted.items())],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.waiting = b""              # what's been read but isn't a whole line yet
        self.ready = self.next_line(10)
        if not self.ready or not self.ready.get("ready"):
            raise SystemExit(f"Touchpad check: FAILED, the helper didn't start: {self.ready}")

    def next_line(self, seconds):
        """The next line it printed, read straight from the pipe so no line waits unseen in a buffer."""
        end = time.monotonic() + seconds
        while b"\n" not in self.waiting:
            left = end - time.monotonic()
            readable, _w, _x = select.select([self.proc.stdout.fileno()], [], [], max(left, 0))
            if not readable:
                return None
            chunk = os.read(self.proc.stdout.fileno(), 4096)
            if not chunk:
                return None
            self.waiting += chunk
        line, self.waiting = self.waiting.split(b"\n", 1)
        return json.loads(line)

    def sensed(self):
        """Everything sensed in the last WAIT seconds but the touch lines."""
        found, end = [], time.monotonic() + WAIT
        while (left := end - time.monotonic()) > 0:
            line = self.next_line(left)
            if line and line.get("sensed") not in (None, "touch"):
                found.append(line["sensed"])
        return found

    def stop(self):
        self.proc.stdin.close()
        self.proc.wait(10)


def settle(device):
    """Waits until udev has looked at the new device (the helper finds touchpads in the udev database)."""
    number = os.stat(device.device.path).st_rdev
    data = f"/run/udev/data/c{os.major(number)}:{os.minor(number)}"
    for _ in range(100):
        if os.path.exists(data):
            time.sleep(0.3)
            return
        time.sleep(0.1)
    raise SystemExit(f"Touchpad check: FAILED, udev never saw {device.device.path}")


# Each case: name, settings changed from GNOME's defaults, kind of touchpad, its description, (action, sensed).
TAP1, TAP2 = ("tap", [CENTRE]), ("tap", [CENTRE, BESIDE])
CASES = [
    ("GNOME's defaults", {}, CLICKPAD, {"tap": True, "click": "fingers", "scroll": "two-finger", "clickpad": True},
     [(TAP1, ["left"]), (TAP2, ["right"]), (("press", [CENTRE]), ["left"]), (("press", [CENTRE, BESIDE]), ["right"]),
      (("slide", [CENTRE, BESIDE]), ["scroll"])]),
    ("Tap to Click off", {"tap": "off"}, CLICKPAD, {"tap": False},
     [(TAP1, []), (TAP2, []), (("press", [CENTRE]), ["left"])]),
    ("Corner Push", {"click": "areas"}, CLICKPAD, {"click": "areas"},
     [(("press", [CORNER_RIGHT]), ["right"]), (("press", [CENTRE]), ["left"]), (TAP2, ["right"])]),
    ("Corner Push, left-handed", {"click": "areas", "left-handed": "on"}, CLICKPAD, {"left-handed": True},
     [(("press", [CORNER_LEFT]), ["right"]), (("press", [CORNER_RIGHT]), ["left"]), (TAP1, ["left"]),
      (TAP2, ["right"])]),
    ("Two Finger Push, left-handed", {"left-handed": "on"}, CLICKPAD, {"left-handed": True},
     [(("press", [CENTRE, BESIDE]), ["right"]), (("press", [CENTRE]), ["left"])]),
    ("Edge scrolling", {"two-finger": "off", "edge": "on"}, CLICKPAD, {"scroll": "edge"},
     [(("slide", [RIGHT_EDGE]), ["scroll"]), (("slide", [CENTRE, BESIDE]), [])]),
    ("Scrolling off", {"two-finger": "off", "edge": "off"}, CLICKPAD, {"scroll": "none"},
     [(("slide", [CENTRE, BESIDE]), [])]),
    ("Click method none", {"click": "none"}, CLICKPAD, {"click": "none"},
     [(("press", [CORNER_RIGHT]), ["left"]), (("press", [CENTRE, BESIDE]), ["left"])]),
    ("Tap button map left-middle-right", {"tap-map": "lmr"}, CLICKPAD, {"tap-map": "lmr"}, [(TAP2, ["middle"])]),
    ("Buttons below the touchpad", {}, BUTTONS, {"clickpad": False},
     [(("button", e.BTN_RIGHT), ["right"]), (("button", e.BTN_LEFT), ["left"]), (TAP1, ["left"])]),
    ("Buttons below the touchpad, left-handed", {"left-handed": "on"}, BUTTONS, {"left-handed": True},
     [(("button", e.BTN_RIGHT), ["left"]), (("button", e.BTN_LEFT), ["right"])]),
]


def act(fingers, action):
    kind, what = action
    if kind == "tap":
        fingers.tap(what)
    elif kind == "press":
        fingers.press(what)
    elif kind == "slide":
        fingers.slide(what)
    else:
        fingers.click(what)


def run_case(name, changed, kind, described, steps):
    failures = []
    with touchpad(kind) as pad:
        settle(pad)
        program = HelperProgram(changed)
        try:
            pads = program.ready["touchpads"]
            if len(pads) != 1:
                return [f"{name}: the helper found {len(pads)} touchpads, not 1"]
            for key, value in described.items():
                if pads[0].get(key) != value:
                    failures.append(f"{name}: {key} is {pads[0].get(key)!r}, not {value!r}")
            fingers = Fingers(pad)
            for action, wanted in steps:
                act(fingers, action)
                got = program.sensed()
                verdict = "PASS" if got == wanted else "FAIL"
                print(f"Touchpad check: {verdict}  {name}: {action[0]} {action[1]} -> sensed {got or 'nothing'}"
                      f" (wanted {wanted or 'nothing'})", flush=True)
                if got != wanted:
                    failures.append(f"{name}: {action} sensed {got}, wanted {wanted}")
        finally:
            program.stop()
    return failures


def run_mouse_cases():
    """The touchpad switched off while a mouse is plugged in: nothing sensed with one, taps sensed without."""
    failures = []
    with touchpad() as pad, mouse() as plugged:
        settle(pad)
        settle(plugged)
        for mode, mice, wanted in (("disabled-on-external-mouse", 1, []), ("enabled", 0, ["left"])):
            program = HelperProgram({"send-events": mode})
            try:
                Fingers(pad).tap([CENTRE])
                got = program.sensed()
                ok = got == wanted and program.ready["mice"] == mice
                print(f"Touchpad check: {'PASS' if ok else 'FAIL'}  send-events {mode} with a mouse plugged in: "
                      f"mice {program.ready['mice']}, tap -> sensed {got or 'nothing'} (wanted {wanted or 'nothing'})",
                      flush=True)
                if not ok:
                    failures.append(f"send-events {mode}: mice {program.ready['mice']}, sensed {got}")
            finally:
                program.stop()
    return failures


def main():
    if not os.path.exists("/dev/uinput"):
        print("Touchpad check: FAILED, /dev/uinput is missing (load the uinput module)")
        return 1
    print(f"Touchpad check: testing with {packages()}", flush=True)
    failures = []
    for case in CASES:
        failures += run_case(*case)
    failures += run_mouse_cases()
    for failure in failures:
        print(f"Touchpad check: FAILED {failure}")
    print(f"Touchpad check: {'every case passed' if not failures else f'{len(failures)} failed'}")
    return 1 if failures else 0


def packages():
    """The libinput and python-evdev versions this runs with."""
    result = subprocess.run(["rpm", "-q", "libinput", "python3-evdev"], capture_output=True, text=True, check=False)
    return ", ".join(result.stdout.split()) or "(versions unknown)"


if __name__ == "__main__":
    sys.exit(main())
