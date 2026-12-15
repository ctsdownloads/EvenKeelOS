"""The sound and sleep test: parts that must really work, then sleeps, all checked again after each wake-up."""
import glob
import os
import re
import tempfile
import time
import types
from pathlib import Path

from i18n import N_
import fitcheck
import fitcheck_power
import fitcheck_sound

ROUNDS, LONG_ROUNDS = 3, 10
DARK = 8                        # average brightness (of 255) below which a camera picture counts as black
FRAMES = 20                     # the last of these is judged, once the camera's exposure has settled
FRAME = 160 * 120
SETTLE = 5                      # seconds after a wake-up before testing, for sound and the camera to come back
RECONNECT = 45                  # seconds Wi-Fi gets to join its network again after a wake-up
CHECK_URL = "http://fedoraproject.org/static/hotspot.txt"      # NetworkManager's own internet check on Fedora
SCAN_SECONDS = 4
TRIES = 3                       # Wi-Fi download tries, a few seconds apart (just after a wake-up the address may lag)
RETRY = 15                      # seconds before testing again a part that seemed to stop after a wake-up
COLOUR = re.compile(r"\x1b\[[0-9;]*m")       # bluetoothctl colours its lines even when not in a terminal
SOFT = {"Bluetooth search"}     # nearby devices come and go, so a search that finds none after a wake-up is a warning
SOUND, CAMERA, RADIOS, SLEEP = "sound", "camera", "radios", "sleep"       # the parts the person can switch off
EVERYTHING = {SOUND, CAMERA, RADIOS, SLEEP}
# The result lines a part switched off would have had.
WIFI_DOWNLOAD, BLUETOOTH_SEARCH = N_("Wi-Fi download"), N_("Bluetooth search")
SWITCHED_OFF = {SOUND: [N_("Speakers and mic")], CAMERA: [N_("Camera picture")],
                RADIOS: [WIFI_DOWNLOAD, BLUETOOTH_SEARCH], SLEEP: [N_("Sleep")]}


def camera_frame(devices):
    """A real picture from a built-in camera that isn't black; None when there's no camera."""
    nodes = [v for v in sorted(glob.glob(f"{fitcheck.SYS}/class/video4linux/*"))
             if fitcheck.read(f"{v}/index") == "0"
             and os.path.basename(os.path.realpath(f"{v}/device/driver")) == "uvcvideo"]
    part = fitcheck.words(N_("Camera picture"))
    if not nodes:
        if fitcheck.newer_camera(devices):
            return (fitcheck.LIMITED, part, fitcheck.words(N_("The newer kind of built-in camera can't be "
                                                              "tested here.")), "")
        return None
    brightness = [b for b in (picture_brightness(n) for n in nodes) if b is not None]
    if not brightness:
        return (fitcheck.BAD, part, fitcheck.words(N_("The camera didn't give a picture.")), fitcheck.save_results())
    if max(brightness) < DARK:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("The camera's picture is black.")),
                fitcheck.words(N_("Check that its cover or privacy switch is open, then click Run the test.")))
    return (fitcheck.GOOD, part, fitcheck.words(N_("The camera took a picture.")), "")


def picture_brightness(node):
    """The average brightness (0-255) of the camera's picture once its exposure settles, or None."""
    with tempfile.TemporaryDirectory() as d:
        picture = os.path.join(d, "picture.raw")
        r = fitcheck.answer(["ffmpeg", "-v", "error", "-f", "v4l2", "-i", f"/dev/{os.path.basename(node)}",
                             "-frames:v", str(FRAMES), "-s", "160x120", "-pix_fmt", "gray", "-f", "rawvideo",
                             picture], timeout=20)
        pixels = Path(picture).read_bytes()[-FRAME:] if r and r.returncode == 0 and os.path.exists(picture) else b""
    return sum(pixels) / len(pixels) if pixels else None


def wifi_radios():
    """The Wi-Fi devices' names, such as wlan0."""
    return [os.path.basename(n) for n in sorted(glob.glob(f"{fitcheck.SYS}/class/net/*"))
            if os.path.isdir(f"{n}/wireless")]


def wifi_download():
    """A small download over Wi-Fi; None when there's no Wi-Fi."""
    radios = wifi_radios()
    if not radios:
        return None
    part = fitcheck.words(N_("Wi-Fi download"))
    up = [n for n in radios if fitcheck.read(f"{fitcheck.SYS}/class/net/{n}/operstate") == "up"]
    if not up:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("Not connected to Wi-Fi, so it wasn't tested.")),
                fitcheck.words(N_("Click Run the test, then click your Wi-Fi network in the window that opens.")))
    for attempt in range(TRIES):
        r = fitcheck.answer(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "10",
                             "--interface", up[0], CHECK_URL], timeout=15)
        if r and r.stdout.strip() == "200":
            return (fitcheck.GOOD, part, fitcheck.words(N_("Downloaded a small file over Wi-Fi.")), "")
        if attempt < TRIES - 1:
            time.sleep(SETTLE)
    return (fitcheck.LIMITED, part, fitcheck.words(N_("Connected to Wi-Fi, but a small download didn't work.")),
            fitcheck.words(N_("Check the network has internet, then click Run the test.")))


def bluetooth_scan():
    """Bluetooth devices nearby; None when there's no Bluetooth."""
    if not glob.glob(f"{fitcheck.SYS}/class/bluetooth/hci*"):
        return None
    part = fitcheck.words(N_("Bluetooth search"))
    fitcheck.answer(["bluetoothctl", "power", "on"])
    known = remembered()
    r = fitcheck.answer(["bluetoothctl", "--timeout", str(SCAN_SECONDS), "scan", "on"], timeout=SCAN_SECONDS + 10)
    # Only devices this search saw: new ones, and remembered ones whose signal it just measured.
    measured = set(re.findall(r"\[CHG\] Device ([0-9A-F:]{17}) RSSI", COLOUR.sub("", r.stdout) if r else ""))
    found = len((remembered() - known) | measured)
    if found:
        return (fitcheck.GOOD, part, fitcheck.words(N_("Found {count} Bluetooth devices nearby."), count=found), "")
    return (fitcheck.LIMITED, part, fitcheck.words(N_("No Bluetooth devices nearby were found.")),
            fitcheck.words(N_("Turn on a Bluetooth device nearby, then click Run the test.")))


def remembered():
    """The Bluetooth devices BlueZ knows of, seen in this or an earlier search."""
    r = fitcheck.answer(["bluetoothctl", "devices"])
    return set(re.findall(r"^Device ([0-9A-F:]{17})", COLOUR.sub("", r.stdout) if r else "", re.M))


def working(plan, log, when):
    """Each chosen part that must really work: speakers and mic, camera, Wi-Fi, Bluetooth; when starts each step."""
    devices, laptop, chosen, wifi_skipped = plan.devices, plan.laptop, plan.chosen, plan.wifi_skipped

    def say(step):
        plan.progress(fitcheck.joined(when, step) if when else step)
    results = []
    if SOUND in chosen:
        say(fitcheck.words(N_("Playing a tone. The microphone is listening.")))
        results.append(fitcheck_sound.sound_test(devices, log, laptop))
    if CAMERA in chosen:
        say(fitcheck.words(N_("Testing the camera.")))
        results.append(camera_frame(devices))
    if RADIOS in chosen:
        say(fitcheck.words(N_("Testing Wi-Fi and Bluetooth.")))
        results += [None if wifi_skipped else wifi_download(), bluetooth_scan()]
    return [r for r in results if r]


def switched_off(part):
    """The result line of a part the person switched off before the test."""
    return (fitcheck.SKIPPED, fitcheck.words(part), fitcheck.words(N_("Not tested: you switched it off.")), "")


def not_tested(chosen, wifi_skipped):
    """A line for each part the person switched off, and for Wi-Fi when they skipped connecting."""
    missing = ({WIFI_DOWNLOAD} if not wifi_radios() else set()) | (
        {BLUETOOTH_SEARCH} if not glob.glob(f"{fitcheck.SYS}/class/bluetooth/hci*") else set())
    off = [switched_off(part) for kind, parts in SWITCHED_OFF.items() if kind not in chosen for part in parts
           if part not in missing]        # a radio this computer doesn't have isn't listed
    if wifi_skipped and RADIOS in chosen and wifi_radios():
        off.append((fitcheck.SKIPPED, fitcheck.words(N_("Wi-Fi download")),
                    fitcheck.words(N_("Not tested: you skipped connecting to Wi-Fi.")), ""))
    return off


def after_wake(before, after, wake):
    """(The results after a wake-up, whether a part broke): one that worked before and doesn't now, or is gone."""
    worked = {name(r) for r in before if r[0] == fitcheck.GOOD}
    lost = fitcheck.words(N_("It worked before sleeping, but not after wake-up {n}."), n=wake)
    gone = fitcheck.words(N_("It was there before sleeping, but gone after wake-up {n}."), n=wake)
    results, broke = [], False
    for level, part, found, todo in after:
        if level != fitcheck.GOOD and name((level, part)) in worked:
            soft = name((level, part)) in SOFT
            broke = broke or not soft
            results.append((fitcheck.LIMITED if soft else fitcheck.BAD, part, fitcheck.joined(lost, found), todo))
        else:
            results.append((level, part, found, todo))
    still = {name(r) for r in after}
    missing = [(fitcheck.BAD, r[1], gone, fitcheck.save_results()) for r in before if name(r) not in still]
    return results + missing, broke or bool(missing)


def name(result):
    return getattr(result[1], "english", result[1])


def online():
    """Whether a Wi-Fi connection is up."""
    return any(fitcheck.read(f"{n}/operstate") == "up" for n in glob.glob(f"{fitcheck.SYS}/class/net/*")
               if os.path.isdir(f"{n}/wireless"))


def settle(was_online, progress):
    """After a wake-up: a moment for sound and the camera, and Wi-Fi time to join its network again."""
    time.sleep(SETTLE)
    if was_online and not online():
        progress(fitcheck.words(N_("Awake. Waiting for Wi-Fi to reconnect.")))
    for _ in range(RECONNECT if was_online else 0):
        if online():
            return
        time.sleep(1)


def sound_and_sleep(rounds, progress, chosen=frozenset(EVERYTHING), wifi_skipped=False, woke=None):
    """The chosen parts of the test, its results returned; progress(text) gets each step, woke each wake-up."""
    devices, log = fitcheck.pci_devices(), fitcheck.kernel_log()
    plan = types.SimpleNamespace(devices=devices, laptop=fitcheck_power.laptop(), chosen=chosen,
                                 wifi_skipped=wifi_skipped, progress=progress)
    before = results = working(plan, log, "")
    was_online, sleeps, cant = online(), [], fitcheck_power.untestable()
    for n in range(1, 0 if cant or SLEEP not in chosen else rounds + 1):
        progress(fitcheck.words(N_("Sleep {n} of {rounds}. The screen turns off for about 20 seconds."), n=n,
                                rounds=rounds))
        sleeps.append(fitcheck_power.sleep_once())
        if not sleeps[-1]["ok"]:
            break
        if woke is not None:
            woke.append(n)
        settle(was_online, progress)
        awake = fitcheck.words(N_("Awake after sleep {n} of {rounds}."), n=n, rounds=rounds)
        results, broke = after_wake(before, working(plan, fitcheck.kernel_log(), awake), n)
        if broke:               # once more a little later, so a part that's only slow to come back isn't called broken
            progress(fitcheck.words(N_("A part didn't come back yet. Testing again in 15 seconds.")))
            time.sleep(RETRY)
            results, broke = after_wake(before, working(plan, fitcheck.kernel_log(), awake), n)
        if broke:
            break
    progress(fitcheck.words(N_("Checking the graphics, processor and battery.")))
    extra = [fitcheck_power.second_graphics(devices), fitcheck_power.processor_power(log),
             fitcheck_power.power_modes(), fitcheck_power.battery()]
    sleep = [] if SLEEP not in chosen else [cant or fitcheck_power.sleep_result(sleeps)]
    return [*sleep, *results, *not_tested(chosen, wifi_skipped), *(r for r in extra if r)]


def play_tone():
    """Play a test sound: the tone through the speakers; whether it played."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "tone.wav")
        fitcheck_sound.tone(path)
        r = fitcheck.answer(["pw-play", path], timeout=fitcheck_sound.TONE_SECONDS + 5)
    return bool(r and r.returncode == 0)


def mic_echo(seconds=5):
    """Record and play back the microphone: a few seconds, then plays them back; whether both worked."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "mic.wav")
        if not fitcheck_sound.record(path, seconds):
            return False
        r = fitcheck.answer(["pw-play", path], timeout=seconds + 5)
    return bool(r and r.returncode == 0)
