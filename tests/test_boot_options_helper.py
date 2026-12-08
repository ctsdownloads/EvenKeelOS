import pytest

import evenkeel_os_ui

boot_options = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-boot-options", "boot_options_helper")
NOW = ["root=UUID=x", "quiet"]
ABM = "amdgpu.abmlevel=0"
REFUSED, TEST_COPY, USAGE = 3, 4, 2


@pytest.fixture
def system(monkeypatch, commands):
    """The next start's settings read before and after the change, what Wheelhouse added, and what it saved."""
    state = {"reads": [list(NOW), [*NOW, ABM]], "added": [], "saved": [], "test": None}
    monkeypatch.setattr(boot_options.bootopts, "next_start", lambda: state["reads"].pop(0))
    monkeypatch.setattr(boot_options.bootopts, "added", lambda: state["added"])
    monkeypatch.setattr(boot_options.health, "running_test", lambda: state["test"])
    monkeypatch.setattr(boot_options.bootopts, "running", lambda: list(NOW))
    monkeypatch.setattr(boot_options, "save_json", lambda path, data: state["saved"].append((path, data)))
    commands.answer(*boot_options.HOLD)
    return state


def test_it_saves_the_change_with_restarts_held_and_checks_the_next_start_after(system, commands):
    boot_options.change([ABM])
    (cmd,) = commands.ran
    assert cmd[:len(boot_options.HOLD)] == boot_options.HOLD
    held = len(boot_options.HOLD)
    assert cmd[held:held + 3] == ["/usr/bin/rpm-ostree", "kargs", "--unchanged-exit-77"]
    assert f"--append-if-missing={ABM}" in cmd
    assert all(f"--delete-if-present={s}" in cmd for s in boot_options.bootopts.COMMON_SETTINGS if s != ABM)
    assert system["saved"] == [(boot_options.bootopts.STATE, {"options": [ABM]})]


@pytest.mark.parametrize(("running", "said"), [
    (NOW, "Done. Your change starts when you restart."),
    ([*NOW, ABM], "Saved. The computer already uses these settings, so no restart is needed.")])
def test_it_says_whether_the_change_needs_a_restart(system, monkeypatch, capsys, running, said):
    monkeypatch.setattr(boot_options.bootopts, "running", lambda: list(running))
    boot_options.change([ABM])
    assert capsys.readouterr().out == f"{said}\n"


def test_a_next_start_that_did_not_come_out_as_picked_is_a_failure(system, refused):
    system["reads"] = [list(NOW), list(NOW)]
    assert refused(boot_options.change, [ABM]) == (
        "The next start's settings didn't come out as picked. The switches show what it uses now.")


def test_a_setting_taken_out_that_is_still_there_is_a_failure(system, refused):
    system["reads"] = [[*NOW, ABM], [*NOW, ABM]]
    system["added"] = [ABM]
    assert refused(boot_options.change, []).startswith("The next start's settings didn't come out as picked.")


def test_settings_that_cannot_be_read_after_are_a_failure(system, refused):
    system["reads"] = [list(NOW), None]
    assert refused(boot_options.change, [ABM]).startswith("The next start's settings didn't come out as picked.")


def test_rpm_ostree_refusing_gives_its_own_words(system, commands, refused):
    commands.answer(*boot_options.HOLD, returncode=1, stderr="error:  busy\n  try later")
    assert refused(boot_options.change, [ABM]) == "The boot options didn't change: error: busy try later"
    assert system["saved"] == []


def test_nothing_to_change_is_fine(system, commands):
    commands.answer(*boot_options.HOLD, returncode=77)
    system["reads"] = [[*NOW, ABM], [*NOW, ABM]]
    boot_options.change([ABM])
    assert system["saved"] == [(boot_options.bootopts.STATE, {"options": []})]      # it was there before Wheelhouse


def stops(function, *args):
    with pytest.raises(SystemExit) as stop:
        function(*args)
    return stop.value.code


@pytest.mark.parametrize("settings", [["init=/bin/sh"], ["a=1", "a=2"], [f"x{n}=1" for n in range(21)]])
def test_settings_it_must_not_add_are_refused_before_anything_runs(system, commands, settings):
    assert stops(boot_options.change, settings) == REFUSED
    assert commands.ran == []


def test_nothing_changes_while_a_rollback_test_copy_is_running(system, commands):
    system["test"] = "quick"
    assert stops(boot_options.change, [ABM]) == TEST_COPY
    assert commands.ran == []


def test_settings_it_cannot_read_first_stop_it(system, commands, refused):
    system["reads"] = [None]
    assert refused(boot_options.change, [ABM]) == "The boot options the computer starts with couldn't be read."
    assert commands.ran == []


def test_main_needs_root_and_the_set_command(monkeypatch, capsys):
    monkeypatch.setattr(evenkeel_os_ui.os, "geteuid", lambda: 1000)
    assert stops(boot_options.main, ["evenkeel-os-boot-options", "set"]) == 1
    monkeypatch.setattr(evenkeel_os_ui.os, "geteuid", lambda: 0)
    assert stops(boot_options.main, ["evenkeel-os-boot-options", "add", ABM]) == USAGE
    capsys.readouterr()


def test_main_takes_the_lock_and_hands_the_settings_over(monkeypatch, tmp_path):
    monkeypatch.setattr(evenkeel_os_ui.os, "geteuid", lambda: 0)
    monkeypatch.setattr(boot_options, "LOCK", tmp_path / "run" / "boot-options.lock")
    got = []
    monkeypatch.setattr(boot_options, "change", got.append)
    boot_options.main(["evenkeel-os-boot-options", "set", ABM])
    assert got == [[ABM]]
    assert (tmp_path / "run" / "boot-options.lock").exists()
