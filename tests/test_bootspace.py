import os
import types

import evenkeel_os_bootspace as bootspace

FREE_BLOCKS = 3
BLOCK = 4096


def put(computer, path, data=b""):
    target = computer / path.lstrip("/")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def statvfs(free_blocks, size=BLOCK, blocks=100, above_reserve=None):
    """A file system's numbers; the free blocks above the root or kernel reserve default to all of them."""
    bavail = free_blocks if above_reserve is None else above_reserve
    return lambda _path: types.SimpleNamespace(f_bavail=bavail, f_bfree=free_blocks, f_bsize=size, f_frsize=size,
                                               f_blocks=blocks)


def test_the_firmware_storage_room_is_what_the_firmware_reports(computer, monkeypatch):
    monkeypatch.setattr(bootspace.os, "statvfs", statvfs(FREE_BLOCKS))
    assert bootspace.firmware_free() == FREE_BLOCKS * BLOCK


def test_with_none_above_the_kernels_reserve_the_firmware_room_is_its_free_count(computer, monkeypatch):
    monkeypatch.setattr(bootspace.os, "statvfs", statvfs(FREE_BLOCKS, above_reserve=0))
    assert bootspace.firmware_free() == FREE_BLOCKS * BLOCK


def test_no_firmware_storage_without_uefi(computer, monkeypatch):
    def missing(_path):
        raise FileNotFoundError
    monkeypatch.setattr(bootspace.os, "statvfs", missing)
    assert bootspace.firmware_free() is None


def test_only_linux_crash_reports_are_found(computer):
    report = put(computer, f"{bootspace.EFIVARS}/dump-type0-1-1-1700000000-C-{bootspace.CRASH_GUID}")
    put(computer, f"{bootspace.EFIVARS}/Boot0001-8be4df61-93ca-11d2-aa0d-00e098032b8c")
    put(computer, f"{bootspace.EFIVARS}/dump-type0-1-1-1700000000-C-8be4df61-93ca-11d2-aa0d-00e098032b8c")
    assert bootspace.crash_reports() == [report]


KERNEL, STARTUP_FILES = 10, 25


def test_one_version_takes_its_kernel_and_startup_files(computer):
    put(computer, "/usr/lib/modules/7.3.6/vmlinuz", b"k" * KERNEL)
    put(computer, "/usr/lib/modules/7.3.6/initramfs.img", b"i" * STARTUP_FILES)
    put(computer, "/usr/lib/modules/7.3.6/config", b"c" * 99)
    assert bootspace.copy_size("7.3.6") == KERNEL + STARTUP_FILES
    assert bootspace.copy_size("other") == 0


def test_the_boot_partition_is_low_only_with_less_room_than_one_version(computer, monkeypatch):
    (computer / "boot").mkdir()
    monkeypatch.setattr(bootspace.os.path, "ismount", lambda path: str(path) == str(computer / "boot"))
    monkeypatch.setattr(bootspace, "copy_size", lambda: 5 * BLOCK)
    monkeypatch.setattr(bootspace.os, "statvfs", statvfs(FREE_BLOCKS, above_reserve=1))
    assert bootspace.boot_low() == (FREE_BLOCKS * BLOCK, 5 * BLOCK, 100 * BLOCK)     # root may use the reserve
    monkeypatch.setattr(bootspace.os, "statvfs", statvfs(5))
    assert bootspace.boot_low() is None


def test_no_warning_when_the_boot_partition_is_not_mounted(computer, monkeypatch):
    monkeypatch.setattr(bootspace.os.path, "ismount", lambda _path: False)
    assert bootspace.boot_room() is None
    assert bootspace.boot_low() is None


def test_firmware_that_cannot_tell_its_room_gives_no_number(computer, monkeypatch):
    monkeypatch.setattr(bootspace.os, "statvfs", statvfs(0, size=1, blocks=0))
    assert bootspace.firmware_free() is None


def test_sizes_are_shown_in_kilobytes_as_fwupd_counts_them():
    assert bootspace.kb(30720) == "30.7"
    assert os.path.basename(bootspace.EFIVARS) == "efivars"
