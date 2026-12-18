import json
import types

import evenkeel_os_ui
import pytest

vpn = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-vpn", "vpn")
SYSTEMCTL = "/usr/bin/systemctl"
VPN_GROUP_ID = 700


@pytest.fixture
def system(monkeypatch, tmp_path):
    """The folders the helper writes to, moved into tmp_path; the list of folders it was told to change owner of."""
    for name in ("vendor", "units", "repos", "source"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(vpn, "UNIT_DIRS", (str(tmp_path / "vendor"), str(tmp_path / "units")))
    monkeypatch.setattr(vpn, "UNITS", tmp_path / "units")
    monkeypatch.setattr(vpn, "REPOS", tmp_path / "repos")
    monkeypatch.setattr(vpn, "ADDED", tmp_path / "added.json")
    changed = []
    monkeypatch.setattr(vpn.os, "chown", lambda path, uid, gid: changed.append((path, uid, gid)))

    def group(name):
        if name != "vpngroup":
            raise KeyError(name)
        return types.SimpleNamespace(gr_gid=VPN_GROUP_ID)

    monkeypatch.setattr(vpn.grp, "getgrnam", group)
    return types.SimpleNamespace(path=tmp_path, changed=changed)


def app(system, **extra):
    unit_source = system.path / "source" / "app.service"
    unit_source.write_text("[Service]\n")
    return {"title": "TestVPN", "packages": ["testvpn"], "enable": ["testvpn.service"],
            "copy_units": {"testvpn.service": str(unit_source)}, **extra}


def test_a_unit_exists_when_any_of_the_system_folders_has_it(system):
    assert not vpn.unit_exists("testvpn.service")
    (system.path / "vendor" / "testvpn.service").write_text("")
    assert vpn.unit_exists("testvpn.service")
    assert vpn.present_units(["testvpn.service", "other.service"]) == ["testvpn.service"]


def test_a_missing_service_file_is_copied_from_the_package(system, commands):
    commands.answer("rpm", "-qf")
    vpn.copy_missing_units("testvpn", app(system)["copy_units"])
    copied = system.path / "units" / "testvpn.service"
    assert copied.read_text() == "# EvenKeelOS: testvpn\n[Service]\n"
    assert oct(copied.stat().st_mode & 0o777) == "0o644"


def test_a_service_file_already_there_is_left_alone(system, commands):
    (system.path / "vendor" / "testvpn.service").write_text("")
    vpn.copy_missing_units("testvpn", app(system)["copy_units"])
    assert commands.ran == []


def test_a_service_file_from_no_package_is_refused(system, commands, refused):
    commands.answer("rpm", "-qf", returncode=1)
    source = app(system)["copy_units"]["testvpn.service"]
    assert refused(vpn.copy_missing_units, "testvpn", {"testvpn.service": source}) == \
        f"{source} doesn't belong to an installed package."


def test_folders_are_made_with_their_group_and_mode(system):
    folder = system.path / "state"
    vpn.make_folders([{"path": str(folder), "group": "vpngroup", "mode": "750"},
                      {"path": str(system.path / "other"), "group": "nogroup", "mode": "700"}])
    assert oct(folder.stat().st_mode & 0o777) == "0o750"
    assert system.changed == [(str(folder), 0, VPN_GROUP_ID), (str(system.path / "other"), 0, 0)]
    assert json.loads(vpn.ADDED.read_text())["folders"] == sorted([str(folder), str(system.path / "other")])


def test_a_folder_that_was_already_there_is_not_noted_as_added(system):
    folder = system.path / "state"
    folder.mkdir()
    vpn.make_folders([{"path": str(folder), "group": "vpngroup", "mode": "755"}])
    assert not vpn.ADDED.exists()


def test_turn_on_copies_units_makes_folders_and_starts_the_services(system, commands, monkeypatch):
    commands.answer("rpm")
    commands.answer(SYSTEMCTL)
    joined = []
    monkeypatch.setattr(vpn, "add_to_group", lambda group: joined.append(group) or True)
    folder = system.path / "state"
    vpn.turn_on("testvpn", app(system, start=["testvpn.service"], group="vpngroup",
                               folders=[{"path": str(folder), "group": "vpngroup", "mode": "755"}]))
    assert commands.ran == [["rpm", "-q", "testvpn"], ["rpm", "-qf", str(system.path / "source" / "app.service")],
                            [SYSTEMCTL, "daemon-reload"], [SYSTEMCTL, "enable", "testvpn.service"],
                            [SYSTEMCTL, "start", "testvpn.service"]]
    assert (system.path / "units" / "testvpn.service").exists()
    assert folder.is_dir()
    assert joined == ["vpngroup"]


def test_turn_on_needs_the_app_installed(system, commands, refused):
    commands.answer("rpm", returncode=1)
    assert refused(vpn.turn_on, "testvpn", app(system)) == "TestVPN isn't installed yet. Restart first."


def test_turn_on_names_the_missing_parts_of_the_service(system, commands, refused):
    commands.answer("rpm")
    commands.answer(SYSTEMCTL)
    extra = app(system)
    extra["enable"] = ["testvpn.service", "missing.socket", "absent.timer"]
    assert refused(vpn.turn_on, "testvpn", extra) == \
        "TestVPN is missing parts of its background service: absent.timer, missing.socket"


def test_turn_on_stops_when_a_service_will_not_start(system, commands, refused):
    commands.answer("rpm")
    commands.answer(SYSTEMCTL, returncode=1)
    assert refused(vpn.turn_on, "testvpn", app(system)) == "TestVPN's background service didn't turn on."


def test_turn_on_stops_when_the_group_cannot_be_joined(system, commands, monkeypatch, refused):
    commands.answer("rpm")
    commands.answer(SYSTEMCTL)
    monkeypatch.setattr(vpn, "add_to_group", lambda group: False)
    assert refused(vpn.turn_on, "testvpn", app(system, group="vpngroup")) == \
        "TestVPN's background service didn't turn on."


def remove_setup(system, commands, monkeypatch, next_start=("testvpn",)):
    commands.answer(SYSTEMCTL)
    commands.answer("rpm-ostree", "uninstall")
    monkeypatch.setattr(vpn, "requested_next_start", lambda: list(next_start))
    return app(system, group="vpngroup", folders=[{"path": "/var/lib/testvpn", "group": "x", "mode": "755"}])


def test_remove_turns_the_services_off_and_undoes_what_the_helper_added(system, commands, monkeypatch, capsys):
    details = remove_setup(system, commands, monkeypatch)
    (system.path / "units" / "testvpn.service").write_text("# EvenKeelOS: testvpn\n")
    repo = vpn.repo_file("testvpn")
    repo.write_text("# EvenKeelOS: testvpn\n")
    gone = []
    monkeypatch.setattr(vpn, "remove_group", gone.append)
    monkeypatch.setattr(vpn, "remove_added_folders", gone.append)
    vpn.remove("testvpn", details)
    assert commands.ran == [[SYSTEMCTL, "disable", "--now", "testvpn.service"], [SYSTEMCTL, "daemon-reload"],
                            ["rpm-ostree", "uninstall", "testvpn"]]
    assert not (system.path / "units" / "testvpn.service").exists()
    assert not repo.exists()
    assert capsys.readouterr().out == f"Removed {repo}\n"
    assert gone == ["vpngroup", details["folders"]]


def test_remove_leaves_what_is_not_the_helpers(system, commands, monkeypatch):
    details = remove_setup(system, commands, monkeypatch, next_start=("other",))
    del details["group"]
    (system.path / "units" / "testvpn.service").write_text("made by someone else\n")
    vpn.repo_file("testvpn").write_text("made by someone else\n")
    vpn.remove("testvpn", details)
    assert (system.path / "units" / "testvpn.service").exists()
    assert vpn.repo_file("testvpn").exists()
    assert [SYSTEMCTL, "disable", "--now", "testvpn.service"] in commands.ran
    assert ["rpm-ostree", "uninstall", "testvpn"] not in commands.ran


def test_remove_without_services_turns_none_off(system, commands, monkeypatch):
    details = remove_setup(system, commands, monkeypatch)
    details["enable"] = ["absent.service"]
    vpn.remove("testvpn", details)
    assert commands.ran[0] == [SYSTEMCTL, "daemon-reload"]


def test_remove_stops_when_the_app_cannot_be_uninstalled(system, commands, monkeypatch, refused):
    details = remove_setup(system, commands, monkeypatch)
    commands.answer("rpm-ostree", "uninstall", returncode=1)
    assert refused(vpn.remove, "testvpn", details) == "TestVPN was not removed."


def test_added_folders_are_deleted_and_taken_off_the_list(system, capsys):
    kept, there, missing = (str(system.path / name) for name in ("kept", "there", "missing"))
    (system.path / "there").mkdir()
    (system.path / "kept").mkdir()
    vpn.note_added("folders", there)
    vpn.note_added("folders", missing)
    vpn.remove_added_folders([{"path": there}, {"path": missing}, {"path": kept}])
    assert not (system.path / "there").exists()
    assert (system.path / "kept").exists()
    assert json.loads(vpn.ADDED.read_text())["folders"] == []
    assert capsys.readouterr().out == ""


def test_a_folder_that_cannot_be_deleted_stays_on_the_list(system, monkeypatch, capsys):
    folder = str(system.path / "stuck")
    (system.path / "stuck").mkdir()
    vpn.note_added("folders", folder)

    def refuse(_path):
        raise PermissionError("not allowed")

    monkeypatch.setattr(vpn.shutil, "rmtree", refuse)
    vpn.remove_added_folders([{"path": folder}])
    assert json.loads(vpn.ADDED.read_text())["folders"] == [folder]
    assert capsys.readouterr().out == f"{folder} was not removed: not allowed\n"


def test_main_runs_only_as_root(monkeypatch, refused):
    monkeypatch.setattr(evenkeel_os_ui.os, "geteuid", lambda: 1000)
    assert refused(vpn.main, ["evenkeel-os-vpn", "remove", "mullvad"]) == "This helper runs as root, through polkit."


def states(monkeypatch, answer):
    """Stands in for rpm-ostree's list of system versions; the flags it was asked with are noted."""
    asked = []
    monkeypatch.setattr(vpn.health, "deployments", lambda *flags: asked.append(flags) or answer)
    return asked


def test_the_running_system_is_asked_about_its_added_packages(monkeypatch):
    asked = states(monkeypatch, [{"requested-packages": ["testvpn"]}])
    assert vpn.requested_now() == {"testvpn"}
    assert asked == [("--booted",)]


def test_the_version_that_starts_next_is_asked_about_without_the_booted_flag(monkeypatch):
    asked = states(monkeypatch, [{"requested-packages": ["later"]}, {"requested-packages": ["older"]}])
    assert vpn.requested_next_start() == {"later"}
    assert asked == [()]


def test_a_system_state_that_cannot_be_read_stops_the_helper(monkeypatch, refused):
    states(monkeypatch, None)
    assert refused(vpn.requested_now) == "Couldn't read the system's state."
    assert refused(vpn.requested_next_start) == "Couldn't read the system's state."


def test_a_noted_item_can_be_taken_off_the_list_again(system):
    vpn.note_added("groups", "vpngroup")
    vpn.note_added("groups", "other")
    vpn.note_removed("groups", "vpngroup")
    assert json.loads(vpn.ADDED.read_text())["groups"] == ["other"]


def test_a_group_the_helper_made_is_deleted_and_taken_off_the_list(system, commands, capsys):
    commands.answer("/usr/sbin/groupdel")
    vpn.note_added("groups", "vpngroup")
    vpn.remove_group("vpngroup")
    assert commands.ran == [["/usr/sbin/groupdel", "vpngroup"]]
    assert json.loads(vpn.ADDED.read_text())["groups"] == []
    assert capsys.readouterr().out == "Removed the vpngroup group\n"


def test_services_are_turned_on_only_for_a_package_added_to_the_system(system, commands, monkeypatch, refused):
    monkeypatch.setattr(vpn, "requested_now", set)
    commands.answer("rpm", "-ql", stdout=f"{system.path}/units/testvpn.service\n")
    commands.answer("rpm", "-q", "--scripts")
    assert refused(vpn.services, "testvpn") == "testvpn wasn't added to the system."


def test_the_services_a_packages_script_turns_on_are_enabled_and_started(system, commands, monkeypatch):
    monkeypatch.setattr(vpn, "requested_now", lambda: {"testvpn"})
    commands.answer("rpm", "-q", "testvpn")
    commands.answer("rpm", "-ql", stdout=f"{system.path}/units/testvpn.service\n")
    script = "systemctl enable testvpn.service\nsystemctl start testvpn.service\n"
    commands.answer("rpm", "-q", "--scripts", stdout=script)
    commands.answer(SYSTEMCTL)
    vpn.services("testvpn")
    assert [SYSTEMCTL, "enable", "testvpn.service"] in commands.ran
    assert [SYSTEMCTL, "start", "testvpn.service"] in commands.ran


def test_install_wont_replace_a_download_source_file_that_belongs_to_something_else(system, refused):
    (system.path / "repos" / "evenkeel-os-vpn-testvpn.repo").write_text("# someone else's\n")
    assert refused(vpn.install, "testvpn", app(system, keys={"any": "KEY"})) == \
        f"{system.path / 'repos' / 'evenkeel-os-vpn-testvpn.repo'} already exists and belongs to something else."
