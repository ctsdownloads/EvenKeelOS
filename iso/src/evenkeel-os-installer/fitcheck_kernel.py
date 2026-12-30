"""The kernel messages the sound and sleep test looks for, still in this kernel (checked when the live USB is built)."""
import glob
import lzma
import struct
import sys
from compression import zstd

import fitcheck_power
import fitcheck_sound

# The module holding each message, under /usr/lib/modules/<version>/kernel, and the text as it's stored there.
MODULE_MESSAGES = {
    "sound/soc/sof/snd-sof": [fitcheck_sound.SOF_MISSING],
    "sound/hda/codecs/side-codecs/snd-hda-scodec-cs35l41": [fitcheck_sound.CIRRUS_GENERIC, fitcheck_sound.CIRRUS_NONE],
    "sound/hda/codecs/side-codecs/snd-hda-scodec-cs35l56": [".%s file required but not found"],
    "sound/soc/codecs/snd-soc-cs35l56-shared": ["FIRMWARE_MISSING"],
    "sound/hda/codecs/side-codecs/snd-hda-scodec-tas2781-i2c": ["dspfw load %s error"],
    "sound/hda/codecs/side-codecs/snd-hda-scodec-tas2781-spi": ["dspfw load %s error"],
    "sound/hda/common/snd-hda-codec": ["autoconfig for %s:", "speaker_outs=%d", "type:%s"],
    "sound/soc/amd/yc/snd-soc-acp6x-mach": [fitcheck_sound.ACP_MIC],
}
# Built into the kernel image itself: amd-pstate's, and those the automatic rollback's screen check looks for.
IMAGE_MESSAGES = [fitcheck_power.NO_CPC, "flip_done timed out", "commit wait timed out",
                  "Direct firmware load for %s failed"]
WINDOW_LOG_MAX = 31                                 # the kernel image is packed with a long zstd window


def image_text(path):
    """The kernel image's unpacked contents (x86 bzImage: the payload's offset and length are in its header)."""
    with open(path, "rb") as f:
        data = f.read()
    start = (data[0x1F1] + 1) * 512
    offset, length = struct.unpack_from("<II", data, 0x248)
    payload = data[start + offset:start + offset + length]
    if payload.startswith(b"\xfd7zXZ\x00"):
        return lzma.LZMADecompressor().decompress(payload)
    return zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max: WINDOW_LOG_MAX}).decompress(
        payload)


def gone_from_kernel(modules="/usr/lib/modules"):
    """Each message above this kernel no longer holds (they change between kernel versions)."""
    gone = []
    for module, messages in MODULE_MESSAGES.items():
        files = glob.glob(f"{modules}/*/kernel/{module}.ko.xz")
        if not files:
            gone.append(f"{module}: module not found")
            continue
        with lzma.open(files[0]) as f:
            data = f.read()
        gone += [f"{module}: {m}" for m in messages if m.encode() not in data]
    images = glob.glob(f"{modules}/*/vmlinuz")
    if not images:
        return [*gone, "vmlinuz: kernel image not found"]
    text = image_text(images[0])
    return gone + [f"vmlinuz: {m}" for m in IMAGE_MESSAGES if m.encode() not in text]


if __name__ == "__main__":
    print(*gone_from_kernel(*sys.argv[1:]))
