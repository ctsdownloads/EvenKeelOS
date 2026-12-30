import lzma
import runpy
import struct
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "iso" / "src" / "evenkeel-os-installer"))
sys.modules.setdefault("langtable", types.ModuleType("langtable"))     # only the language screens use it
kernel = pytest.importorskip("fitcheck_kernel")
zstd = pytest.importorskip("compression.zstd")

VERSION = "7.2.11-300.fc45.x86_64"


def module_file(root, module, text):
    path = root / VERSION / "kernel" / f"{module}.ko.xz"
    path.parent.mkdir(parents=True, exist_ok=True)
    with lzma.open(path, "wb") as f:
        f.write(text.encode())


def kernel_image(root, text, packer):
    """A small x86 kernel image: one setup sector, then the packed payload, its place written in the header."""
    payload = packer(text.encode())
    head = bytearray(1024)
    head[0x1F1] = 1
    struct.pack_into("<II", head, 0x248, 0, len(payload))
    (root / VERSION).mkdir(parents=True, exist_ok=True)
    (root / VERSION / "vmlinuz").write_bytes(bytes(head) + payload)


def every_message(root, packer=zstd.compress):
    for module, messages in kernel.MODULE_MESSAGES.items():
        module_file(root, module, "\0".join(messages))
    kernel_image(root, "\0".join(kernel.IMAGE_MESSAGES), packer)


@pytest.mark.parametrize("packer", [zstd.compress, lzma.compress], ids=["zstd", "xz"])
def test_the_build_finds_every_message_in_the_kernel(tmp_path, packer):
    every_message(tmp_path, packer)
    assert kernel.gone_from_kernel(str(tmp_path)) == []


def test_the_build_names_each_message_or_module_that_is_gone(tmp_path):
    every_message(tmp_path)
    module_file(tmp_path, "sound/soc/sof/snd-sof", "something else")
    (tmp_path / VERSION / "kernel/sound/soc/amd/yc/snd-soc-acp6x-mach.ko.xz").unlink()
    kernel_image(tmp_path, "something else", zstd.compress)
    assert kernel.gone_from_kernel(str(tmp_path)) == [
        "sound/soc/sof/snd-sof: " + kernel.fitcheck_sound.SOF_MISSING,
        "sound/soc/amd/yc/snd-soc-acp6x-mach: module not found",
        *(f"vmlinuz: {m}" for m in kernel.IMAGE_MESSAGES)]


def test_a_missing_kernel_image_is_named(tmp_path):
    every_message(tmp_path)
    (tmp_path / VERSION / "vmlinuz").unlink()
    assert kernel.gone_from_kernel(str(tmp_path)) == ["vmlinuz: kernel image not found"]


def test_run_by_the_build_it_prints_what_is_gone(tmp_path, monkeypatch, capsys):
    every_message(tmp_path)
    (tmp_path / VERSION / "vmlinuz").unlink()
    monkeypatch.setattr(sys, "argv", ["fitcheck_kernel.py", str(tmp_path)])
    runpy.run_path(kernel.__file__, run_name="__main__")
    assert capsys.readouterr().out == "vmlinuz: kernel image not found\n"
