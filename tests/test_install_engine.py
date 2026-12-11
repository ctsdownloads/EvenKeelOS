import json
import os
import subprocess
import sys
import types
from pathlib import Path

import evenkeel_os_ui
import pytest
from package_fakes import recorder

DISK = "/dev/sdx"
OLD_PARTS = ["/dev/sdx1", "/dev/sdx2"]
NEW_PARTS = ["/dev/sdx1", "/dev/sdx2", "/dev/sdx3"]
ESP, BOOT, ROOT = NEW_PARTS
OPENED_NAME = "luks-1234-abcd"
LUKS_UUID = "1234-abcd"
BOOT_UUID = "boot-uuid"
KEYMAP = "us"
KARGS = ["rhgb", "quiet", "vconsole.keymap=us"]
DEPLOY_NAME = "/ostree/deploy/default/deploy/abc.0"
PRIVATE_FILE = 0o600
ROOT_PASSWORD_STEP = 2
PRIVATE_FOLDER = 0o700
FULL_NAME = "Pat Example"
SFDISK_FEED = ('label: gpt\nsize=600MiB, type=U, name="EFI System"\nsize=2GiB, type=L, name=boot\n'
               "type=L, name=root\n")
DCONF_PROFILE = "user-db:user\nsystem-db:local\n"
CHOICES = {"experience": "windows", "boot_layout": "us", "time_automatic": True, "encrypt": False,
           "disk_password": "disk secret", "timezone": "", "time_servers": [], "clock_24": False, "layout": "current",
           "layouts": ["us"], "locale": "en_US.UTF-8", "hostname": "box", "admin": False, "full_name": FULL_NAME,
           "username": "pat", "user_password": "user secret", "root_password": "", "disk": DISK, "disk_identity": "id"}


@pytest.fixture
def engine(monkeypatch, tmp_path):
    """The install engine, loaded with the installer's own modules replaced and every path moved into tmp_path."""
    fake_data = types.ModuleType("data")
    fake_data.LOG = str(tmp_path / "install.log")
    fake_data.lsblk = None        # set by the tests that read the disk
    fake_i18n = types.ModuleType("i18n")
    fake_i18n._ = fake_i18n.N_ = lambda text: text
    monkeypatch.setitem(sys.modules, "data", fake_data)
    monkeypatch.setitem(sys.modules, "i18n", fake_i18n)
    program = evenkeel_os_ui.load_program("iso/src/evenkeel-os-install-engine", "install_engine")
    monkeypatch.setattr(program, "TARGET", str(tmp_path / "target"))
    monkeypatch.setattr(program, "CMDLINE", str(tmp_path / "cmdline"))
    monkeypatch.setattr(program, "PREPARE_ROOT", str(tmp_path / "prepare-root.conf"))
    monkeypatch.setattr(program, "LIVE_NETWORKS", str(tmp_path / "live-networks"))
    return program


@pytest.fixture
def fed(monkeypatch, commands):
    """What was typed into each command that was given something: {the command line: its standard input}."""
    seen = {}

    def note_input(cmd, *args, **kwargs):
        if kwargs.get("input") is not None:
            seen[" ".join(cmd)] = kwargs["input"]
        return commands(cmd, *args, **kwargs)
    monkeypatch.setattr(subprocess, "run", note_input)
    return seen


def logged(engine):
    """The log's lines, without their times."""
    return [line.split(" ", 1)[1] for line in Path(engine.data.LOG).read_text().splitlines()]


def said(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def layout(disk, parts=()):
    """The disk as lsblk lists it."""
    return [{"path": disk, "type": "disk", "children": [{"path": p, "type": "part"} for p in parts]}]


def stage_calls(monkeypatch, engine, results):
    """Replace each named function of the engine with one that notes its call and gives back its result."""
    calls = []
    for name, result in results.items():
        monkeypatch.setattr(engine, name, recorder(calls, name, {name: result}))
    return calls


def test_a_command_that_may_fail_is_logged_with_its_answer_and_given_back(engine, commands):
    commands.answer("umount", returncode=32, stderr="not mounted\n")
    assert engine.try_logged("umount", "/x").returncode == commands.answers[-1][1].returncode
    assert logged(engine) == ["$ umount /x", "not mounted"]


def test_a_command_that_has_to_work_stops_the_install_with_its_last_line_of_complaint(engine, commands):
    commands.answer("umount", returncode=32, stderr="first\nnot mounted\n")
    with pytest.raises(engine.StopError, match="umount did not finish: not mounted"):
        engine.run_logged("umount", "/x")


def test_the_file_systems_are_loaded_first_in_order(engine, commands):
    commands.answer("modprobe")
    engine.load_file_systems()
    assert commands.ran == [["modprobe", "xfs"], ["modprobe", "ext4"], ["modprobe", "vfat"]]


def test_a_file_system_that_will_not_load_stops_the_install_with_its_name(engine, commands):
    commands.answer("modprobe")
    commands.answer("modprobe", "ext4", returncode=1)
    with pytest.raises(engine.StopError, match="The ext4 file system could not be loaded") as stopped:
        engine.load_file_systems()
    assert stopped.value.english == "The ext4 file system could not be loaded, so the disk can't be prepared."
    assert commands.ran == [["modprobe", "xfs"], ["modprobe", "ext4"]]


def test_the_disk_is_freed_erased_and_cut_into_the_three_partitions(engine, commands, fed, monkeypatch, capsys):
    lsblk_answers = [layout(DISK), layout(DISK, OLD_PARTS), layout(DISK, NEW_PARTS)]
    monkeypatch.setattr(engine.data, "lsblk", lambda *_devices: lsblk_answers.pop(0))
    for program in ("wipefs", "sfdisk", "udevadm"):
        commands.answer(program)
    assert engine.make_partitions(DISK) == NEW_PARTS
    assert commands.ran == [
        ["wipefs", "--all", "--force", "/dev/sdx1"], ["wipefs", "--all", "--force", "/dev/sdx2"],
        ["wipefs", "--all", "--force", DISK],
        ["sfdisk", "--wipe", "always", "--wipe-partitions", "always", DISK], ["udevadm", "settle"]]
    assert fed["sfdisk --wipe always --wipe-partitions always /dev/sdx"] == SFDISK_FEED
    assert said(capsys) == [{"progress": 0.02, "step": "Freeing the disk"},
                            {"progress": 0.05, "step": "Erasing the disk"},
                            {"progress": 0.08, "step": "Making the partitions"}]
    assert lsblk_answers == []


def test_a_disk_that_does_not_show_three_new_partitions_stops_the_install(engine, commands, monkeypatch):
    lsblk_answers = [layout(DISK), layout(DISK), layout(DISK, OLD_PARTS)]
    monkeypatch.setattr(engine.data, "lsblk", lambda *_devices: lsblk_answers.pop(0))
    for program in ("wipefs", "sfdisk", "udevadm"):
        commands.answer(program)
    with pytest.raises(engine.StopError, match="The new partitions did not show up."):
        engine.make_partitions(DISK)
    assert commands.ran[-1] == ["udevadm", "settle"]


@pytest.mark.parametrize(("cmdline", "extra"), [("quiet nomodeset root=x", ["nomodeset"]), ("quiet root=x", []),
                                                ("quiet xnomodeset", [])])
def test_the_kernel_arguments_keep_nomodeset_only_when_the_stick_started_with_it(engine, cmdline, extra):
    Path(engine.CMDLINE).write_text(cmdline + "\n")
    assert engine.kernel_arguments(KEYMAP) == [*KARGS, *extra]


def test_the_root_partition_is_encrypted_opened_and_its_name_given_back(engine, commands, fed, capsys):
    commands.answer("cryptsetup")
    commands.answer("cryptsetup", "luksUUID", stdout=f"{LUKS_UUID}\n")
    assert engine.encrypt_root(ROOT, "disk secret") == OPENED_NAME
    assert commands.ran == [
        ["cryptsetup", "luksFormat", "--type", "luks2", "--batch-mode", "--key-file=-", ROOT],
        ["cryptsetup", "luksUUID", ROOT], ["cryptsetup", "open", "--key-file=-", ROOT, OPENED_NAME]]
    assert fed["cryptsetup luksFormat --type luks2 --batch-mode --key-file=- /dev/sdx3"] == "disk secret"
    assert fed[f"cryptsetup open --key-file=- /dev/sdx3 {OPENED_NAME}"] == "disk secret"
    assert engine.OPENED == [OPENED_NAME]
    assert said(capsys) == [{"progress": 0.15, "step": "Encrypting the disk"}]
    assert "disk secret" not in Path(engine.data.LOG).read_text()


def test_a_volume_that_will_not_open_is_not_listed_as_open(engine, commands):
    commands.answer("cryptsetup")
    commands.answer("cryptsetup", "luksUUID", stdout=f"{LUKS_UUID}\n")
    commands.answer("cryptsetup", "open", returncode=1, stderr="no key")
    with pytest.raises(engine.StopError, match="cryptsetup did not finish: no key"):
        engine.encrypt_root(ROOT, "disk secret")
    assert engine.OPENED == []


def test_partitions_are_formatted_and_the_root_is_used_as_it_is_without_encryption(engine, commands, capsys):
    Path(engine.CMDLINE).write_text("quiet\n")
    commands.answer("mkfs.fat")
    commands.answer("mkfs.ext4")
    commands.answer("mkfs.xfs")
    assert engine.format_partitions(NEW_PARTS, CHOICES, KEYMAP) == (ROOT, KARGS)
    assert commands.ran == [["mkfs.fat", "-F", "32", "-n", "EFI", ESP],
                            ["mkfs.ext4", "-q", "-F", "-L", "boot", BOOT],
                            ["mkfs.xfs", "-q", "-f", "-L", "root", ROOT]]
    assert said(capsys) == [{"progress": 0.12, "step": "Formatting"}]


def test_an_encrypted_root_is_formatted_inside_its_opened_volume_and_named_in_the_kernel_arguments(
        engine, commands, fed):
    Path(engine.CMDLINE).write_text("quiet nomodeset\n")
    for program in ("mkfs.fat", "mkfs.ext4", "mkfs.xfs", "cryptsetup"):
        commands.answer(program)
    commands.answer("cryptsetup", "luksUUID", stdout=f"{LUKS_UUID}\n")
    root_fs, kargs = engine.format_partitions(NEW_PARTS, {**CHOICES, "encrypt": True}, KEYMAP)
    assert root_fs == f"/dev/mapper/{OPENED_NAME}"
    assert kargs == [*KARGS, "nomodeset", f"rd.luks.uuid={OPENED_NAME}"]
    assert commands.ran == [
        ["mkfs.fat", "-F", "32", "-n", "EFI", ESP], ["mkfs.ext4", "-q", "-F", "-L", "boot", BOOT],
        ["cryptsetup", "luksFormat", "--type", "luks2", "--batch-mode", "--key-file=-", ROOT],
        ["cryptsetup", "luksUUID", ROOT], ["cryptsetup", "open", "--key-file=-", ROOT, OPENED_NAME],
        ["mkfs.xfs", "-q", "-f", "-L", "root", f"/dev/mapper/{OPENED_NAME}"]]
    assert fed["cryptsetup luksFormat --type luks2 --batch-mode --key-file=- /dev/sdx3"] == "disk secret"


def test_the_partitions_are_mounted_under_the_target_and_the_boot_uuid_is_given_back(engine, commands, tmp_path):
    for program in ("mount", "blkid"):
        commands.answer(program)
    commands.answer("blkid", stdout=f"{BOOT_UUID}\n")
    target = tmp_path / "target"
    assert engine.mount_target("/dev/mapper/root", BOOT, ESP) == BOOT_UUID
    assert commands.ran == [["mount", "-t", "xfs", "/dev/mapper/root", str(target)],
                            ["mount", "-t", "ext4", BOOT, f"{target}/boot"],
                            ["mount", "-t", "vfat", ESP, f"{target}/boot/efi"],
                            ["blkid", "-s", "UUID", "-o", "value", BOOT]]
    assert (target / "boot" / "efi").is_dir()


def bootc_install(engine, tmp_path, karg_words=("--karg=rhgb",)):
    """The bootc command copy_system runs when the boot menu has the given kernel arguments."""
    return ["bootc", "install", "to-filesystem", "--bootloader=grub", "--skip-finalize", *karg_words,
            f"--boot-mount-spec=UUID={BOOT_UUID}", f"--source-imgref=containers-storage:{engine.IMAGE}",
            f"--target-imgref={engine.IMAGE}", str(tmp_path / "target")]


def test_the_system_is_copied_with_bootc_and_the_ostree_file_is_made_when_it_is_missing(
        engine, commands, tmp_path, capsys):
    commands.answer("bootc")
    engine.copy_system(["rhgb", "quiet"], BOOT_UUID)
    assert commands.ran == [bootc_install(engine, tmp_path, ("--karg=rhgb", "--karg=quiet"))]
    assert Path(engine.PREPARE_ROOT).read_text() == "[ostree]\nsysroot=/sysroot\n"
    assert said(capsys) == [{"pulse": True, "step": "Copying EvenKeelOS to the disk"}]
    assert [line for line in logged(engine) if line.startswith("wrote ")] == [f"wrote {engine.PREPARE_ROOT}"]


def test_an_ostree_file_that_is_already_there_is_left_alone(engine, commands, tmp_path):
    Path(engine.PREPARE_ROOT).write_text("mine\n")
    commands.answer("bootc")
    engine.copy_system(["rhgb"], BOOT_UUID)
    assert Path(engine.PREPARE_ROOT).read_text() == "mine\n"
    assert commands.ran == [bootc_install(engine, tmp_path)]


def test_a_copy_that_fails_stops_the_install_with_its_own_message(engine, commands):
    Path(engine.PREPARE_ROOT).write_text("mine\n")
    commands.answer("bootc", returncode=1, stderr="disk full")
    with pytest.raises(engine.StopError) as stopped:
        engine.copy_system(["rhgb"], BOOT_UUID)
    assert str(stopped.value) == "Copying EvenKeelOS to the disk failed."


@pytest.mark.parametrize(("menu", "expected"), [
    ("set boot_counter=2\n", "boot menu has the rollback counter"),
    ("menuentry x {}\n", "WARNING: boot menu has no rollback counter; automatic rollback won't work on this install")])
def test_the_log_says_whether_the_boot_menu_has_the_rollback_counter(engine, tmp_path, menu, expected):
    grub = tmp_path / "target" / "boot" / "grub2"
    grub.mkdir(parents=True)
    (grub / "grub.cfg").write_text(menu)
    engine.log_rollback_counter()
    assert logged(engine) == [expected]


def test_an_unreadable_boot_menu_is_logged_and_counts_as_having_no_counter(engine):
    engine.log_rollback_counter()
    lines = logged(engine)
    assert lines[0].startswith("the boot menu couldn't be read: ")
    assert lines[1].startswith("WARNING: boot menu has no rollback counter")


INSTALL_RESULTS = {"chosen_disk": DISK, "console_keymap": KEYMAP, "set_clock": None, "load_file_systems": None,
                   "make_partitions": NEW_PARTS, "format_partitions": ("/dev/mapper/root", KARGS),
                   "mount_target": BOOT_UUID, "copy_system": None, "log_rollback_counter": None, "configure": None}


def test_an_install_runs_each_stage_in_order_with_what_the_one_before_gave(engine, commands, monkeypatch, capsys):
    commands.answer("bootc")
    calls = stage_calls(monkeypatch, engine, INSTALL_RESULTS)
    engine.install(CHOICES)
    assert calls == [
        ("chosen_disk", (CHOICES,), {}), ("console_keymap", ("us",), {}), ("load_file_systems", (), {}),
        ("make_partitions", (DISK,), {}), ("format_partitions", (NEW_PARTS, CHOICES, KEYMAP), {}),
        ("mount_target", ("/dev/mapper/root", BOOT, ESP), {}), ("copy_system", (KARGS, BOOT_UUID), {}),
        ("log_rollback_counter", (), {}), ("configure", (CHOICES, KEYMAP), {})]
    assert commands.ran == [["bootc", "install", "finalize", engine.TARGET]]
    assert said(capsys) == [{"progress": 0.85, "step": "Setting up the new system"},
                            {"progress": 0.95, "step": "Finishing"}]


def test_a_clock_set_by_hand_is_set_before_anything_else_is_loaded(engine, commands, monkeypatch):
    commands.answer("bootc")
    calls = stage_calls(monkeypatch, engine, INSTALL_RESULTS)
    by_hand = {**CHOICES, "time_automatic": False}
    engine.install(by_hand)
    assert [name for name, _args, _kwargs in calls[:4]] == ["chosen_disk", "console_keymap", "set_clock",
                                                            "load_file_systems"]
    assert calls[2] == ("set_clock", (by_hand,), {})


def test_an_experience_that_is_not_windows_or_linux_stops_before_the_disk_is_looked_at(engine, monkeypatch):
    calls = stage_calls(monkeypatch, engine, INSTALL_RESULTS)
    with pytest.raises(engine.StopError, match="Unknown experience mac."):
        engine.install({**CHOICES, "experience": "mac"})
    assert calls == []


def test_a_linux_experience_is_installed_too(engine, commands, monkeypatch):
    commands.answer("bootc")
    calls = stage_calls(monkeypatch, engine, INSTALL_RESULTS)
    engine.install({**CHOICES, "experience": "linux"})
    assert calls[0][0] == "chosen_disk"
    assert calls[-1][0] == "configure"


def test_an_install_that_cannot_finish_says_so(engine, commands, monkeypatch):
    commands.answer("bootc", returncode=1)
    stage_calls(monkeypatch, engine, INSTALL_RESULTS)
    with pytest.raises(engine.StopError, match="The install could not be finished."):
        engine.install(CHOICES)


def test_the_new_systems_folder_and_stateroot_are_found(engine, commands):
    commands.answer("ostree", stdout=f"{DEPLOY_NAME}\n")
    assert engine.find_deployment() == (engine.TARGET + DEPLOY_NAME, "default")
    assert commands.ran == [["ostree", "admin", f"--sysroot={engine.TARGET}", "--print-current-dir"]]


def test_a_folder_that_already_starts_with_the_target_is_not_prefixed_again(engine, commands):
    commands.answer("ostree", stdout=f"{engine.TARGET}{DEPLOY_NAME}\n")
    assert engine.find_deployment() == (engine.TARGET + DEPLOY_NAME, "default")


def origin_file(engine, text):
    path = Path(engine.TARGET) / "ostree" / "deploy" / "default" / "deploy" / "abc.0.origin"
    path.parent.mkdir(parents=True)
    path.write_text(text)
    return path


def test_the_origin_is_changed_to_the_signed_image_and_nothing_else(engine):
    path = origin_file(engine, "[origin]\ncontainer-image-reference=ostree-unverified-registry:x\nother=1\n")
    engine.use_signed_updates()
    assert path.read_text() == f"[origin]\ncontainer-image-reference={engine.SIGNED}\nother=1\n"
    assert logged(engine) == [f"wrote {path}"]


@pytest.mark.parametrize("text", ["[origin]\nother=1\n",
                                  "container-image-reference=a\ncontainer-image-reference=b\n"])
def test_an_origin_without_exactly_one_image_line_stops_the_install_and_is_left_as_it_was(engine, text):
    path = origin_file(engine, text)
    with pytest.raises(engine.StopError, match="could not be set to take signed updates"):
        engine.use_signed_updates()
    assert path.read_text() == text


@pytest.mark.parametrize(("layout_ids", "expected_lines"), [
    (["us"], ['        Option "XkbLayout" "us"\n']),
    (["us(intl)", "de"], ['        Option "XkbLayout" "us,de"\n', '        Option "XkbVariant" "intl,"\n']),
    (["us", "de(nodeadkeys)"],
     ['        Option "XkbLayout" "us,de"\n', '        Option "XkbVariant" ",nodeadkeys"\n'])])
def test_the_keyboard_settings_list_each_layout_and_a_variant_line_only_when_one_has_a_variant(
        layout_ids, expected_lines, engine):
    expected = ('Section "InputClass"\n        Identifier "system-keyboard"\n        MatchIsKeyboard "on"\n'
                + "".join(expected_lines) + "EndSection\n")
    assert engine.keyboard_conf(layout_ids) == expected


def test_the_live_networks_are_copied_private_and_counted_in_the_log(engine, tmp_path):
    live = tmp_path / "live-networks"
    live.mkdir()
    (live / "home.nmconnection").write_text("home")
    (live / "work.nmconnection").write_text("work")
    (live / "notes.txt").write_text("not a network")
    deploy = tmp_path / "deploy"
    engine.copy_networks(str(deploy))
    folder = deploy / engine.NETWORKS
    assert sorted(p.name for p in folder.iterdir()) == ["home.nmconnection", "work.nmconnection"]
    assert (folder / "home.nmconnection").read_text() == "home"
    assert (folder / "work.nmconnection").stat().st_mode & 0o777 == PRIVATE_FILE
    assert folder.stat().st_mode & 0o777 == PRIVATE_FOLDER
    assert logged(engine) == ["copied 2 saved network connection(s)"]


def test_no_live_networks_still_makes_the_folder_and_says_none_were_copied(engine, tmp_path):
    deploy = tmp_path / "deploy"
    engine.copy_networks(str(deploy))
    assert list((deploy / engine.NETWORKS).iterdir()) == []
    assert logged(engine) == ["copied 0 saved network connection(s)"]


@pytest.fixture
def etc(tmp_path):
    folder = tmp_path / "etc"
    folder.mkdir()
    return folder


def only_berlin_is_known(engine, monkeypatch):
    monkeypatch.setattr(engine.zoneinfo, "available_timezones", lambda: {"Europe/Berlin"})


CHRONY = "pool 2.example.pool.ntp.org iburst\nserver old.example iburst\nkeyfile /etc/chrony.keys\n"


def test_a_time_zone_becomes_the_new_systems_localtime_link_replacing_an_old_one(engine, etc, monkeypatch):
    only_berlin_is_known(engine, monkeypatch)
    (etc / "localtime").symlink_to("../usr/share/zoneinfo/UTC")
    engine.configure_time({**CHOICES, "timezone": "Europe/Berlin"}, str(etc))
    assert os.readlink(etc / "localtime") == "../usr/share/zoneinfo/Europe/Berlin"
    assert not (etc / "systemd").exists()


def test_a_time_zone_the_system_does_not_know_stops_the_install(engine, etc, monkeypatch):
    only_berlin_is_known(engine, monkeypatch)
    with pytest.raises(engine.StopError, match="Unknown time zone Mars/Base."):
        engine.configure_time({**CHOICES, "timezone": "Mars/Base"}, str(etc))
    assert not (etc / "localtime").exists()


def test_no_time_zone_leaves_localtime_alone(engine, etc):
    engine.configure_time(CHOICES, str(etc))
    assert list(etc.iterdir()) == []


def test_chosen_time_servers_replace_the_pool_and_server_lines_and_keep_the_rest(engine, etc):
    (etc / "chrony.conf").write_text(CHRONY)
    engine.configure_time({**CHOICES, "time_servers": ["a.example", "b.example"]}, str(etc))
    assert (etc / "chrony.conf").read_text() == (
        "server a.example iburst\nserver b.example iburst\nkeyfile /etc/chrony.keys\n")


def test_no_chosen_time_servers_leave_chrony_alone(engine, etc):
    engine.configure_time(CHOICES, str(etc))
    assert not (etc / "chrony.conf").exists()


def test_a_clock_set_by_hand_turns_time_sync_off_with_a_preset_and_removes_its_start_links(engine, etc):
    wants = etc / "systemd" / "system" / "multi-user.target.wants"
    wants.mkdir(parents=True)
    unit = etc / "chronyd-unit"
    unit.write_text("")
    (wants / "chronyd.service").symlink_to(unit)
    (wants / "other.service").symlink_to(unit)
    engine.configure_time({**CHOICES, "time_automatic": False}, str(etc))
    assert (etc / "systemd" / "system-preset" / "10-evenkeel-os-install.preset").read_text() == (
        "disable chronyd.service\n")
    assert [p.name for p in wants.iterdir()] == ["other.service"]


def test_an_automatic_clock_writes_no_preset(engine, etc):
    engine.configure_time(CHOICES, str(etc))
    assert not (etc / "systemd").exists()


@pytest.fixture
def deploy(tmp_path):
    folder = tmp_path / "deploy"
    (folder / "etc" / "dconf" / "profile").mkdir(parents=True)
    (folder / "etc" / "dconf" / "profile" / "user").write_text(DCONF_PROFILE)
    return folder


def etc_of(deploy):
    return str(deploy / "etc")


def dconf_text(deploy):
    return (deploy / "etc" / "dconf" / "db" / "local.d" / "00-evenkeel-os-install").read_text()


@pytest.mark.parametrize(("clock_24", "timezone", "expected"), [
    (False, "", "[org/gnome/desktop/interface]\nclock-format='12h'\n\n"
                "[org/gnome/desktop/datetime]\nautomatic-timezone=true\n"),
    (True, "", "[org/gnome/desktop/interface]\nclock-format='24h'\n\n"
               "[org/gnome/desktop/datetime]\nautomatic-timezone=true\n"),
    (True, "Europe/Berlin", "[org/gnome/desktop/interface]\nclock-format='24h'\n")])
def test_the_clock_format_and_automatic_time_zone_are_written_to_the_default_settings(
        engine, deploy, clock_24, timezone, expected):
    engine.write_dconf({**CHOICES, "clock_24": clock_24, "timezone": timezone}, str(deploy), etc_of(deploy))
    assert dconf_text(deploy) == expected


def test_the_windows_layout_adds_the_extensions_the_new_system_lists(engine, deploy, monkeypatch):
    seen = []
    monkeypatch.setattr(engine, "layout_extensions", lambda folder, name: seen.append((folder, name)) or "['a@b']")
    engine.write_dconf({**CHOICES, "timezone": "Europe/Berlin", "layout": "windows"}, str(deploy), etc_of(deploy))
    assert seen == [(str(deploy), "windows")]
    assert dconf_text(deploy) == ("[org/gnome/desktop/interface]\nclock-format='12h'\n\n"
                                  "[org/gnome/shell]\nenabled-extensions=['a@b']\n")


def test_a_desktop_layout_that_is_neither_windows_nor_current_stops_the_install_before_writing(engine, deploy):
    with pytest.raises(engine.StopError, match="Unknown desktop layout tiling."):
        engine.write_dconf({**CHOICES, "layout": "tiling"}, str(deploy), etc_of(deploy))
    assert not (deploy / "etc" / "dconf" / "db").exists()


def test_a_settings_database_the_profile_does_not_list_stops_the_install_before_writing(engine, deploy):
    (deploy / "etc" / "dconf" / "profile" / "user").write_text("user-db:user\n")
    with pytest.raises(engine.StopError, match="settings database could not be found"):
        engine.write_dconf(CHOICES, str(deploy), etc_of(deploy))
    assert not (deploy / "etc" / "dconf" / "db").exists()


MOUNT_COMMANDS = [["mount", "--bind", "VAR", "DEPLOY/var"], ["mount", "--bind", "/proc", "DEPLOY/proc"],
                  ["mount", "--rbind", "/sys", "DEPLOY/sys"], ["mount", "--rbind", "/dev", "DEPLOY/dev"]]
UNMOUNT_COMMANDS = [["umount", "--recursive", "--lazy", f"DEPLOY/{name}"] for name in ("dev", "sys", "proc", "var")]


def expected(commands_list, deploy, var):
    """Commands written with DEPLOY and VAR standing for the real paths."""
    return [[word.replace("DEPLOY", str(deploy)).replace("VAR", var) for word in cmd] for cmd in commands_list]


@pytest.fixture
def account(engine, commands, deploy, monkeypatch):
    """create_account's commands answered, with the guide file maker replaced by a note of its call."""
    for program in ("mount", "chroot", "umount"):
        commands.answer(program)
    commands.answer("chroot", str(deploy), "getent", stdout="pat:x:1000:1000::/var/home/pat:/bin/bash\n")
    calls = []
    monkeypatch.setattr(engine, "hide_guide", recorder(calls, "hide_guide"))
    var = f"{engine.TARGET}/ostree/deploy/default/var"
    return types.SimpleNamespace(calls=calls, var=var, commands=commands, deploy=deploy)


def chroot(deploy, *words):
    return ["chroot", str(deploy), *words]


def test_an_account_is_made_inside_the_new_system_with_its_password_and_the_files_labelled(
        engine, account, fed, capsys):
    engine.create_account(CHOICES, str(account.deploy), "default")
    assert account.commands.ran == expected(MOUNT_COMMANDS, account.deploy, account.var) + [
        chroot(account.deploy, "useradd", "--create-home", "--comment", FULL_NAME, "pat"),
        chroot(account.deploy, "chpasswd"), chroot(account.deploy, "dconf", "update"),
        chroot(account.deploy, "restorecon", "-RF", "/etc", "/var/home")] + expected(
            UNMOUNT_COMMANDS, account.deploy, account.var)
    assert fed[f"chroot {account.deploy} chpasswd"] == "pat:user secret\n"
    assert account.calls == []
    assert said(capsys) == [{"progress": 0.9, "step": "Creating your account"}]
    assert (Path(account.var) / "home").is_dir()


def test_an_administrator_joins_the_wheel_group_and_a_root_password_is_set(engine, account, fed):
    engine.create_account({**CHOICES, "admin": True, "root_password": "root secret"}, str(account.deploy), "default")
    assert chroot(account.deploy, "useradd", "--create-home", "--comment", FULL_NAME, "--groups", "wheel",
                  "pat") in account.commands.ran
    assert [cmd[2:] for cmd in account.commands.ran if cmd[:1] == ["chroot"]] == [
        ["useradd", "--create-home", "--comment", FULL_NAME, "--groups", "wheel", "pat"], ["chpasswd"],
        ["chpasswd"], ["dconf", "update"], ["restorecon", "-RF", "/etc", "/var/home"]]
    assert fed[f"chroot {account.deploy} chpasswd"] == "root:root secret\n"


def test_a_linux_experience_hides_the_new_to_evenkeelos_guide_using_the_accounts_own_line(engine, account):
    engine.create_account({**CHOICES, "experience": "linux"}, str(account.deploy), "default")
    assert account.calls == [("hide_guide", (str(account.deploy), "pat:x:1000:1000::/var/home/pat:/bin/bash\n"), {})]
    assert chroot(account.deploy, "getent", "passwd", "pat") in account.commands.ran


@pytest.mark.parametrize(("failing", "message"), [
    (["useradd"], "Your account could not be made."),
    (["chpasswd"], "Your account's password could not be set."),
    (["dconf", "update"], "The clock and time zone settings could not be saved."),
    (["restorecon"], "The new files could not be labelled.")])
def test_a_step_that_fails_stops_with_its_message_and_every_mount_is_still_undone(
        engine, account, failing, message):
    account.commands.answer("chroot", str(account.deploy), *failing, returncode=1)
    with pytest.raises(engine.StopError) as stopped:
        engine.create_account(CHOICES, str(account.deploy), "default")
    assert str(stopped.value) == message
    assert account.commands.ran[-len(UNMOUNT_COMMANDS):] == expected(UNMOUNT_COMMANDS, account.deploy, account.var)


def test_a_failed_root_password_stops_with_its_own_message(engine, account, monkeypatch):
    passwords_set = []

    def fail_the_second_password(cmd, *args, **kwargs):
        passwords_set.extend(word for word in cmd if word == "chpasswd")
        if len(passwords_set) == ROOT_PASSWORD_STEP:
            return subprocess.CompletedProcess(cmd, 1, "", "")
        return account.commands(cmd, *args, **kwargs)
    monkeypatch.setattr(subprocess, "run", fail_the_second_password)
    with pytest.raises(engine.StopError, match="The root password could not be set."):
        engine.create_account({**CHOICES, "root_password": "root secret"}, str(account.deploy), "default")


def test_a_missing_account_line_stops_with_its_own_message(engine, account):
    account.commands.answer("chroot", str(account.deploy), "getent", returncode=2)
    with pytest.raises(engine.StopError, match="Your account could not be found."):
        engine.create_account({**CHOICES, "experience": "linux"}, str(account.deploy), "default")


def test_a_mount_that_fails_still_unmounts_all_of_them(engine, account):
    account.commands.answer("mount", "--bind", "/proc", returncode=1)
    with pytest.raises(engine.StopError, match="mount did not finish."):
        engine.create_account(CHOICES, str(account.deploy), "default")
    assert account.commands.ran[-len(UNMOUNT_COMMANDS):] == expected(UNMOUNT_COMMANDS, account.deploy, account.var)


CONFIGURE_RESULTS = {"find_deployment": ("/target/deploy", "default"), "use_signed_updates": None,
                     "keyboard_conf": "KEYBOARD", "copy_networks": None, "configure_time": None,
                     "write_dconf": None, "add_group": None, "create_account": None, "write": None}


def test_the_choices_are_written_in_order_before_the_account_is_made(engine, monkeypatch):
    calls = stage_calls(monkeypatch, engine, CONFIGURE_RESULTS)
    engine.configure(CHOICES, KEYMAP)
    etc = "/target/deploy/etc"
    assert calls == [
        ("find_deployment", (), {}), ("use_signed_updates", (), {}),
        ("write", (f"{etc}/locale.conf", "LANG=en_US.UTF-8\n"), {}),
        ("write", (f"{etc}/vconsole.conf", "KEYMAP=us\n"), {}),
        ("keyboard_conf", (["us"],), {}), ("write", (f"{etc}/X11/xorg.conf.d/00-keyboard.conf", "KEYBOARD"), {}),
        ("write", (f"{etc}/hostname", "box\n"), {}), ("copy_networks", ("/target/deploy",), {}),
        ("configure_time", (CHOICES, etc), {}), ("write_dconf", (CHOICES, "/target/deploy", etc), {}),
        ("create_account", (CHOICES, "/target/deploy", "default"), {})]


def test_an_administrator_gets_the_wheel_group_before_the_account_is_made(engine, monkeypatch):
    calls = stage_calls(monkeypatch, engine, CONFIGURE_RESULTS)
    engine.configure({**CHOICES, "admin": True}, KEYMAP)
    assert [name for name, _args, _kwargs in calls[-3:]] == ["write_dconf", "add_group", "create_account"]
    assert calls[-2] == ("add_group", ("/target/deploy", "wheel"), {})


def test_the_end_of_an_install_unmounts_the_target_and_closes_the_encrypted_volumes_it_opened(
        engine, commands, monkeypatch):
    commands.answer("umount")
    commands.answer("cryptsetup")
    monkeypatch.setattr(engine, "OPENED", [OPENED_NAME, "luks-other"])
    engine.unmount()
    assert commands.ran == [["umount", "--recursive", engine.TARGET], ["cryptsetup", "close", OPENED_NAME],
                            ["cryptsetup", "close", "luks-other"]]


def test_the_end_of_an_install_that_opened_no_encrypted_volume_only_unmounts(engine, commands):
    commands.answer("umount")
    engine.unmount()
    assert commands.ran == [["umount", "--recursive", engine.TARGET]]
