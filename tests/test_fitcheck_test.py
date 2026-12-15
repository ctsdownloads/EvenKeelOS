"""The sound and sleep test: camera, Wi-Fi and Bluetooth really working, checked again after each wake-up."""
import os
import sys
import types
from pathlib import Path

import pytest
from conftest import ISO_SRC

sys.path.insert(0, str(ISO_SRC / "evenkeel-os-installer"))
sys.modules.setdefault("langtable", types.ModuleType("langtable"))     # only the language screens use it
import fitcheck  # noqa: E402  # after the path above
import fitcheck_test as test  # noqa: E402

GOOD, LIMITED, BAD = fitcheck.GOOD, fitcheck.LIMITED, fitcheck.BAD


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """/sys as a folder here; gives (put(path, text), link(path, target_name), commands run)."""
    monkeypatch.setattr(fitcheck, "SYS", str(tmp_path / "sys"))
    ran = []

    def put(path, text=""):
        file = tmp_path / "sys" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def link(path, target):
        (tmp_path / target).mkdir(parents=True, exist_ok=True)
        (tmp_path / "sys" / path).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(tmp_path / target, tmp_path / "sys" / path)
    return put, link, ran


def answering(monkeypatch, ran, reply):
    """fitcheck.answer runs reply(cmd) and notes each command."""
    monkeypatch.setattr(fitcheck, "answer", lambda cmd, **_kw: ran.append(cmd) or reply(cmd))


def camera(put, link):
    """A colour camera (video0) and an infrared one (video2), each with a second node that isn't a picture."""
    for node in ("video0", "video2"):
        put(f"class/video4linux/{node}/index", "0")
        link(f"class/video4linux/{node}/device/driver", "drivers/uvcvideo")
    put("class/video4linux/video1/index", "1")


@pytest.mark.parametrize(("pictures", "expected"), [
    ({"video0": [0] * test.FRAME + [120] * test.FRAME, "video2": [3] * test.FRAME},
     (GOOD, "The camera took a picture.")),
    ({"video0": [2] * test.FRAME, "video2": [3] * test.FRAME}, (LIMITED, "The camera's picture is black.")),
    ({"video0": [], "video2": None}, (BAD, "The camera didn't give a picture."))])
def test_a_camera_must_give_a_picture_that_isnt_black_once_it_settles(machine, monkeypatch, pictures, expected):
    put, link, ran = machine
    camera(put, link)

    def grab(cmd):
        frames = pictures[cmd[6].rsplit("/", 1)[1]]
        if frames is not None:
            Path(cmd[-1]).write_bytes(bytes(frames))
        return types.SimpleNamespace(returncode=0 if frames is not None else 1)
    answering(monkeypatch, ran, grab)
    level, _part, found, _todo = test.camera_frame([])
    assert (level, found.english) == expected
    assert [cmd[6] for cmd in ran] == ["/dev/video0", "/dev/video2"]
    assert ran[0][7:9] == ["-frames:v", "20"]


def test_no_camera_no_line_and_the_newer_kind_cant_be_tested(machine):
    assert test.camera_frame([]) is None
    ipu = [{"vendor": "0x8086", "class": "0x048000", "driver": "intel-ipu6"}]
    level, _part, found, _todo = test.camera_frame(ipu)
    assert (level, found.english) == (LIMITED, "The newer kind of built-in camera can't be tested here.")


@pytest.mark.parametrize(("state", "code", "expected"), [
    ("down", "", (LIMITED, "Not connected to Wi-Fi, so it wasn't tested.")),
    ("up", "200", (GOOD, "Downloaded a small file over Wi-Fi.")),
    ("up", "000", (LIMITED, "Connected to Wi-Fi, but a small download didn't work."))])
def test_wifi_downloads_a_small_file_when_connected(machine, monkeypatch, state, code, expected):
    put, _link, ran = machine
    put("class/net/wlp1s0/wireless/x")
    put("class/net/wlp1s0/operstate", state)
    put("class/net/enp2s0/operstate", "up")
    answering(monkeypatch, ran, lambda _cmd: types.SimpleNamespace(stdout=code))
    waited = []
    monkeypatch.setattr(test.time, "sleep", waited.append)
    level, _part, found, _todo = test.wifi_download()
    assert (level, found.english) == expected
    tries = {"down": 0, "200": 1}.get(state if state == "down" else code, test.TRIES)
    assert ran == [["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "10", "--interface",
                    "wlp1s0", test.CHECK_URL]] * tries
    assert waited == [test.SETTLE] * max(tries - 1, 0)


def test_no_wifi_no_download_line(machine):
    assert test.wifi_download() is None


# As bluetoothctl prints them, coloured even when not in a terminal (BlueZ client/main.c).
KNOWN = "\x1b[0;94mDevice AA:BB:CC:DD:EE:FF Speaker\n"
SEARCH = ("[\x1b[0;93mCHG\x1b[0m] Device AA:BB:CC:DD:EE:FF RSSI: -61\n"
          "[\x1b[0;92mNEW\x1b[0m] Device 11:22:33:44:55:66 Phone\n")


@pytest.mark.parametrize(("lists", "search", "expected"), [
    ([KNOWN, KNOWN + "Device 11:22:33:44:55:66 Phone\n"], SEARCH, (GOOD, "Found 2 Bluetooth devices nearby.")),
    ([KNOWN, KNOWN], "Failed to start discovery: org.bluez.Error.NotReady\n",
     (LIMITED, "No Bluetooth devices nearby were found."))])
def test_bluetooth_counts_only_devices_this_search_saw(machine, monkeypatch, lists, search, expected):
    put, _link, ran = machine
    put("class/bluetooth/hci0/x")
    replies = {("devices",): lambda: lists.pop(0), ("scan", "on"): lambda: search}
    answering(monkeypatch, ran, lambda cmd: types.SimpleNamespace(
        stdout=replies.get(tuple(cmd[-2:]), replies.get(tuple(cmd[-1:]), str))()))
    level, _part, found, _todo = test.bluetooth_scan()
    assert (level, found.english) == expected
    assert ran == [["bluetoothctl", "power", "on"], ["bluetoothctl", "devices"],
                   ["bluetoothctl", "--timeout", "4", "scan", "on"], ["bluetoothctl", "devices"]]


def test_no_bluetooth_no_search(machine):
    assert test.bluetooth_scan() is None


def line(level, part):
    return (level, fitcheck.words(part), fitcheck.words("Found."), "")


def plan(told, chosen=frozenset(test.EVERYTHING), wifi_skipped=False):
    return types.SimpleNamespace(devices=[], laptop=True, chosen=chosen, wifi_skipped=wifi_skipped,
                                 progress=told.append)


@pytest.fixture
def parts(monkeypatch):
    """Each part answering a line of its own; gives the parts asked, in order."""
    asked = []
    monkeypatch.setattr(test.fitcheck_sound, "sound_test", lambda *_a: asked.append("sound") or
                        line(GOOD, "Speakers and mic"))
    for name, part in (("camera_frame", "Camera picture"), ("wifi_download", "Wi-Fi download"),
                       ("bluetooth_scan", "Bluetooth search")):
        monkeypatch.setattr(test, name, lambda *_a, name=name, part=part: asked.append(name) or line(GOOD, part))
    return asked


def test_working_tests_each_chosen_part_and_says_each_step(parts):
    told = []
    found = test.working(plan(told), "", "")
    assert [r[1].english for r in found] == ["Speakers and mic", "Camera picture", "Wi-Fi download",
                                             "Bluetooth search"]
    assert [t.english for t in told] == ["Playing a tone. The microphone is listening.", "Testing the camera.",
                                         "Testing Wi-Fi and Bluetooth."]
    told.clear()
    test.working(plan(told), "", fitcheck.words("Awake after sleep 1 of 3."))
    assert told[0].english == "Awake after sleep 1 of 3. Playing a tone. The microphone is listening."


def test_working_leaves_out_parts_switched_off_and_wifi_when_skipped(parts):
    told = []
    found = test.working(plan(told, chosen={test.RADIOS}, wifi_skipped=True), "", "")
    assert [r[1].english for r in found] == ["Bluetooth search"]
    assert parts == ["bluetooth_scan"]
    assert [t.english for t in told] == ["Testing Wi-Fi and Bluetooth."]


def test_parts_switched_off_and_skipped_wifi_say_they_weren_t_tested(machine, monkeypatch):
    put, _link, _ran = machine
    parts = [r[1].english for r in test.not_tested({test.SLEEP}, wifi_skipped=False)]
    assert parts == ["Speakers and mic", "Camera picture"]          # no Wi-Fi or Bluetooth here, so not listed
    skipped = "Not tested: you skipped connecting to Wi-Fi."
    assert skipped not in [r[2].english for r in test.not_tested({test.RADIOS}, wifi_skipped=True)]
    put("class/net/wlp1s0/wireless/x")
    put("class/bluetooth/hci0/x")
    off = test.not_tested({test.SLEEP}, wifi_skipped=True)
    assert [(r[0], r[1].english, r[2].english) for r in off] == [
        (fitcheck.SKIPPED, part, "Not tested: you switched it off.")
        for part in ("Speakers and mic", "Camera picture", "Wi-Fi download", "Bluetooth search")]
    last = test.not_tested({test.RADIOS}, wifi_skipped=True)[-1]
    assert (last[1].english, last[2].english) == ("Wi-Fi download", skipped)


def test_a_part_that_stopped_working_or_is_gone_after_a_wake_up_is_a_problem():
    before = [line(GOOD, "Camera picture"), line(LIMITED, "Touchpad"), line(GOOD, "Wi-Fi download")]
    after = [line(LIMITED, "Camera picture"), line(LIMITED, "Touchpad")]
    results, broke = test.after_wake(before, after, 2)
    (camera_level, _p, camera_found, _t), touchpad, (wifi_level, wifi, wifi_found, _w) = results
    assert (camera_level, camera_found.english) == (BAD, "It worked before sleeping, but not after wake-up 2. Found.")
    assert touchpad == after[1]
    assert (wifi_level, wifi.english, wifi_found.english) == (BAD, "Wi-Fi download", "It was there before sleeping, "
                                                                                     "but gone after wake-up 2.")
    assert broke


def test_a_bluetooth_search_that_finds_nothing_after_a_wake_up_is_a_warning_and_a_red_from_before_isnt_new():
    before = [line(GOOD, "Bluetooth search"), line(BAD, "Speakers and mic")]
    after = [line(LIMITED, "Bluetooth search"), line(BAD, "Speakers and mic")]
    results, broke = test.after_wake(before, after, 1)
    assert [r[0] for r in results] == [LIMITED, BAD]
    assert results[0][2].english == "It worked before sleeping, but not after wake-up 1. Found."
    assert not broke


@pytest.mark.parametrize(("was_online", "states", "waits"), [
    (False, [], [test.SETTLE]), (True, ["up"], [test.SETTLE]), (True, ["down", "down", "up"], [test.SETTLE, 1, 1]),
    (True, ["down"] * test.RECONNECT, [test.SETTLE] + [1] * test.RECONNECT)])
def test_after_a_wake_up_wifi_gets_time_to_join_its_network_again(machine, monkeypatch, was_online, states, waits):
    put, _link, _ran = machine
    put("class/net/wlp1s0/wireless/x")
    put("class/net/enp2s0/operstate", "up")
    waited = []

    def wait(seconds):
        waited.append(seconds)
        if states:
            put("class/net/wlp1s0/operstate", states.pop(0))
    monkeypatch.setattr(test.time, "sleep", wait)
    told = []
    test.settle(was_online, told.append)
    assert waited == waits
    waiting = was_online and len(waits) > 1
    assert [t.english for t in told] == (["Awake. Waiting for Wi-Fi to reconnect."] if waiting else [])


@pytest.fixture
def stubbed(monkeypatch):
    """The test's parts replaced; gives (set the sleeps, set the rounds' results, progress told)."""
    sleeps, rounds, told = [], [], []
    monkeypatch.setattr(fitcheck, "pci_devices", list)
    monkeypatch.setattr(fitcheck, "kernel_log", str)
    monkeypatch.setattr(test.fitcheck_power, "laptop", lambda: True)
    monkeypatch.setattr(test.fitcheck_power, "sleep_once", lambda: sleeps.pop(0))
    monkeypatch.setattr(test, "working", lambda *_a: rounds.pop(0))
    monkeypatch.setattr(test, "online", lambda: True)
    monkeypatch.setattr(test, "settle", lambda _was_online, _progress: None)
    monkeypatch.setattr(test.fitcheck_power, "untestable", lambda: None)
    monkeypatch.setattr(test.time, "sleep", lambda _s: None)
    for name in ("second_graphics", "processor_power"):
        monkeypatch.setattr(test.fitcheck_power, name, lambda *_a: None)
    monkeypatch.setattr(test.fitcheck_power, "power_modes", lambda: line(GOOD, "Power modes"))
    monkeypatch.setattr(test.fitcheck_power, "battery", lambda: line(GOOD, "Battery"))
    return sleeps, rounds, lambda text: told.append(text.english), told


def test_the_whole_test_sleeps_each_round_and_lists_sleep_first_then_the_parts_then_power(stubbed):
    sleeps, rounds, progress, told = stubbed
    sleeps += [{"ok": True, "slept": 20.0, "deep": 0.9}] * 3
    rounds += [[line(GOOD, "Camera picture")]] * 4
    results = test.sound_and_sleep(3, progress)
    assert [getattr(r[1], "english", r[1]) for r in results] == ["Sleep", "Camera picture", "Power modes", "Battery"]
    assert told == [*[f"Sleep {n} of 3. The screen turns off for about 20 seconds." for n in (1, 2, 3)],
                    "Checking the graphics, processor and battery."]


def test_the_test_stops_at_a_sleep_that_fails_or_a_part_lost_after_waking(stubbed):
    sleeps, rounds, progress, _told = stubbed
    sleeps += [{"ok": False, "slept": 0.0, "deep": None}]
    rounds += [[line(GOOD, "Camera picture")]]
    assert test.sound_and_sleep(3, progress)[0][0] == BAD
    sleeps += [{"ok": True, "slept": 20.0, "deep": 0.9}] * 3
    rounds += [[line(GOOD, "Camera picture")], [line(LIMITED, "Camera picture")], [line(LIMITED, "Camera picture")]]
    results = test.sound_and_sleep(3, progress)
    assert (results[0][0], results[1][0]) == (GOOD, BAD)
    assert sleeps == [{"ok": True, "slept": 20.0, "deep": 0.9}] * (3 - 1) and not rounds


def test_a_part_slow_to_come_back_is_tested_again_and_a_red_from_before_doesnt_stop_the_sleeps(stubbed):
    sleeps, rounds, progress, told = stubbed
    sleeps += [{"ok": True, "slept": 20.0, "deep": 0.9}] * 3
    rounds += [[line(GOOD, "Camera picture"), line(BAD, "Speakers and mic")],
               [line(LIMITED, "Camera picture"), line(BAD, "Speakers and mic")],
               *[[line(GOOD, "Camera picture"), line(BAD, "Speakers and mic")]] * 3]
    results = test.sound_and_sleep(3, progress)
    assert [r[0] for r in results[:3]] == [GOOD, GOOD, BAD]
    assert not sleeps and not rounds
    assert told[1] == "A part didn't come back yet. Testing again in 15 seconds."


def test_with_sleep_switched_off_there_are_no_sleeps_and_no_sleep_line(stubbed, machine):
    put, _link, _ran = machine
    put("class/net/wlp1s0/wireless/x")
    put("class/bluetooth/hci0/x")
    _sleeps, rounds, progress, told = stubbed
    rounds += [[line(GOOD, "Camera picture")]]
    results = test.sound_and_sleep(3, progress, chosen={test.CAMERA})
    assert [getattr(r[1], "english", r[1]) for r in results] == [
        "Camera picture", "Speakers and mic", "Wi-Fi download", "Bluetooth search", "Sleep", "Power modes", "Battery"]
    assert told == ["Checking the graphics, processor and battery."]


def test_no_sleeps_where_sleep_cant_be_tested(stubbed, monkeypatch):
    sleeps, rounds, progress, _told = stubbed
    cant = line(LIMITED, "Sleep")
    monkeypatch.setattr(test.fitcheck_power, "untestable", lambda: cant)
    rounds += [[line(GOOD, "Camera picture")]]
    assert test.sound_and_sleep(3, progress)[0] == cant
    assert not rounds


def test_test_sound_plays_the_tone(monkeypatch):
    played = []
    monkeypatch.setattr(fitcheck, "answer", lambda cmd, **_kw: played.append(Path(cmd[1]).exists()) or
                        types.SimpleNamespace(returncode=0))
    assert test.play_tone()
    assert played == [True]
    monkeypatch.setattr(fitcheck, "answer", lambda _cmd, **_kw: None)
    assert not test.play_tone()


def test_test_the_mic_records_then_plays_it_back(monkeypatch):
    monkeypatch.setattr(test.fitcheck_sound, "record", lambda path, _s: Path(path).write_bytes(b"x") or True)
    monkeypatch.setattr(fitcheck, "answer", lambda cmd, **_kw: types.SimpleNamespace(returncode=0))
    assert test.mic_echo()
    monkeypatch.setattr(test.fitcheck_sound, "record", lambda _path, _s: False)
    assert not test.mic_echo()


def test_each_wake_up_is_told_and_a_failed_sleep_tells_none(stubbed):
    sleeps, rounds, progress, _told = stubbed
    sleeps += [{"ok": True, "slept": 20.0, "deep": 0.9}] * 3
    rounds += [[line(GOOD, "Camera picture")]] * 4
    woke = []
    test.sound_and_sleep(3, progress, woke=woke)
    assert woke == [1, 2, 3]
    sleeps += [{"ok": False, "slept": 0.0, "deep": None}]
    rounds += [[line(GOOD, "Camera picture")]]
    woke = []
    test.sound_and_sleep(3, progress, woke=woke)
    assert woke == []
