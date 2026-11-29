
import evenkeel_os_ui

app_updates = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-app-updates", "app_updates")
UPGRADE_FAILED = 7


def serve(monkeypatch, busy=False, status=(["vlc"], False), repos=(), newer=None):
    """Fake what main asks the system; newer is {"names": ..., "repos": ...} for the version checks."""
    busy_answers = iter(busy if isinstance(busy, list) else [busy] * 2)
    monkeypatch.setattr(app_updates, "busy", lambda: next(busy_answers))

    def read_status():
        if isinstance(status, Exception):
            raise status
        return status

    monkeypatch.setattr(app_updates, "status", read_status)
    monkeypatch.setattr(app_updates, "vpn_sources", lambda: list(repos))
    found = newer or {}
    monkeypatch.setattr(app_updates, "newer", lambda names=(), repos=(): found["repos" if repos else "names"])


def test_main_waits_while_system_update_runs(monkeypatch, capsys):
    serve(monkeypatch, busy=True)
    assert app_updates.main() == 0
    assert capsys.readouterr().out == "System Update is running; checking again tomorrow.\n"


def test_main_stops_when_the_added_apps_cannot_be_read(monkeypatch, capsys):
    serve(monkeypatch, status=KeyError("booted"))
    assert app_updates.main() == 1
    assert capsys.readouterr().out == "Couldn't read what was added to the system.\n"


def test_main_waits_for_the_restart_when_a_version_is_staged(monkeypatch, capsys):
    serve(monkeypatch, status=(["vlc"], True))
    assert app_updates.main() == 0
    assert capsys.readouterr().out == "A new version is waiting for a restart; checking again after it.\n"


def test_main_checks_the_apps_and_the_vpn_sources(monkeypatch, commands, capsys):
    serve(monkeypatch, busy=[False, False], repos=["evenkeel-os-vpn-ivpn"],
          newer={"names": {"vlc"}, "repos": {"ivpn-ui"}})
    commands.answer("rpm-ostree", "upgrade", returncode=UPGRADE_FAILED)
    assert app_updates.main() == UPGRADE_FAILED
    assert capsys.readouterr().out == "Newer versions: ivpn-ui, vlc\n"
    assert commands.ran == [["rpm-ostree", "upgrade"]]


def test_nothing_added_means_nothing_to_check():
    assert app_updates.stage_newer_versions([], []) == 0


def test_a_failed_check_stops_with_1(monkeypatch):
    serve(monkeypatch, newer={"names": None})
    assert app_updates.stage_newer_versions(["vlc"], []) == 1


def test_up_to_date_apps_are_reported(monkeypatch, capsys):
    serve(monkeypatch, newer={"names": set(), "repos": set()})
    assert app_updates.stage_newer_versions(["vlc"], ["evenkeel-os-vpn-ivpn"]) == 0
    assert capsys.readouterr().out == "Every app added to the system is up to date.\n"


def test_no_upgrade_starts_when_system_update_began_meanwhile(monkeypatch, commands, capsys):
    serve(monkeypatch, busy=[True], newer={"names": {"vlc"}})
    assert app_updates.stage_newer_versions(["vlc"], []) == 0
    assert capsys.readouterr().out == "Newer versions: vlc\n"
    assert commands.ran == []
