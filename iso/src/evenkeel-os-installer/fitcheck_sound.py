"""The fit check's sound part: chips Linux can't start, read from the kernel's messages, and a speaker-to-mic test."""
import array
import glob
import math
import os
import re
import subprocess
import tempfile
import time
import wave

from i18n import N_
import fitcheck

# Kernel 7.x messages (the image build checks each is still in the shipped kernel's modules).
SOF_MISSING = "SOF firmware and/or topology file not found."                 # sound/soc/sof/fw-file-profile.c
CIRRUS_GENERIC = "Falling back to default firmware."                           # cs35l41_hda.c
CIRRUS_NONE = "Unable to find firmware and tuning"                             # cs35l41_hda.c
CIRRUS_NEW_NONE = re.compile(r"cs35l5\d.*(\.(wmfw|bin) file required but not found|FIRMWARE_MISSING)")  # cs35l56
TI_NONE = re.compile(r"dspfw load .* error")                                    # tas2781_hda_i2c.c and _spi.c
ACP_MIC = "Enabling ACP DMIC support via"                                       # sound/soc/amd/yc/acp6x-mach.c
AUTOCONFIG = re.compile(r"autoconfig for (.+?):")
ACP6X = {"0x60", "0x62", "0x6f"}               # revisions of AMD's 0x15e2 audio chip whose mic needs a list (yc)
RATE = 48000
TONE_HZ = 1000
TONE_SECONDS = 2
HEARD = 100.0                                   # the tone's strength over the sound next to it, 20 dB
SHARE = 0.05                                    # its share of all the sound recorded (a pure tone gives 0.5)
SPEAKER_VOLUME = "0.6"
START_SECONDS = 0.5                             # recording starts before the tone does


def chips(log):
    """[(level, found)] for each sound chip the kernel's messages say can't work fully."""
    found = []
    if SOF_MISSING in log:
        found.append((fitcheck.BAD, N_("The Intel sound processor can't start, so the speakers and built-in mic "
                                       "won't work.")))
    if CIRRUS_NEW_NONE.search(log) or TI_NONE.search(log):
        found.append((fitcheck.BAD, N_("The speaker amplifier's setup for this model isn't available (it was made "
                                       "for Windows), so the speakers won't work.")))
    elif CIRRUS_NONE in log or CIRRUS_GENERIC in log:
        found.append((fitcheck.LIMITED, N_("The speaker amplifier has no setup made for this model, so the speakers "
                                           "may sound quiet.")))
    return found


def no_speakers(log):
    """Whether the sound chip's own report lists no speakers at all (the speakers need a part Linux lacks)."""
    blocks = [m.end() for m in AUTOCONFIG.finditer(log)]
    if not blocks:
        return False
    for start in blocks:
        report = log[start:start + 1200]
        if "type:speaker" in report or re.search(r"speaker_outs=[1-9]", report):
            return False
    return True


def acp_mic_missing(devices, log):
    """An AMD audio chip set up for a built-in mic (acp6x made its mic device), and the laptop isn't on the list."""
    acp = any(d["vendor"] == "0x1022" and d["driver"] == "snd_pci_acp6x"
              and fitcheck.read(f"{d['path']}/revision") in ACP6X and glob.glob(f"{d['path']}/acp_yc_mach*")
              for d in devices)
    return acp and ACP_MIC not in log


def tone(path, hz=TONE_HZ, seconds=TONE_SECONDS):
    """A plain tone as a WAV file."""
    samples = array.array("h", (int(12000 * math.sin(2 * math.pi * hz * i / RATE)) for i in range(RATE * seconds)))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())


def strength(samples, hz):
    """How strong one frequency is in the samples (Goertzel)."""
    k = 2 * math.cos(2 * math.pi * hz / RATE)
    a = b = 0.0
    for s in samples:
        a, b = s + k * a - b, a
    return a * a + b * b - k * a * b


def heard(path, hz=TONE_HZ):
    """Whether the recording holds the tone, clearly above the sound just next to it."""
    with wave.open(path, "rb") as w:
        samples = array.array("h", w.readframes(w.getnframes()))
    energy = sum(s * s for s in samples) * len(samples)
    if not energy:
        return False
    power, near = strength(samples, hz), max(strength(samples, hz - 150), strength(samples, hz + 150), 1.0)
    return power / energy >= SHARE and power / near >= HEARD


def volume(target):
    """The volume of the default speakers or mic ("@DEFAULT_AUDIO_SINK@"), as wpctl shows it, or None."""
    r = fitcheck.answer(["wpctl", "get-volume", target])
    m = re.search(r"Volume: ([\d.]+)", r.stdout) if r and r.returncode == 0 else None
    return m.group(1) if m else None


def record(path, seconds, during=None):
    """Records the default mic to a WAV file for some seconds, playing `during` meanwhile; whether it recorded."""
    try:
        with subprocess.Popen(["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16", path]) as rec:
            time.sleep(START_SECONDS)
            if during:
                fitcheck.answer(during, timeout=seconds + 5)
            else:
                time.sleep(seconds)
            rec.terminate()             # pw-record finishes the file when asked to stop
    except OSError:
        return False
    return os.path.exists(path)


def loopback():
    """Plays a tone through the speakers while the mic records: True heard, False not, None can't be tested."""
    sink, source = volume("@DEFAULT_AUDIO_SINK@"), volume("@DEFAULT_AUDIO_SOURCE@")
    if sink is None or source is None:
        return None
    with tempfile.TemporaryDirectory() as d:
        played, recorded = os.path.join(d, "tone.wav"), os.path.join(d, "heard.wav")
        tone(played)
        for target, level in (("@DEFAULT_AUDIO_SINK@", SPEAKER_VOLUME), ("@DEFAULT_AUDIO_SOURCE@", "1.0")):
            fitcheck.answer(["wpctl", "set-mute", target, "0"])
            fitcheck.answer(["wpctl", "set-volume", target, level])
        try:
            if not record(recorded, TONE_SECONDS + 1, during=["pw-play", played]):
                return None
            return heard(recorded)
        except (wave.Error, EOFError):
            return None
        finally:
            fitcheck.answer(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", sink])
            fitcheck.answer(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", source])


def sound_test(devices, log, laptop):
    """The speakers-and-mic line of the test: what the chips' messages say, then whether the tone was heard."""
    part = fitcheck.words(N_("Speakers and mic"))
    problems = chips(log)
    result = loopback()
    if result:
        if problems:
            return (fitcheck.LIMITED, part, fitcheck.words(N_("The mic heard the test tone, but the speaker "
                                                              "amplifier has no setup made for this model, so the "
                                                              "speakers may sound quiet.")), "")
        return (fitcheck.GOOD, part, fitcheck.words(N_("The mic heard the test tone from the speakers.")), "")
    yourself = fitcheck.words(N_("Click Play a test sound and Record and play back the microphone at the top to "
                                 "check yourself."))
    if laptop and not problems and no_speakers(log):
        problems.append((fitcheck.LIMITED, N_("The sound chip reports no speakers, so they may need a part Linux "
                                              "doesn't have yet.")))
    if problems:
        worst = fitcheck.BAD if any(p[0] == fitcheck.BAD for p in problems) else fitcheck.LIMITED
        return (worst, part, fitcheck.joined(*(fitcheck.words(text) for _level, text in problems)), yourself)
    if result is False and laptop and acp_mic_missing(devices, log):
        return (fitcheck.LIMITED, part, fitcheck.words(N_("The mic didn't hear the test tone. This AMD laptop "
                                                          "isn't on Linux's list for its built-in mic yet.")),
                fitcheck.joined(fitcheck.words(N_("A USB or headset mic works.")), yourself))
    if result is False:
        return (fitcheck.LIMITED, part, fitcheck.words(N_("The mic didn't hear the test tone.")), yourself)
    return (fitcheck.LIMITED, part, fitcheck.words(N_("The speakers and mic couldn't be tested.")), yourself)
