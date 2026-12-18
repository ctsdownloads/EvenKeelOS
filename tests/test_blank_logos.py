"""The blank logos that replace generic-logos' mascot at the boot and unlock screens."""
import importlib.util
import runpy
import struct
import sys
import zlib

import pytest
from shell_stand_ins import BUILD_FILES

PROGRAM = BUILD_FILES / "blank-logos.py"
WIDTH, HEIGHT = 3, 2
LOGO_PATHS = ["/usr/share/pixmaps/system-logo-white.png", "/usr/share/pixmaps/fedora-logo.png",
              "/usr/share/pixmaps/fedora-logo-small.png"]


@pytest.fixture
def logos():
    spec = importlib.util.spec_from_file_location("blank_logos", PROGRAM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def chunks(png):
    """Each chunk as (kind, data), checking its length and checksum."""
    found, at = [], len(b"\x89PNG\r\n\x1a\n")
    while at < len(png):
        size, = struct.unpack(">I", png[at:at + 4])
        kind, data = png[at + 4:at + 8], png[at + 8:at + 8 + size]
        assert struct.unpack(">I", png[at + 8 + size:at + 12 + size])[0] == zlib.crc32(kind + data)
        found.append((kind, data))
        at += 12 + size
    return found


def test_a_blank_logo_is_a_see_through_png_of_its_size(logos):
    png = logos.blank_png(WIDTH, HEIGHT)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    (header, size_and_kind), (data, pixels), (end, nothing) = chunks(png)
    assert (header, data, end, nothing) == (b"IHDR", b"IDAT", b"IEND", b"")
    assert struct.unpack(">IIBBBBB", size_and_kind) == (WIDTH, HEIGHT, 8, 6, 0, 0, 0)
    assert zlib.decompress(pixels) == (b"\x00" + bytes(WIDTH * 4)) * HEIGHT


def test_each_logo_is_written_at_its_size(logos, tmp_path):
    wanted = {str(tmp_path / "a.png"): (WIDTH, HEIGHT), str(tmp_path / "b.png"): (HEIGHT, WIDTH)}
    assert logos.main(wanted) == 0
    for path, (width, height) in wanted.items():
        assert (tmp_path / path).read_bytes() == logos.blank_png(width, height)


def test_the_logos_are_the_three_generic_logos_puts_in_pixmaps(logos):
    assert dict(zip(LOGO_PATHS, [(240, 310), (240, 310), (128, 128)], strict=True)) == logos.LOGOS


def test_it_runs_as_a_program(monkeypatch):
    written = []
    monkeypatch.setattr("pathlib.Path.write_bytes", lambda path, data: written.append(str(path)))
    monkeypatch.setattr(sys, "argv", ["blank-logos.py"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    assert stopped.value.code == 0
    assert sorted(written) == sorted(LOGO_PATHS)
