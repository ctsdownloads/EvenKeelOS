"""The fit check's sound part: chips the kernel says can't start, and the speaker-to-mic tone test."""
import sys
import types
import wave
from pathlib import Path

import pytest
from conftest import ISO_SRC

sys.path.insert(0, str(ISO_SRC / "evenkeel-os-installer"))
sys.modules.setdefault("langtable", types.ModuleType("langtable"))     # only the language screens use it
import fitcheck  # noqa: E402  # after the path above
import fitcheck_sound as sound  # noqa: E402

SOF = "sof-audio-pci-intel-tgl 0000:00:1f.3: SOF firmware and/or topology file not found."
CIRRUS_NONE = "cs35l41-hda i2c-CSC3551:00-cs35l41-hda.0: Unable to find firmware and tuning"
CIRRUS_GENERIC = "cs35l41-hda i2c-CSC3551:00-cs35l41-hda.0: Falling back to default firmware."
CIRRUS_NEW = "cs35l56-hda i2c-CSC3556:00-cs35l56-hda.0: .wmfw file required but not found"
CIRRUS_NEW_ROM = "cs35l56-hda spi1-CSC3554:00-cs35l56-hda.1: FIRMWARE_MISSING"
TI = "tas2781-hda i2c-TIAS2781:00: dspfw load TAS2XXX387D.bin error"
SPEAKER_LINE = "autoconfig for ALC287: line_outs=1 (0x17/0x0/0x0/0x0/0x0) type:speaker\n   speaker_outs=0"
NO_SPEAKER = "autoconfig for ALC256: line_outs=1 (0x21/0x0/0x0/0x0/0x0) type:hp\n   speaker_outs=0 (0x0)"
SPEAKER_OUT = "autoconfig for ALC256: line_outs=1 (0x21/0x0/0x0/0x0/0x0) type:hp\n   speaker_outs=1 (0x14/0x0)"


@pytest.mark.parametrize(("log", "levels"), [
    (SOF, ["bad"]), (CIRRUS_NONE, ["limited"]), (CIRRUS_NEW, ["bad"]), (CIRRUS_NEW_ROM, ["bad"]), (TI, ["bad"]),
    (CIRRUS_GENERIC, ["limited"]), (CIRRUS_GENERIC + "\n" + CIRRUS_NEW, ["bad"]), (SOF + "\n" + TI, ["bad", "bad"]),
    ("snd_hda_intel 0000:00:1f.3: enabling device", [])])
def test_each_kernel_message_names_the_sound_chip_that_cant_work_fully(log, levels):
    assert [level for level, _text in sound.chips(log)] == levels


@pytest.mark.parametrize(("log", "none"), [("", False), (SPEAKER_LINE, False), (SPEAKER_OUT, False),
                                           (NO_SPEAKER, True), (NO_SPEAKER + "\n" + SPEAKER_OUT, False)])
def test_no_speakers_only_when_every_sound_chip_lists_none(log, none):
    assert sound.no_speakers(log) is none


@pytest.mark.parametrize(("chip", "log", "missing"), [
    (("0x6f", "snd_pci_acp6x", True), "", True),
    (("0x60", "snd_pci_acp6x", True), "acp_yc_mach: Enabling ACP DMIC support via DMI", False),
    (("0x60", "snd_pci_acp6x", False), "", False),
    (("0x63", "snd_pci_ps", True), "", False), (("0x01", "snd_rn_pci_acp3x", True), "", False),
    (("0x62", "", True), "", False)])
def test_an_amd_mic_off_linux_s_list_is_found_only_for_that_chip_in_its_mic_mode(monkeypatch, tmp_path, chip, log,
                                                                                  missing):
    revision, driver, mic_mode = chip
    monkeypatch.setattr(fitcheck, "read", lambda path, default="": revision)
    if mic_mode:                # the kernel makes this device only when the chip is set up for a built-in mic
        (tmp_path / "acp_yc_mach.0").mkdir()
    devices = [{"vendor": "0x1022", "driver": driver, "path": str(tmp_path)}]
    assert sound.acp_mic_missing(devices, log) is missing


def write_wave(path, samples):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sound.RATE)
        w.writeframes(samples.tobytes())


def test_the_tone_is_heard_in_its_own_recording_and_not_in_silence_or_another_tone(tmp_path):
    tone, other = tmp_path / "tone.wav", tmp_path / "other.wav"
    sound.tone(str(tone), seconds=1)
    sound.tone(str(other), hz=440, seconds=1)
    write_wave(tmp_path / "silence.wav", sound.array.array("h", [0] * 4800))
    write_wave(tmp_path / "empty.wav", sound.array.array("h"))
    assert sound.heard(str(tone))
    assert not sound.heard(str(other))
    assert not sound.heard(str(tmp_path / "silence.wav"))
    assert not sound.heard(str(tmp_path / "empty.wav"))


class Commands:
    """fitcheck.answer: records each command and answers wpctl get-volume."""

    def __init__(self, volumes=("0.40", "0.75")):
        self.ran, self.volumes = [], list(volumes)

    def __call__(self, cmd, **_kw):
        self.ran.append(cmd)
        if cmd[:2] == ["wpctl", "get-volume"]:
            level = self.volumes.pop(0)
            return types.SimpleNamespace(returncode=0 if level else 1, stdout=f"Volume: {level}\n" if level else "")
        return types.SimpleNamespace(returncode=0, stdout="")


class Recorder:
    """subprocess.Popen for pw-record: writes what the mic 'heard' to the file it was given."""

    def __init__(self, heard=None, error=None):
        self.heard, self.error, self.stopped = heard, error, False

    def __call__(self, cmd):
        if self.error:
            raise self.error
        if self.heard is not None:
            Path(cmd[-1]).write_bytes(Path(self.heard).read_bytes())
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def terminate(self):
        self.stopped = True


@pytest.fixture
def sounds(monkeypatch, tmp_path):
    """fitcheck.answer and pw-record replaced, no waiting; gives (commands, use(recorder), tone file)."""
    commands = Commands()
    monkeypatch.setattr(fitcheck, "answer", commands)
    monkeypatch.setattr(sound.time, "sleep", lambda _s: None)
    tone = tmp_path / "heard.wav"
    sound.tone(str(tone), seconds=1)

    def use(recorder):
        monkeypatch.setattr(sound.subprocess, "Popen", recorder)
        return recorder
    return commands, use, tone


def test_the_loopback_plays_while_recording_then_puts_the_volumes_back(sounds):
    commands, use, tone = sounds
    recorder = use(Recorder(heard=tone))
    assert sound.loopback() is True
    assert recorder.stopped
    assert ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.6"] in commands.ran
    assert ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "0"] in commands.ran
    assert commands.ran[-2:] == [["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.40"],
                                 ["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", "0.75"]]
    assert any(cmd[0] == "pw-play" for cmd in commands.ran)


def test_the_loopback_hears_nothing_in_silence(sounds, tmp_path):
    _commands, use, _tone = sounds
    write_wave(tmp_path / "quiet.wav", sound.array.array("h", [0] * 4800))
    use(Recorder(heard=tmp_path / "quiet.wav"))
    assert sound.loopback() is False


def test_the_loopback_cant_test_without_speakers_or_a_mic_or_when_recording_fails(sounds, monkeypatch, tmp_path):
    commands, use, _tone = sounds
    commands.volumes = ["0.40", ""]
    assert sound.loopback() is None
    commands.volumes = ["0.40", "0.75"]
    use(Recorder(error=OSError("pw-record is missing")))
    assert sound.loopback() is None
    commands.volumes = ["0.40", "0.75"]
    (tmp_path / "broken.wav").write_bytes(b"not a wave file")
    use(Recorder(heard=tmp_path / "broken.wav"))
    assert sound.loopback() is None


def test_recording_with_nothing_playing_waits_then_stops(sounds, tmp_path):
    _commands, use, tone = sounds
    recorder = use(Recorder(heard=tone))
    assert sound.record(str(tmp_path / "mic.wav"), 5)
    assert recorder.stopped


@pytest.mark.parametrize(("log", "laptop", "heard_acp", "expected"), [
    ("", True, (True, False), ("good", "The mic heard the test tone from the speakers.", "")),
    (TI, True, (True, False), ("limited", "The mic heard the test tone, but the speaker amplifier has no setup "
                              "made for this model, so the speakers may sound quiet.", "")),
    (NO_SPEAKER, True, (True, False), ("good", "The mic heard the test tone from the speakers.", "")),
    (TI, True, (False, False), ("bad", "The speaker amplifier's setup for this model isn't available (it was made "
                              "for Windows), so the speakers won't work.", "check yourself")),
    (CIRRUS_GENERIC, True, (False, False), ("limited", "The speaker amplifier has no setup made for this model, so "
                                            "the speakers may sound quiet.", "check yourself")),
    (NO_SPEAKER, True, (False, False), ("limited", "The sound chip reports no speakers, so they may need a part "
                                        "Linux doesn't have yet.", "check yourself")),
    (NO_SPEAKER, False, (False, False), ("limited", "The mic didn't hear the test tone.", "check yourself")),
    ("", True, (False, True), ("limited", "The mic didn't hear the test tone. This AMD laptop isn't on Linux's list "
                             "for its built-in mic yet.", "A USB or headset mic works. check yourself")),
    ("", False, (None, True), ("limited", "The speakers and mic couldn't be tested.", "check yourself"))])
def test_the_sound_line_puts_the_tone_test_with_what_the_kernel_said(monkeypatch, log, laptop, heard_acp, expected):
    monkeypatch.setattr(sound, "loopback", lambda: heard_acp[0])
    monkeypatch.setattr(sound, "acp_mic_missing", lambda _devices, _log: heard_acp[1])
    level, part, found, todo = sound.sound_test([], log, laptop)
    yourself = "Click Play a test sound and Record and play back the microphone at the top to check yourself."
    assert (level, found.english, todo.english if todo else "") == (
        expected[0], expected[1], expected[2].replace("check yourself", yourself))
    assert part.english == "Speakers and mic"


def test_the_volume_is_read_from_wpctl_or_is_none(monkeypatch):
    monkeypatch.setattr(fitcheck, "answer", lambda _cmd: None)
    assert sound.volume("@DEFAULT_AUDIO_SINK@") is None
    monkeypatch.setattr(fitcheck, "answer", lambda _cmd: types.SimpleNamespace(returncode=0, stdout="Volume: 0.40 "
                                                                                                   "[MUTED]\n"))
    assert sound.volume("@DEFAULT_AUDIO_SINK@") == "0.40"



@pytest.mark.parametrize(("loudness", "counted"), [(300, False), (3000, True)])
def test_under_room_noise_a_faint_tone_isnt_counted_as_heard_and_a_clear_one_is(tmp_path, loudness, counted):
    noise = ((i * 7919) % 6001 - 3000 for i in range(sound.RATE))
    mixed = sound.array.array("h", (n + int(loudness * sound.math.sin(2 * sound.math.pi * 1000 * i / sound.RATE))
                                    for i, n in enumerate(noise)))
    write_wave(tmp_path / "room.wav", mixed)
    assert sound.heard(str(tmp_path / "room.wav")) is counted
