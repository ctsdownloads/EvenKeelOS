"""Room for what starting the computer needs: the firmware's own storage, and the partition with the kernels."""
import os

from evenkeel_os_health import host_path

# The biggest Secure Boot update fwupd has been seen asking room for is 30.7 kB.
FIRMWARE_NEEDED = 32 * 1024
# Linux's crash reports in the firmware's storage (LINUX_EFI_CRASH_GUID); safe to delete.
CRASH_GUID = "cfc8fc79-be2e-4ddc-97f0-9f98bfe298a0"
EFIVARS = "/sys/firmware/efi/efivars"
BOOT = "/boot"


def firmware_free():
    """Bytes free in the firmware's storage, as the firmware tells it (fwupd reads the same); None if not UEFI."""
    try:
        st = os.statvfs(host_path(EFIVARS))
    except OSError:
        return None
    # as fwupd reads it: no size means unknown, and none above the kernel's reserve means its free count
    return (st.f_bavail or st.f_bfree) * st.f_bsize if st.f_blocks else None


def crash_reports():
    """Crash reports a Linux system saved in the firmware's storage."""
    return sorted(host_path(EFIVARS).glob(f"dump-*-{CRASH_GUID}"))


def copy_size(release=None):
    """Bytes one version's kernel and startup files take in the boot partition."""
    folder = host_path("/usr/lib/modules") / (release or os.uname().release)
    return sum(f.stat().st_size for f in (folder / "vmlinuz", folder / "initramfs.img") if f.is_file())


def boot_room():
    """(free, needed for one new version, size) of the boot partition in bytes; None when it isn't mounted."""
    boot = host_path(BOOT)
    if not os.path.ismount(boot):
        return None
    st = os.statvfs(boot)
    # updates write as root, which may use the room ext4 keeps back for root
    return st.f_bfree * st.f_frsize, copy_size(), st.f_blocks * st.f_frsize


def boot_low():
    """boot_room() when there's less room than one new version needs; else None."""
    room = boot_room()
    return room if room and room[0] < room[1] else None


def kb(n):
    """Bytes as kilobytes (1000 bytes) with one decimal, the way fwupd counts them."""
    return f"{n / 1000:.1f}"
