import evenkeel_os_ui
import pytest

settings_test = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-settings-test", "settings_test")


def test_it_runs_only_as_root_and_stops_with_code_2_before_doing_anything(monkeypatch, capsys, commands):
    monkeypatch.setattr(evenkeel_os_ui.os, "geteuid", lambda: 1000)
    with pytest.raises(SystemExit) as stopped:
        settings_test.main(["evenkeel-os-settings-test"])
    assert (stopped.value.code, capsys.readouterr().out) == (2, "This helper runs as root, through polkit.\n")
    assert commands.ran == []


def test_a_settings_test_that_cant_start_now_stops_with_the_reason_and_its_code(monkeypatch, capsys):
    monkeypatch.setattr(settings_test.trial, "test_refusal", lambda: (6, "This start is a test copy.", []))
    with pytest.raises(SystemExit) as stopped:
        settings_test.check_ready()
    assert (stopped.value.code, capsys.readouterr().out) == (6, "This start is a test copy.\n")
