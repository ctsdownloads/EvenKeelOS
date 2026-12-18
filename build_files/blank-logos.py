#!/usr/bin/python3 -I
"""Build step: blank, see-through logos in place of generic-logos' mascot, at the boot and unlock screens' sizes."""
import struct
import sys
import zlib
from pathlib import Path

LOGOS = {"/usr/share/pixmaps/system-logo-white.png": (240, 310), "/usr/share/pixmaps/fedora-logo.png": (240, 310),
         "/usr/share/pixmaps/fedora-logo-small.png": (128, 128)}
SIGNATURE = b"\x89PNG\r\n\x1a\n"
RGBA = (8, 6, 0, 0, 0)          # 8 bits a channel, red green blue and see-through, the usual compression and filter


def chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def blank_png(width, height):
    """A fully see-through picture of this size, as PNG bytes."""
    rows = b"".join(b"\x00" + b"\x00" * (width * 4) for _ in range(height))     # each row: no filter, then pixels
    return (SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, *RGBA))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def main(logos=None):
    for path, (width, height) in (logos or LOGOS).items():
        Path(path).write_bytes(blank_png(width, height))
    return 0


if __name__ == "__main__":
    sys.exit(main())
