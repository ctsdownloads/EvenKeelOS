"""The sound and sleep test: parts that must really work, then sleeps, all checked again after each wake-up."""
import glob
import os
import re
import tempfile
import time
from pathlib import Path

from i18n import N_
import fitcheck
import fitcheck_power
import fitcheck_sound

ROUNDS, THOROUGH_ROUNDS = 3, 10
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
                fitcheck.words(N_("Check that its cover or privacy switch is open, then run the test again.")))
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


def wifi_download():
    """A small download over Wi-Fi; None when there's no Wi-Fi."""
    radios = [os.path.basename(n) for n in sorted(glob.glob(f"{fitcheck.SYS}/class/net/*"))
              if os.path.isdir(f"{n}/wireless")]
    if not radios:
        return None
    part = fitcheck.words(N_("Wi-Fi download"))
    up = [n for n in radios if fitcheck.read(f"{fitcheck.SYS}/class/net/{n}/operstate") == "up"]
    if not up:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("Not connected to Wi-Fi, so it wasn't tested.")),
                fitcheck.words(N_("Connect to Wi-Fi in the top-right menu, then run the test again.")))
    for attempt in range(TRIES):
        r = fitcheck.answer(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "10",
                             "--interface", up[0], CHECK_URL], timeout=15)
        if r and r.stdout.strip() == "200":
            return (fitcheck.GOOD, part, fitcheck.words(N_("Downloaded a small file over Wi-Fi.")), "")
        if attempt < TRIES - 1:
            time.sleep(SETTLE)
    return (fitcheck.LIMITED, part, fitcheck.words(N_("Connected to Wi-Fi, but a small download didn't work.")),
            fitcheck.words(N_("Check the network has internet, then run the test again.")))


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
            fitcheck.words(N_("Turn on a Bluetooth device nearby, then run the test again.")))


def remembered():
    """The Bluetooth devices BlueZ knows of, seen in this or an earlier search."""
    r = fitcheck.answer(["bluetoothctl", "devices"])
    return set(re.findall(r"^Device ([0-9A-F:]{17})", COLOUR.sub("", r.stdout) if r else "", re.M))


def working(devices, log, laptop):
    """Each part that must really work: speakers and mic, camera, Wi-Fi, Bluetooth, touchpad."""
    results = [fitcheck_sound.sound_test(devices, log, laptop), camera_frame(devices), wifi_download(),
               bluetooth_scan(), fitcheck.touchpad()]
    return [r for r in results if r]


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


def settle(was_online):
    """After a wake-up: a moment for sound and the camera, and Wi-Fi time to join its network again."""
    time.sleep(SETTLE)
    for _ in range(RECONNECT if was_online else 0):
        if online():
            return
        time.sleep(1)


def sound_and_sleep(rounds, progress):
    """The whole test; progress(text) is told each step. Returns the results, most important first."""
    devices, log, laptop = fitcheck.pci_devices(), fitcheck.kernel_log(), fitcheck_power.laptop()
    progress(fitcheck.words(N_("Testing the speakers, mic, camera, Wi-Fi and Bluetooth...")))
    before = results = working(devices, log, laptop)
    was_online, sleeps, cant = online(), [], fitcheck_power.untestable()
    for n in range(1, 0 if cant else rounds + 1):
        progress(fitcheck.words(N_("Sleep {n} of {rounds}: the screen goes dark for 20 seconds..."), n=n,
                                rounds=rounds))
        sleeps.append(fitcheck_power.sleep_once())
        if not sleeps[-1]["ok"]:
            break
        progress(fitcheck.words(N_("Awake again: testing everything after wake-up {n}..."), n=n))
        settle(was_online)
        results, broke = after_wake(before, working(devices, fitcheck.kernel_log(), laptop), n)
        if broke:               # once more a little later, so a part that's only slow to come back isn't called broken
            time.sleep(RETRY)
            results, broke = after_wake(before, working(devices, fitcheck.kernel_log(), laptop), n)
        if broke:
            break
    progress(fitcheck.words(N_("Checking power use...")))
    extra = [fitcheck_power.second_graphics(devices), fitcheck_power.processor_power(log),
             fitcheck_power.power_modes(), fitcheck_power.battery()]
    return [cant or fitcheck_power.sleep_result(sleeps), *results, *(r for r in extra if r)]


def play_tone():
    """Test sound: the tone through the speakers; whether it played."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "tone.wav")
        fitcheck_sound.tone(path)
        r = fitcheck.answer(["pw-play", path], timeout=fitcheck_sound.TONE_SECONDS + 5)
    return bool(r and r.returncode == 0)


def mic_echo(seconds=5):
    """Test the mic: records a few seconds, then plays them back; whether both worked."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "mic.wav")
        if not fitcheck_sound.record(path, seconds):
            return False
        r = fitcheck.answer(["pw-play", path], timeout=seconds + 5)
    return bool(r and r.returncode == 0)
