"""The touchpad test's root program: its settings, the devices it reads, mutter's way of applying GNOME's settings."""
import errno
import importlib.machinery
import importlib.util
import json
import os
import runpy
import shutil
import sys

import pytest
from conftest import ISO_SRC

SEND_EXTERNAL_MOUSE, USAGE_ERROR = 2, 2
DEFAULTS = {"tap": "on", "tap-map": "default", "drag": "on", "click": "fingers", "two-finger": "on", "edge": "off",
            "left-handed": "off", "middle": "off", "send-events": "enabled"}


@pytest.fixture
def program():
    loader = importlib.machinery.SourceFileLoader("touchpad_helper", str(ISO_SRC / "evenkeel-os-touchpad-test"))
    spec = importlib.util.spec_from_loader("touchpad_helper", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class Libinput:
    """A stand-in for libinput's config functions on one touchpad, noting each call that changes something."""

    def __init__(self, **changed):
        has = {"fingers": 3, "clicks": 3, "scrolls": 3, "left_handed": True, "middle": True, "default_click": 1,
               "default_map": 0, "internal": True, **changed}
        self.fingers, self.clicks, self.scrolls = has["fingers"], has["clicks"], has["scrolls"]
        self.has_left_handed, self.has_middle = has["left_handed"], has["middle"]
        self.default_click, self.default_map, self.internal = has["default_click"], has["default_map"], has["internal"]
        scrolls, default_map, default_click = self.scrolls, self.default_map, self.default_click
        self.state = {"tap": 0, "map": default_map, "click": default_click, "scroll": 1 if scrolls & 1 else 2,
                      "left-handed": 0, "send-events": 0}
        self.calls = []

    def note(self, name, value, key=None):
        self.calls.append((name, value))
        if key:
            self.state[key] = value
        return 0

    def libinput_device_config_left_handed_is_available(self, _d):
        return self.has_left_handed

    def libinput_device_config_left_handed_set(self, _d, value):
        return self.note("left-handed", int(value), "left-handed")

    def libinput_device_config_left_handed_get(self, _d):
        return self.state["left-handed"]

    def libinput_device_config_tap_get_finger_count(self, _d):
        return self.fingers

    def libinput_device_config_tap_set_enabled(self, _d, value):
        return self.note("tap", value, "tap")

    def libinput_device_config_tap_get_enabled(self, _d):
        return self.state["tap"]

    def libinput_device_config_tap_get_default_button_map(self, _d):
        return self.default_map

    def libinput_device_config_tap_set_button_map(self, _d, value):
        return self.note("map", value, "map")

    def libinput_device_config_tap_get_button_map(self, _d):
        return self.state["map"]

    def libinput_device_config_tap_set_drag_enabled(self, _d, value):
        return self.note("drag", value)

    def libinput_device_config_send_events_set_mode(self, _d, value):
        if value == SEND_EXTERNAL_MOUSE and not self.internal:
            self.calls.append(("send-events refused", value))     # only built-in touchpads switch off for a mouse
            return 1
        return self.note("send-events", value, "send-events")

    def libinput_device_config_send_events_get_mode(self, _d):
        return self.state["send-events"]

    def libinput_device_config_scroll_get_methods(self, _d):
        return self.scrolls

    def libinput_device_config_scroll_get_method(self, _d):
        return self.state["scroll"]

    def libinput_device_config_scroll_set_method(self, _d, value):
        if value not in (0, 1, 2) or (value and not value & self.scrolls):
            self.calls.append(("scroll refused", value))      # libinput takes one method it has, or none
            return 1
        return self.note("scroll", value, "scroll")

    def libinput_device_config_click_get_methods(self, _d):
        return self.clicks

    def libinput_device_config_click_get_default_method(self, _d):
        return self.default_click

    def libinput_device_config_click_set_method(self, _d, value):
        if value and not value & self.clicks:
            self.calls.append(("click refused", value))
            return 1
        return self.note("click", value, "click")

    def libinput_device_config_click_get_method(self, _d):
        return self.state["click"]

    def libinput_device_config_middle_emulation_is_available(self, _d):
        return self.has_middle

    def libinput_device_config_middle_emulation_set_enabled(self, _d, value):
        return self.note("middle", value)

    def libinput_device_get_name(self, _d):
        return b"Test touchpad"


def test_settings_need_every_key_once_with_a_value_it_takes(program):
    arguments = [f"{key}={value}" for key, value in DEFAULTS.items()]
    assert program.settings(arguments) == DEFAULTS
    for wrong in (arguments[:-1], [*arguments, "tap=on"], [*arguments[:-1], "send-events=maybe"],
                  [*arguments[:-1], "rm=-rf"], [*arguments[:-1], "send-events"]):
        with pytest.raises(ValueError, match="usage"):
            program.settings(wrong)


def test_gnomes_defaults_on_a_clickpad_in_mutters_order(program):
    lib = Libinput()
    program.apply(lib, 1, DEFAULTS)
    assert lib.calls == [("left-handed", 0), ("tap", 1), ("map", 0), ("drag", 1), ("send-events", 0),
                         ("scroll", 1), ("scroll", 1), ("scroll", 1), ("click", 2), ("middle", 0)]
    assert program.described(lib, 1) == {"name": "Test touchpad", "tap-fingers": 3, "off-with-mouse": False,
                                         "clickpad": True, "tap": True, "tap-map": "lrm", "click": "fingers",
                                         "scroll": "two-finger", "left-handed": False}


@pytest.mark.parametrize(("changes", "described"), [
    ({"tap": "off"}, {"tap": False}),
    ({"click": "areas"}, {"click": "areas"}),
    ({"click": "none"}, {"click": "none"}),
    ({"click": "default"}, {"click": "areas"}),                 # this touchpad's own default
    ({"tap-map": "lmr"}, {"tap-map": "lmr"}),
    ({"left-handed": "on"}, {"left-handed": True}),
    ({"two-finger": "off", "edge": "on"}, {"scroll": "edge"}),
    ({"two-finger": "off", "edge": "off"}, {"scroll": "none"}),
    ({"two-finger": "on", "edge": "on"}, {"scroll": "two-finger"})])    # both on: two-finger wins, as in mutter
def test_each_setting_changes_how_the_touchpad_is_described(program, changes, described):
    lib = Libinput()
    program.apply(lib, 1, {**DEFAULTS, **changes})
    got = program.described(lib, 1)
    assert {key: got[key] for key in described} == described


def test_a_touchpad_with_buttons_below_it_keeps_no_click_method(program):
    lib = Libinput(clicks=0, default_click=0)
    program.apply(lib, 1, DEFAULTS)
    assert ("click refused", 2) in lib.calls
    assert program.described(lib, 1)["clickpad"] is False
    assert program.described(lib, 1)["click"] == "none"


def test_a_touchpad_without_tapping_or_two_fingers_isnt_set_up_for_them(program):
    lib = Libinput(fingers=0, scrolls=2, left_handed=False, middle=False)
    program.apply(lib, 1, {**DEFAULTS, "left-handed": "on", "middle": "on"})
    names = [name for name, _value in lib.calls]
    assert not {"tap", "map", "drag", "left-handed", "middle"} & set(names)
    assert program.described(lib, 1)["tap"] is False
    assert program.described(lib, 1)["scroll"] == "none"     # as in mutter: edge scrolling is off unless it's set on


def test_without_two_fingers_edge_scrolling_set_on_is_used(program):
    lib = Libinput(scrolls=2)
    program.apply(lib, 1, {**DEFAULTS, "edge": "on"})
    assert program.described(lib, 1)["scroll"] == "edge"


def test_send_events_modes_are_libinputs(program):
    for mode, value in (("enabled", 0), ("disabled", 1), ("disabled-on-external-mouse", 2)):
        lib = Libinput()
        program.apply(lib, 1, {**DEFAULTS, "send-events": mode})
        assert ("send-events", value) in lib.calls
    assert program.described(lib, 1)["off-with-mouse"] is True


def test_a_plugged_in_touchpad_doesnt_switch_off_for_a_mouse(program):
    lib = Libinput(internal=False)
    program.apply(lib, 1, {**DEFAULTS, "send-events": "disabled-on-external-mouse"})
    assert program.described(lib, 1)["off-with-mouse"] is False


@pytest.fixture
def machine(tmp_path, program, monkeypatch):
    """Input device files, their udev data and their bus, in a temporary folder."""
    folders = {name: tmp_path / name for name in ("input", "udev", "sys")}
    for folder in folders.values():
        folder.mkdir()
    numbers = {}

    def put(name, properties, bus=0x11):
        (folders["input"] / name).write_text("")
        minor = 64 + len(numbers)
        numbers[str(folders["input"] / name)] = minor
        (folders["udev"] / f"c13:{minor}").write_text("".join(f"E:{key}={value}\n" for key, value in
                                                             properties.items()) + "G:seat\n")
        (folders["sys"] / name / "device" / "id").mkdir(parents=True)
        (folders["sys"] / name / "device" / "id" / "bustype").write_text(f"{bus:04x}\n")
    real_stat = os.stat
    monkeypatch.setattr(program.os, "stat", lambda path: type("S", (), {"st_rdev": os.makedev(13, numbers[path])})
                        if path in numbers else real_stat(path))
    yield put, {key: str(value) for key, value in folders.items()}
    shutil.rmtree(tmp_path)


def test_the_touchpads_are_found_from_udev_and_only_plugged_in_mice_when_asked(program, machine):
    put, folders = machine
    put("event3", {"ID_INPUT": "1", "ID_INPUT_TOUCHPAD": "1"})
    put("event4", {"ID_INPUT": "1", "ID_INPUT_KEY": "1", "ID_INPUT_KEYBOARD": "1"})
    put("event5", {"ID_INPUT": "1", "ID_INPUT_MOUSE": "1"}, bus=0x03)               # a USB mouse
    put("event6", {"ID_INPUT": "1", "ID_INPUT_MOUSE": "1", "ID_INPUT_POINTINGSTICK": "1"}, bus=0x11)  # built in
    put("mouse0", {"ID_INPUT_MOUSE": "1"}, bus=0x03)
    found = program.devices(True, folders["input"], folders["udev"], folders["sys"])
    pad, mouse, stick = (f"{folders['input']}/{name}" for name in ("event3", "event5", "event6"))
    assert found == ([pad], [stick], [mouse])
    # The pointing stick is always read: a ThinkPad's buttons above the touchpad go through it, as in the desktop.
    assert program.devices(False, folders["input"], folders["udev"], folders["sys"]) == ([pad], [stick], [])
    assert program.plugged_in(f"{folders['input']}/event5", folders["sys"])
    assert not program.plugged_in(f"{folders['input']}/event6", folders["sys"])


class Events:
    """A stand-in for libinput events: each is (type, device, button, state, scroll value)."""

    def __init__(self, queue):
        self.queue = list(queue)

    def libinput_dispatch(self, _li):
        return 0

    def libinput_get_event(self, _li):
        return self.queue.pop(0) if self.queue else None

    def libinput_event_get_type(self, event):
        return event[0]

    def libinput_event_get_device(self, event):
        return event[1]

    def libinput_event_destroy(self, _event):
        return None

    def libinput_event_get_pointer_event(self, event):
        return event

    def libinput_event_pointer_get_button_state(self, event):
        return event[3]

    def libinput_event_pointer_get_button(self, event):
        return event[2]

    def libinput_event_pointer_has_axis(self, event, axis):
        return axis == 0 and event[4] is not None

    def libinput_event_pointer_get_scroll_value(self, event, _axis):
        return event[4]


def test_only_the_touchpads_presses_and_finger_scrolls_are_printed(program, capsys):
    pad, mouse = 7, 8
    events = Events([(402, pad, 0x110, 1, None), (402, pad, 0x110, 0, None), (402, mouse, 0x111, 1, None),
                     (402, pad, 0x111, 1, None), (402, pad, 0x112, 1, None), (405, pad, 0, 0, 0.0),
                     (405, pad, 0, 0, 3.5), (405, pad, 0, 0, 3.5), (404, pad, 0, 0, 15.0), (400, pad, 0, 0, None),
                     (400, pad, 0, 0, None)])
    reader = object.__new__(program.Reader)
    reader.lib, reader.li, reader.pads, reader.sticks, reader.last = events, 1, [pad], [], {}
    reader.read()
    printed = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert printed == [{"sensed": "left"}, {"sensed": "right"}, {"sensed": "middle"}, {"sensed": "scroll"},
                       {"sensed": "touch"}]     # releases, the mouse, a wheel and repeats within half a second: none


def test_it_stops_when_its_input_closes(program, capsys):
    reader = object.__new__(program.Reader)
    reader.lib, reader.li, reader.pads, reader.sticks, reader.last, reader.mice = Events([]), 1, [], [], {}, 0
    reader.lib.libinput_get_fd = lambda _li: read_end
    read_end, write_end = os.pipe()
    stdin_read, stdin_write = os.pipe()
    os.close(stdin_write)
    reader.watch(stdin_read)
    assert json.loads(capsys.readouterr().out) == {"ready": True, "touchpads": [], "mice": 0}
    for fd in (read_end, write_end, stdin_read):
        os.close(fd)


def test_wrong_arguments_print_the_usage_and_exit_2(program, capsys):
    assert program.main(["tap=on"]) == USAGE_ERROR
    assert capsys.readouterr().err.startswith("usage: evenkeel-os-touchpad-test tap=on|off")


def test_it_runs_against_this_machines_real_libinput_when_there_is_one(program, capsys, tmp_path, monkeypatch):
    if not any(os.path.exists(f"{folder}/libinput.so.10") for folder in ("/usr/lib64", "/usr/lib/x86_64-linux-gnu")):
        pytest.skip("no libinput here: GitHub's touchpad check runs it for real")
    lib = program.load()
    monkeypatch.setattr(program, "devices", lambda _mice: ([], [], []))
    reader = program.Reader(lib, DEFAULTS)
    stdin_read, stdin_write = os.pipe()
    os.close(stdin_write)
    reader.watch(stdin_read)
    os.close(stdin_read)
    assert json.loads(capsys.readouterr().out) == {"ready": True, "touchpads": [], "mice": 0}


def test_a_file_that_isnt_an_input_device_or_has_no_udev_data_has_no_properties(program, tmp_path, monkeypatch):
    plain = tmp_path / "event9"
    plain.write_text("")
    assert program.udev(str(plain), str(tmp_path)) == {}             # a plain file: not the input major
    monkeypatch.setattr(program.os, "stat", lambda _path: type("S", (), {"st_rdev": os.makedev(13, 99)}))
    assert program.udev(str(plain), str(tmp_path)) == {}             # no udev data for it
    assert program.bus("event9", str(tmp_path)) == 0                  # no bus in sysfs


class Context(Libinput):
    """A stand-in libinput with a context and devices: each path added is a device number, or 0 if refused."""

    def __init__(self, refused=(), context=1):
        super().__init__()
        self.refused, self.context, self.added = refused, context, []

    def libinput_path_create_context(self, _interface, _data):
        return self.context

    def libinput_path_add_device(self, _li, path):
        self.added.append(path.decode())
        return 0 if path.decode() in self.refused else len(self.added) + 100


def test_mice_are_added_before_the_touchpads_and_only_plugged_in_ones_are_counted(program, monkeypatch):
    lib = Context(refused=("/dev/input/event8",))
    monkeypatch.setattr(program, "devices", lambda _want: (["/dev/input/event3", "/dev/input/event8"],
                                                            ["/dev/input/event7"],
                                                            ["/dev/input/event5", "/dev/input/event6"]))
    monkeypatch.setattr(program, "plugged_in", lambda path: path.endswith("event5"))
    reader = program.Reader(lib, {**DEFAULTS, "send-events": "disabled-on-external-mouse"})
    assert lib.added == ["/dev/input/event5", "/dev/input/event6", "/dev/input/event7", "/dev/input/event3",
                         "/dev/input/event8"]
    assert (reader.mice, reader.sticks, reader.pads) == (1, [103], [104])     # event8 was refused, so it isn't read
    assert ("send-events", 2) in lib.calls


def test_libinput_opens_only_what_it_asks_for_and_a_failure_is_its_error_number(program, monkeypatch, tmp_path):
    monkeypatch.setattr(program, "devices", lambda _want: ([], [], []))
    reader = program.Reader(Context(), DEFAULTS)
    assert reader.interface.open_restricted(str(tmp_path / "missing").encode(), os.O_RDONLY, None) == -errno.ENOENT
    there = tmp_path / "there"
    there.write_text("x")
    fd = reader.interface.open_restricted(str(there).encode(), os.O_RDONLY, None)
    assert fd > 0
    reader.interface.close_restricted(fd, None)
    with pytest.raises(OSError, match="Bad file descriptor"):
        os.fstat(fd)


def test_without_a_libinput_context_it_says_it_couldnt_start(program, monkeypatch, capsys):
    monkeypatch.setattr(program, "load", lambda: Context(context=0))
    assert program.main([f"{key}={value}" for key, value in DEFAULTS.items()]) == 1
    assert capsys.readouterr().err == "The touchpad test couldn't start: libinput couldn't start\n"


def test_each_libinput_function_gets_its_argument_and_result_types(program, monkeypatch):
    class Library:
        """Stands in for ctypes.CDLL: one empty function for each name."""

        def __init__(self, path):
            self.path = path
            for name in program.FUNCTIONS:
                setattr(self, name, type(name, (), {})())

    monkeypatch.setattr(program.ctypes, "CDLL", Library)
    lib = program.load()
    assert lib.path == program.LIBINPUT
    added = lib.libinput_path_add_device
    assert added.restype is program.KINDS["p"] and added.argtypes == [program.KINDS["p"], program.KINDS["s"]]
    assert lib.libinput_event_destroy.restype is None


def test_the_build_check_loads_every_function(program, monkeypatch):
    loaded = []
    monkeypatch.setattr(program, "load", lambda: loaded.append(True))
    assert program.main(["--check"]) == 0 and loaded == [True]


def test_with_settings_it_watches_until_its_input_closes(program, monkeypatch):
    watched = []
    monkeypatch.setattr(program, "load", Context)
    monkeypatch.setattr(program, "devices", lambda _want: ([], [], []))

    def watch(reader):
        watched.append((reader.mice, reader.pads))
    monkeypatch.setattr(program.Reader, "watch", watch)
    assert program.main([f"{key}={value}" for key, value in DEFAULTS.items()]) == 0
    assert watched == [(0, [])]


def test_a_thinkpads_buttons_count_through_its_pointing_stick_but_not_the_stick_moving(program, capsys):
    pad, stick = 7, 9
    events = Events([(402, stick, 0x111, 1, None), (400, stick, 0, 0, None), (400, pad, 0, 0, None)])
    reader = object.__new__(program.Reader)
    reader.lib, reader.li, reader.pads, reader.sticks, reader.last = events, 1, [pad], [stick], {}
    reader.read()
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [{"sensed": "right"},
                                                                                   {"sensed": "touch"}]


def test_it_reads_libinput_whenever_libinput_has_something(program, capsys):
    events = Events([(402, 7, 0x110, 1, None)])
    reader = object.__new__(program.Reader)
    reader.lib, reader.li, reader.pads, reader.sticks, reader.last, reader.mice = events, 1, [7], [], {}, 0
    libinput_read, libinput_write = os.pipe()
    stdin_read, stdin_write = os.pipe()
    os.write(libinput_write, b"x")
    reads = []
    real_read = reader.read

    def read():
        reads.append(True)
        real_read()
        if len(reads) > 1:
            os.close(stdin_write)               # then the window closes its end
    reader.read = read
    reader.ready = list                         # how the touchpad is set up isn't what this test is about
    events.libinput_get_fd = lambda _li: libinput_read
    reader.watch(stdin_read)
    assert len(reads) == 1 + 1                  # once at the start, once when libinput had something
    assert '{"sensed": "left"}' in capsys.readouterr().out
    for fd in (libinput_read, libinput_write, stdin_read):
        os.close(fd)


def test_run_as_a_program_wrong_arguments_exit_2(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["evenkeel-os-touchpad-test", "tap=on"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(ISO_SRC / "evenkeel-os-touchpad-test"), run_name="__main__")
    assert stopped.value.code == USAGE_ERROR
    assert capsys.readouterr().err.startswith("usage:")
