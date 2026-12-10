"""The EFI boot entry renamer evenkeel-os-boot-label, run against a stand-in efibootmgr that keeps its entries."""
import json
import shutil
import types

import pytest
from shell_stand_ins import BUILD_FILES

BOOT_LABEL = BUILD_FILES / "evenkeel-os-boot-label"
UUID = "9a8b7c6d-0001-4e5f-8a9b-0123456789ab"
SHIM = "\\EFI\\fedora\\shimx64.efi"
OTHER_DISK = "11111111-2222-3333-4444-555555555555"
# efibootmgr as the script uses it: names as stored, BootOrder in capitals; -C leaves the order, -B drops from it
EFIBOOTMGR = '''#!/usr/bin/python3
import json, os, sys
path = os.environ["FAKE"] + "/boot.json"
data = json.load(open(path))
args = sys.argv[1:]
with open(os.environ["FAKE"] + "/calls", "a") as log:
    log.write("efibootmgr " + " ".join(args) + "\\n")
fault = os.environ.get("FAULT", "")
if not args:
    data["listings"] = data.get("listings", 0) + 1


def finish(code=0):
    json.dump(data, open(path, "w"))
    sys.exit(code)


if ("-v" in args and fault == "list") or (not args and str(data["listings"]) == os.environ.get("LISTING_FAILS")):
    finish(1)
if "-C" in args:
    if fault == "create":
        finish(1)
    if fault != "no-entry":
        taken = [int(name, 16) for name in data["entries"]]
        number = next("%04X" % free for free in range(0x10000) if free not in taken)
        label, loader = args[args.index("-L") + 1], args[args.index("-l") + 1]
        data["entries"][number] = {"label": label, "where": data["uuid"], "file": loader}
elif "-o" in args:
    if fault == "order":
        finish(1)
    wanted = [int(number, 16) for number in args[args.index("-o") + 1].split(",")]
    for number in wanted:
        if number not in [int(name, 16) for name in data["entries"]]:
            print("efibootmgr: entry %04X does not exist" % number, file=sys.stderr)
            finish(8)
    data["order"] = ["%04X" % number for number in wanted]
elif "-B" in args:
    if fault == "delete":
        finish(1)
    number = int(args[args.index("-b") + 1], 16)
    del data["entries"][next(name for name in data["entries"] if int(name, 16) == number)]
    data["order"] = [item for item in data["order"] if int(item, 16) != number]
else:
    print("BootCurrent: 0001")
    print("BootOrder: " + ",".join("%04X" % int(item, 16) for item in data["order"]) if data["order"]
          else "No BootOrder is set; firmware will attempt recovery")
    for number in sorted(data["entries"]):
        entry = data["entries"][number]
        label, where, file = entry["label"], entry["where"], entry["file"]
        path_part = f"\\tHD(1,GPT,{where},0x800,0x64000)/File({file})" if "-v" in args else ""
        print(f"Boot{number}* {label}{path_part}")
finish()
'''
FEDORA = {"label": "Fedora", "where": UUID, "file": SHIM}
OTHER_OS = {"label": "Windows", "where": OTHER_DISK, "file": "\\EFI\\Microsoft\\bootmgfw.efi"}
NAMED = {**FEDORA, "label": "EvenKeelOS"}
CREATE = f"efibootmgr -C -d /dev/nvme0n1 -p 1 -L EvenKeelOS -l {SHIM}"


@pytest.fixture
def boot(box, tmp_path):
    """The boot-label program on a made-up computer, with .start(...) and the .box of stand-ins."""
    for name, body in {"id": 'echo "${USER_ID:-0}"', "findmnt": '[ -z "$NO_ESP" ] && echo /dev/nvme0n1p1',
                       "lsblk": '[ -n "$LSBLK_EMPTY" ] && exit 0; [ -z "$LSBLK_FAILS" ] && echo nvme0n1',
                       "blkid": 'echo "${PARTUUID-9A8B7C6D-0001-4E5F-8A9B-0123456789AB}"',
                       "gettext": 'printf "%s" "$1"'}.items():
        box.stand_in(name, body)
    (tmp_path / "efi").mkdir()
    (tmp_path / "partition" / "nvme0n1p1").mkdir(parents=True)
    (tmp_path / "partition" / "nvme0n1p1" / "partition").write_text("1\n")
    efibootmgr = box.bin / "efibootmgr"
    efibootmgr.write_text(EFIBOOTMGR)
    efibootmgr.chmod(0o755)
    swaps = {"/sys/firmware/efi": tmp_path / "efi", "/sys/class/block": tmp_path / "partition"}
    program = box.program(BOOT_LABEL, swaps)
    state = tmp_path / "boot.json"

    def start(*args, entries, order=None, **env):
        """Runs the program: (process, entries left, order left, calls); order=[] is no BootOrder at all."""
        order = list(entries) if order is None else order
        state.write_text(json.dumps({"entries": entries, "order": order, "uuid": UUID}))
        done = box.execute(program, *args, FAKE=str(tmp_path), **env)
        left = json.loads(state.read_text())
        return done, left["entries"], left["order"], box.calls()
    return types.SimpleNamespace(start=start, box=box)


def changes(calls):
    """The calls that change the boot entries, without the listings."""
    return [call for call in calls if call.startswith("efibootmgr") and any(f" -{flag} " in call for flag in "CoB")]


def test_a_dry_run_lists_what_would_be_renamed_and_changes_nothing(boot):
    done, entries, _, calls = boot.start(entries={"0001": FEDORA, "0002": OTHER_OS})
    assert done.returncode == 0
    assert "This system's EFI partition: /dev/nvme0n1p1 (disk /dev/nvme0n1, partition 1)" in done.stdout
    assert 'Boot entries that will be renamed to "EvenKeelOS":\n   Boot0001  "Fedora"\n' in done.stdout
    assert "Boot0002" not in done.stdout
    assert "Dry run only. To make the change run:  sudo " in done.stdout
    assert done.stdout.rstrip().endswith("--apply")
    assert entries["0001"] == FEDORA
    assert changes(calls) == []


def test_apply_makes_a_new_entry_in_the_same_place_in_the_boot_order_and_removes_the_old_one(boot):
    done, entries, order, calls = boot.start("--apply", entries={"0001": OTHER_OS, "0002": FEDORA, "0003": OTHER_OS},
                                           order=["0003", "0002", "0001"])
    assert done.returncode == 0
    assert 'Renamed Boot0002 to Boot0000 ("EvenKeelOS").' in done.stdout
    assert sorted(entries) == ["0000", "0001", "0003"]
    assert entries["0000"]["label"] == "EvenKeelOS"
    assert order == ["0003", "0000", "0001"]
    assert changes(calls) == [f"efibootmgr -C -d /dev/nvme0n1 -p 1 -L EvenKeelOS -l {SHIM}",
                              "efibootmgr -o 0003,0000,0001", "efibootmgr -B -b 0002"]
    assert done.stdout.endswith("\nBootCurrent: 0001\nBootOrder: 0003,0000,0001\n"
                                "Boot0000* EvenKeelOS\nBoot0001* Windows\nBoot0003* Windows\n")


@pytest.mark.parametrize(("order", "first_order"), [
    (["0003", "0002", "0001"], "0003,0002,0000"),
    (["0001", "0002", "0003"], "0000,0002,0003"),
])
def test_several_old_entries_end_as_one_new_entry_in_the_place_of_the_first_in_the_boot_order(boot, order, first_order):
    old = {"0001": FEDORA, "0002": OTHER_OS, "0003": FEDORA}
    done, entries, order_after, calls = boot.start("--apply", entries=old, order=order)
    assert done.returncode == 0
    assert 'Renamed Boot0001 to Boot0000 ("EvenKeelOS").\nRenamed Boot0003 to Boot0000 ("EvenKeelOS").\n' in done.stdout
    assert (entries, order_after) == ({"0000": NAMED, "0002": OTHER_OS}, ["0000", "0002"])
    assert changes(calls) == [CREATE, f"efibootmgr -o {first_order}", "efibootmgr -B -b 0001",
                              "efibootmgr -o 0000,0002", "efibootmgr -B -b 0003"]


@pytest.mark.parametrize(("order", "order_left"), [
    (["0003", "0001", "0002"], ["0003", "0002"]),
    (["0002", "0003", "0001"], ["0002", "0003"]),
])
def test_an_entry_already_named_is_reused_and_takes_the_place_of_the_old_one(boot, order, order_left):
    done, entries, order_after, calls = boot.start("--apply", entries={"0001": FEDORA, "0002": NAMED, "0003": OTHER_OS},
                                                 order=order)
    assert done.returncode == 0
    assert 'Renamed Boot0001 to Boot0002 ("EvenKeelOS").' in done.stdout
    assert entries == {"0002": NAMED, "0003": OTHER_OS}
    assert order_after == order_left
    assert changes(calls) == [f"efibootmgr -o {','.join(order_left)}", "efibootmgr -B -b 0001"]


def test_an_entry_already_named_ahead_of_the_old_one_stays_ahead_and_the_old_one_leaves_the_order(boot):
    done, entries, order, calls = boot.start("--apply", entries={"0001": NAMED, "0002": OTHER_OS, "0003": FEDORA})
    assert done.returncode == 0
    assert (entries, order) == ({"0001": NAMED, "0002": OTHER_OS}, ["0001", "0002"])
    assert changes(calls) == ["efibootmgr -o 0001,0002", "efibootmgr -B -b 0003"]


def test_with_two_entries_already_named_the_first_one_is_reused(boot):
    done, entries, order, calls = boot.start("--apply", entries={"0001": FEDORA, "0002": NAMED, "0003": NAMED})
    assert done.returncode == 0
    assert 'Renamed Boot0001 to Boot0002 ("EvenKeelOS").' in done.stdout
    assert (entries, order) == ({"0002": NAMED, "0003": NAMED}, ["0002", "0003"])
    assert changes(calls) == ["efibootmgr -o 0002,0003", "efibootmgr -B -b 0001"]


@pytest.mark.parametrize(("start", "order", "left"), [
    ({"0001": OTHER_OS, "0002": FEDORA}, ["0001"], ({"0000": NAMED, "0001": OTHER_OS}, ["0001"], [])),
    ({"0001": NAMED, "0002": FEDORA}, ["0001"], ({"0001": NAMED}, ["0001"], [])),
    ({"0001": FEDORA, "0002": FEDORA}, ["0001"], ({"0000": NAMED}, ["0000"], ["efibootmgr -o 0000"])),
])
def test_an_old_entry_that_is_not_in_the_boot_order_leaves_the_order_as_it_is(boot, start, order, left):
    done, entries, order_after, calls = boot.start("--apply", entries=start, order=order)
    assert done.returncode == 0
    assert (entries, order_after, [call for call in calls if call.startswith("efibootmgr -o ")]) == left


def test_a_number_in_the_boot_order_with_no_entry_is_dropped_from_the_new_order(boot):
    done, entries, order, calls = boot.start("--apply", entries={"0001": FEDORA, "0002": OTHER_OS},
                                           order=["0005", "0001", "0002"])
    assert done.returncode == 0
    assert (entries, order) == ({"0000": NAMED, "0002": OTHER_OS}, ["0000", "0002"])
    assert changes(calls) == [CREATE, "efibootmgr -o 0000,0002", "efibootmgr -B -b 0001"]


def test_an_old_entry_stored_in_lower_case_is_replaced_in_its_place_in_the_boot_order(boot):
    done, entries, order, calls = boot.start("--apply", entries={"000a": FEDORA, "0002": OTHER_OS},
                                           order=["000A", "0002"])
    assert done.returncode == 0
    assert 'Renamed Boot000a to Boot0000 ("EvenKeelOS").' in done.stdout
    assert (entries, order) == ({"0000": NAMED, "0002": OTHER_OS}, ["0000", "0002"])
    assert changes(calls) == [CREATE, "efibootmgr -o 0000,0002", "efibootmgr -B -b 000a"]


def test_an_entry_already_named_and_stored_in_lower_case_is_reused_without_a_duplicate_in_the_order(boot):
    done, entries, order, calls = boot.start("--apply", entries={"0001": FEDORA, "000b": NAMED, "0002": OTHER_OS},
                                           order=["0001", "000B", "0002"])
    assert done.returncode == 0
    assert 'Renamed Boot0001 to Boot000b ("EvenKeelOS").' in done.stdout
    assert (entries, order) == ({"000b": NAMED, "0002": OTHER_OS}, ["000B", "0002"])
    assert changes(calls) == ["efibootmgr -o 000B,0002", "efibootmgr -B -b 0001"]


def test_without_a_boot_order_the_entry_is_renamed_and_no_order_is_written(boot):
    done, entries, order, calls = boot.start("--apply", entries={"0001": FEDORA, "0002": OTHER_OS}, order=[])
    assert done.returncode == 0
    assert (entries, order) == ({"0000": NAMED, "0002": OTHER_OS}, [])
    assert "No BootOrder is set; firmware will attempt recovery\n" in done.stdout
    assert changes(calls) == [CREATE, "efibootmgr -B -b 0001"]


def test_a_shim_entry_on_another_disk_is_left_alone(boot):
    elsewhere = {**FEDORA, "where": OTHER_DISK}
    done, entries, order, calls = boot.start("--apply", entries={"0001": FEDORA, "0002": elsewhere})
    assert done.returncode == 0
    assert (entries, order) == ({"0000": NAMED, "0002": elsewhere}, ["0000", "0002"])
    assert changes(calls) == [CREATE, "efibootmgr -o 0000,0002", "efibootmgr -B -b 0001"]


def test_nothing_to_do_when_every_entry_is_already_named(boot):
    done, _, _, calls = boot.start("--apply", entries={"0001": NAMED})
    assert (done.returncode, done.stdout) == (0, "The boot entry is already named EvenKeelOS. Nothing to do.\n")
    assert changes(calls) == []


def test_nothing_to_do_when_no_entry_points_at_this_partition(boot):
    done, _, _, calls = boot.start("--apply", entries={"0002": OTHER_OS})
    assert (done.returncode, done.stdout) == (0, "No boot entry for this system was found. Nothing to do.\n")
    assert changes(calls) == []


NOT_CREATED = "The new entry was not created. The old one was left alone."
NO_NEW_ENTRY = "No new entry shows in the boot entries. The old one was left alone."
UNREADABLE_AFTER = "A new entry was made, but the boot entries could not be read. Check them with efibootmgr."
ENTRIES = {"0001": FEDORA, "0002": OTHER_OS}
ONE_OLD = (ENTRIES, None)
WITH_NEW = {"0000": NAMED, **ENTRIES}
ORDER = "efibootmgr -o 0000,0002"
DELETE = "efibootmgr -B -b 0001"
HAS_NAMED = ({"0001": FEDORA, "0002": NAMED, "0003": OTHER_OS}, ["0003", "0001", "0002"])
REMOVE_FAILED = ("Removing the old entry Boot0001 did not finish. Boot{} is the EvenKeelOS entry. "
                 "Check them with efibootmgr.")
ORDER_NAMED = "efibootmgr -o 0003,0002"
TWO_OLD = ({"0001": FEDORA, "0002": FEDORA}, None)
ONE_OLD_LEFT = {"0000": NAMED, "0002": FEDORA}


@pytest.mark.parametrize(("start", "env", "message", "after"), [
    (ONE_OLD, {"LISTING_FAILS": "1"}, "Could not read the boot entries.", (ENTRIES, ["0001", "0002"], [])),
    (ONE_OLD, {"FAULT": "create"}, NOT_CREATED, (ENTRIES, ["0001", "0002"], [CREATE])),
    (ONE_OLD, {"LISTING_FAILS": "2"}, UNREADABLE_AFTER, (WITH_NEW, ["0001", "0002"], [CREATE])),
    (ONE_OLD, {"FAULT": "no-entry"}, NO_NEW_ENTRY, (ENTRIES, ["0001", "0002"], [CREATE])),
    (ONE_OLD, {"FAULT": "order"}, "Could not change the boot order. Boot0001 and Boot0000 are both still there.",
     (WITH_NEW, ["0001", "0002"], [CREATE, ORDER])),
    (ONE_OLD, {"FAULT": "delete"}, REMOVE_FAILED.format("0000"),
     (WITH_NEW, ["0000", "0002"], [CREATE, ORDER, DELETE])),
    (ONE_OLD, {"LISTING_FAILS": "3"}, "Could not read the boot entries.",
     ({"0000": NAMED, "0002": OTHER_OS}, ["0000", "0002"], [CREATE, ORDER, DELETE])),
    (HAS_NAMED, {"FAULT": "order"},
     "Could not change the boot order. Boot0001 and Boot0002 are both still there.",
     (HAS_NAMED[0], ["0003", "0001", "0002"], [ORDER_NAMED])),
    (HAS_NAMED, {"FAULT": "delete"}, REMOVE_FAILED.format("0002"),
     (HAS_NAMED[0], ["0003", "0002"], [ORDER_NAMED, DELETE])),
    (TWO_OLD, {"LISTING_FAILS": "3"}, "Could not read the boot entries.",
     (ONE_OLD_LEFT, ["0000", "0002"], [CREATE, ORDER, DELETE])),
])
def test_a_step_that_fails_says_so_and_stops_where_it_was(boot, start, env, message, after):
    entries, order = start
    done, entries, order_left, calls = boot.start("--apply", entries=entries, order=order, **env)
    assert done.returncode == 1
    assert done.stdout.splitlines()[-1] == message
    assert (entries, order_left, changes(calls)) == after


@pytest.mark.parametrize(("env", "message", "asked"), [
    ({"LSBLK_FAILS": "yes"}, "Could not read the EFI partition details.", []),
    ({"LSBLK_EMPTY": "yes"}, "Could not read the EFI partition details.", []),
    ({"FAULT": "list"}, "Could not read the boot entries.", ["efibootmgr -v"]),
])
def test_a_lookup_that_fails_is_told_and_nothing_is_changed(boot, env, message, asked):
    done, entries, order, calls = boot.start("--apply", entries={"0001": FEDORA}, **env)
    assert done.returncode == 1
    assert done.stdout.splitlines()[-1] == message
    assert (entries, order) == ({"0001": FEDORA}, ["0001"])
    assert [call for call in calls if call.startswith("efibootmgr")] == asked


@pytest.mark.parametrize(("env", "message"), [
    ({"USER_ID": "1000"}, "Run with sudo."),
    ({"NO_ESP": "yes"}, "Could not find the EFI partition at /boot/efi."),
    ({"PARTUUID": ""}, "Could not read the EFI partition details."),
])
def test_a_computer_that_cannot_be_changed_is_told_why(boot, env, message):
    done, _, _, calls = boot.start("--apply", entries={"0001": FEDORA}, **env)
    assert (done.returncode, done.stdout) == (1, message + "\n")
    assert changes(calls) == []


def test_an_unreadable_partition_number_is_told_too(boot):
    (boot.box.root / "partition" / "nvme0n1p1" / "partition").unlink()
    done, _, _, calls = boot.start("--apply", entries={"0001": FEDORA})
    assert (done.returncode, done.stdout) == (1, "Could not read the EFI partition details.\n")
    assert changes(calls) == []


def test_a_computer_without_efibootmgr_is_told_so(boot):
    (boot.box.bin / "efibootmgr").unlink()
    done, _, _, _ = boot.start("--apply", entries={"0001": FEDORA}, shell=shutil.which("bash"), path=str(boot.box.bin))
    assert (done.returncode, done.stdout) == (1, "efibootmgr is not installed.\n")


def test_a_computer_not_booted_in_uefi_mode_is_left_alone(boot):
    (boot.box.root / "efi").rmdir()
    done, _, _, calls = boot.start("--apply", entries={"0001": FEDORA})
    assert (done.returncode, done.stdout) == (0, "Not booted in UEFI mode. Nothing to do.\n")
    assert not [call for call in calls if call.startswith("efibootmgr")]
