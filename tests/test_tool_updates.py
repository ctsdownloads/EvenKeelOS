
import evenkeel_os_health as health
import evenkeel_os_ui
import pytest
from evenkeel_os_paths import ADMIN_PROGRAM
from tool_fakes import common_tool, dated_by_name, updates_tool, version

BOOTED = version("booted", booted=True, timestamp=200)
OLDER = version("older", timestamp=100)
NEWER = version("newer", timestamp=300)


@pytest.fixture
def undo(monkeypatch, screen):
    """Undo with the system's versions given by monkeypatching health.deployments."""
    dated_by_name(monkeypatch)
    def serve(listed):
        monkeypatch.setattr(health, "deployments", lambda *flags, **_kw: listed)

    monkeypatch.setattr(updates_tool, "pause_updates", lambda w: "Paused note.")
    return serve


def test_undo_stops_when_the_versions_cannot_be_read(undo, screen):
    undo(None)
    assert updates_tool.undo_update() == 1
    assert screen.said == [("warning", "Couldn't read which system versions are on this computer. Try again later.",
                            "Undo the last update")]


def test_undo_hands_a_waiting_boot_options_change_to_dropping_it(undo, monkeypatch):
    waiting = version("booted", serial=1, staged=True)
    undo([waiting, BOOTED])
    monkeypatch.setattr(updates_tool, "drop_waiting_boot_options", lambda found, w: ("options", found["staged"], w))
    assert updates_tool.undo_update() == ("options", True, "Undo the last update")


def test_undo_hands_a_waiting_update_to_dropping_it(undo, monkeypatch):
    undo([version("staged", staged=True), BOOTED])
    monkeypatch.setattr(updates_tool, "drop_waiting_update",
                        lambda staged, booted, later, w: (staged["name"], later[:2]))
    assert updates_tool.undo_update() == ("staged", "\n\n")


def test_undo_without_updates_on_adds_no_pause_note(undo, monkeypatch):
    undo([version("staged", staged=True), BOOTED])
    monkeypatch.setattr(updates_tool, "updates_on", lambda: False)
    monkeypatch.setattr(updates_tool, "drop_waiting_update", lambda staged, booted, later, w: later)
    assert updates_tool.undo_update() == ""


def test_undo_hands_everything_else_on(undo, monkeypatch):
    undo([BOOTED, OLDER])
    monkeypatch.setattr(updates_tool, "undo_without_waiting", lambda ds, booted, later, w: (len(ds), booted["name"], w))
    assert updates_tool.undo_update() == (2, "booted", "Undo the last update")


def test_a_waiting_boot_options_change_is_the_same_system_with_a_later_serial():
    booted = version("same", booted=True)
    waiting = version("same", serial=1)
    assert updates_tool.waiting_boot_options([waiting, booted], booted) is waiting
    assert updates_tool.waiting_boot_options([version("same", serial=0), booted], booted) is None
    assert updates_tool.waiting_boot_options([version("other", serial=1), booted], booted) is None
    assert updates_tool.waiting_boot_options([booted], booted) is None
    assert updates_tool.waiting_boot_options([waiting], None) is None
    assert updates_tool.waiting_boot_options([], booted) is None


@pytest.mark.parametrize(("staged", "command"), [(True, ["rpm-ostree", "cleanup", "-p"]),
                                                 (False, ["rpm-ostree", "rollback"])])
def test_dropping_a_waiting_boot_options_change(screen, staged, command):
    screen.answers = ["ok"]
    assert updates_tool.drop_waiting_boot_options({"staged": staged}, "w") == 0
    assert screen.jobs == [("Removing the waiting change.", command, None, "w")]
    assert screen.said == [("info", "Done. The computer starts with the boot options it has now.", "w")]


def test_dropping_a_waiting_boot_options_change_can_be_declined_or_fail(screen):
    screen.answers = [None, "ok"]
    assert updates_tool.drop_waiting_boot_options({}, "w") == 1
    screen.codes = [1]
    assert updates_tool.drop_waiting_boot_options({}, "w") == 1
    assert screen.said == [("warning", "It didn't work, and nothing was changed.\n\nThe details are in " +
                            str(common_tool.LOG), "w")]


def test_dropping_a_waiting_update_says_which_versions(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    assert updates_tool.drop_waiting_update(version("staged"), BOOTED, "\n\nLater.", "w") == 0
    asked = screen.asked[0]
    assert asked[0].startswith("An update from [staged] is waiting.")
    assert "The version you're using now is from [booted]." in asked[0]
    assert asked[0].endswith("\n\nLater.\n\nOr Keep it.")
    assert screen.jobs[0] == ("Removing the waiting update.", ["rpm-ostree", "cleanup", "-p"], None, "w")
    assert screen.jobs[1][0] == "Pausing automatic updates."


def test_dropping_a_waiting_update_without_a_known_version_says_before_it(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    updates_tool.drop_waiting_update(version("staged"), None, "", "w")
    assert "The version you're using now is from before it." in screen.asked[0][0]


def test_dropping_a_waiting_update_adds_the_pause_note(monkeypatch, screen):
    dated_by_name(monkeypatch)
    monkeypatch.setattr(updates_tool, "pause_updates", lambda w: "Paused note.")
    screen.answers = ["ok", "ok"]
    assert updates_tool.drop_waiting_update(version("staged"), BOOTED, "", "w") == 0
    assert screen.said == [("info", "Done. Your computer keeps the version it has now.\n\nPaused note.", "w")]
    monkeypatch.setattr(updates_tool, "pause_updates", lambda w: "")
    updates_tool.drop_waiting_update(version("staged"), BOOTED, "", "w")
    assert screen.said[1][1] == "Done. Your computer keeps the version it has now."


def test_dropping_a_waiting_update_can_be_declined_or_fail(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None, "ok"]
    assert updates_tool.drop_waiting_update(version("staged"), BOOTED, "", "w") == 1
    screen.codes = [1]
    assert updates_tool.drop_waiting_update(version("staged"), BOOTED, "", "w") == 1
    assert screen.said[0][0] == "warning"


def test_an_earlier_undo_is_explained_as_already_set(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert updates_tool.explain_start_on_other_version(BOOTED, OLDER, "w") == 0
    assert screen.restarts == [("It's already set: the version from [older] starts at your next restart.", "")]


def test_starting_from_the_boot_menu_on_an_older_version_is_explained(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert updates_tool.explain_start_on_other_version(BOOTED, NEWER, "w") == 0
    assert screen.said[0][0] == "info"
    assert screen.said[0][1].startswith("You're using the version from [booted], picked when the computer started.")
    assert "the newer version, from [newer], starts again." in screen.said[0][1]


def test_undo_explains_a_start_from_the_boot_menu(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert updates_tool.undo_without_waiting([OLDER, BOOTED], BOOTED, "", "w") == 0
    assert screen.restarts[0][0].startswith("It's already set")


def test_undo_with_no_earlier_version_says_so(monkeypatch, screen):
    dated_by_name(monkeypatch)
    assert updates_tool.undo_without_waiting([BOOTED], BOOTED, "", "w") == 0
    assert screen.said == [("info", "There's no earlier version on this computer to go back to. Only the version "
                            "you're using now is kept.", "w")]


def test_undo_after_an_undo_offers_the_newer_version(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    assert updates_tool.undo_without_waiting([BOOTED, NEWER], BOOTED, "", "w") == 0
    assert screen.asked[0][0].startswith("You're using an earlier version, from [booted], after an undo.")
    assert screen.jobs == [("Setting the newer version to start next time.", ["rpm-ostree", "rollback"], None, "w")]


def test_undo_of_boot_options_is_offered_when_only_those_differ(monkeypatch, screen):
    dated_by_name(monkeypatch)
    older = version("booted", timestamp=100)
    screen.answers = ["ok"]
    assert updates_tool.undo_without_waiting([BOOTED, older], BOOTED, "", "w") == 0
    assert screen.asked[0][0].startswith("The version you're using now is the one before it with boot options")
    assert screen.restarts == [("Done. The earlier boot options start at your next restart.", "")]


def test_undo_goes_back_to_the_older_version(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    assert updates_tool.undo_without_waiting([BOOTED, OLDER], BOOTED, "\n\nLater.", "w") == 0
    assert screen.asked[0][0].startswith("The version you're using now is from [booted]. The one from before it, "
                                         "from [older], is still on this computer.")
    assert screen.jobs[0] == ("Setting the earlier version to start next time.", ["rpm-ostree", "rollback"], None,
                              "w")
    assert screen.restarts[0][1].startswith("Automatic updates could not be paused")


def test_undo_without_a_booted_version_goes_back_to_the_older_one(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None]
    assert updates_tool.undo_without_waiting([OLDER], None, "", "w") == 1
    assert screen.asked[0][0].startswith("The version you're using now is from the last update.")


def test_using_the_newer_version_resumes_automatic_updates(monkeypatch, screen):
    dated_by_name(monkeypatch)
    paused = iter([True, False])
    monkeypatch.setattr(updates_tool, "paused_until", lambda: next(paused))
    screen.answers = ["ok"]
    assert updates_tool.use_newer_version(BOOTED, NEWER, "w") == 0
    assert screen.jobs[1] == ("Turning automatic updates back on.", ["pkexec", common_tool.SAFE, "updates", "resume"],
                              None, "w")
    assert screen.restarts == [("Done. The version from [newer] starts at your next restart.",
                                "Automatic updates are back on.")]


def test_using_the_newer_version_says_when_the_pause_is_still_on(monkeypatch, screen):
    dated_by_name(monkeypatch)
    monkeypatch.setattr(updates_tool, "paused_until", lambda: 1)
    screen.answers = ["ok"]
    updates_tool.use_newer_version(BOOTED, NEWER, "w")
    assert screen.restarts[0][1] == ("Automatic updates are still paused after the undo. Resume them in "
                                     "Automatic updates.")


def test_using_the_newer_version_without_a_pause_adds_no_note(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = ["ok"]
    updates_tool.use_newer_version(BOOTED, NEWER, "w")
    assert screen.restarts[0][1] == ""
    assert len(screen.jobs) == 1


def test_using_the_newer_version_can_be_declined_or_fail(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None, "ok"]
    assert updates_tool.use_newer_version(BOOTED, NEWER, "w") == 1
    screen.codes = [126]
    assert updates_tool.use_newer_version(BOOTED, NEWER, "w") == 1
    assert screen.said == [("warning", "The administrator password wasn't given, so nothing was changed.", "w")]


def test_undoing_boot_options_can_be_declined_or_fail(screen):
    screen.answers = [None, "ok"]
    assert updates_tool.undo_boot_options_change("w") == 1
    screen.codes = [1]
    assert updates_tool.undo_boot_options_change("w") == 1
    assert screen.jobs == [("Setting the earlier boot options to start next time.", ["rpm-ostree", "rollback"],
                            None, "w")]


def test_undoing_to_the_older_version_adds_the_pause_note(monkeypatch, screen):
    dated_by_name(monkeypatch)
    monkeypatch.setattr(updates_tool, "pause_updates", lambda w: "Paused note.")
    screen.answers = ["ok"]
    assert updates_tool.undo_to_older_version(BOOTED, OLDER, "", "w") == 0
    assert screen.restarts == [("Done. The version from [older] starts at your next restart.", "Paused note.")]


def test_undoing_to_the_older_version_can_be_declined_or_fail(monkeypatch, screen):
    dated_by_name(monkeypatch)
    screen.answers = [None, "ok"]
    assert updates_tool.undo_to_older_version(BOOTED, OLDER, "", "w") == 1
    screen.codes = [1]
    assert updates_tool.undo_to_older_version(BOOTED, OLDER, "", "w") == 1
    assert screen.restarts == []


def test_a_versions_date_gets_its_time_only_when_the_other_one_is_from_the_same_day(monkeypatch):
    monkeypatch.setattr(evenkeel_os_ui, "date_text", lambda t: "date")
    monkeypatch.setattr(evenkeel_os_ui, "date_time_text", lambda t: "date and time")
    first, same_day, other_day = ({"timestamp": stamp} for stamp in (1_700_000_000, 1_700_000_600, 1_700_200_000))
    assert updates_tool.when(first) == "date"
    assert updates_tool.when(first, same_day) == "date and time"
    assert updates_tool.when(first, other_day) == "date"


def test_turning_automatic_updates_off_runs_the_admin_helper(screen, monkeypatch):
    monkeypatch.setattr(updates_tool, "updates_on", lambda: True)
    monkeypatch.setattr(updates_tool, "paused_until", lambda: None)
    screen.answers = ["ok"]
    assert updates_tool.updates() == 0
    assert screen.jobs == [("Turning off automatic updates.", ["pkexec", ADMIN_PROGRAM, "updates", "off"], None,
                            "Automatic updates")]


@pytest.mark.parametrize(("answer", "on"), [({"stdout": "enabled\n"}, True), ({"stdout": "disabled\n"}, False),
                                            ({"error": FileNotFoundError()}, False)])
def test_automatic_updates_are_on_only_when_their_timer_is_enabled(commands, answer, on):
    commands.answer("systemctl", "is-enabled", "uupd.timer", **answer)
    assert updates_tool.updates_on() is on


@pytest.mark.parametrize(("saved", "until"), [("2000", 2000), ("100", None), ("soon", None), (None, None)])
def test_the_pause_ends_at_its_saved_time_while_that_is_still_ahead(monkeypatch, tmp_path, saved, until):
    if saved is not None:
        (tmp_path / "pause").write_text(saved)
    monkeypatch.setattr(updates_tool, "PAUSE", tmp_path / "pause")
    monkeypatch.setattr(updates_tool.time, "time", lambda: 1000)
    assert updates_tool.paused_until() == until


def test_nothing_is_paused_when_automatic_updates_are_off(monkeypatch, screen):
    monkeypatch.setattr(updates_tool, "updates_on", lambda: False)
    assert updates_tool.pause_updates("A tool") == ""
    assert screen.jobs == []


def test_a_pause_that_works_says_until_when(monkeypatch, screen):
    monkeypatch.setattr(updates_tool, "updates_on", lambda: True)
    monkeypatch.setattr(updates_tool, "paused_until", lambda: 5000)
    monkeypatch.setattr(evenkeel_os_ui, "day_text", lambda seconds: f"day {seconds}")
    assert updates_tool.pause_updates("A tool") == ("Automatic updates are paused until day 5000, so the bad update "
                                                    "doesn't come back. They turn back on by themselves.")
    assert screen.jobs == [("Pausing automatic updates.", ["pkexec", common_tool.SAFE, "updates", "pause"], None,
                            "A tool")]


def automatic(monkeypatch, on, until=None):
    monkeypatch.setattr(updates_tool, "updates_on", lambda: on)
    monkeypatch.setattr(updates_tool, "paused_until", lambda: until)
    monkeypatch.setattr(evenkeel_os_ui, "day_text", lambda seconds: "Friday")


@pytest.mark.parametrize(("answer", "cmd", "said"), [
    ("ok", ["pkexec", common_tool.SAFE, "updates", "resume"],
     "Automatic updates are back on. The next daily update runs as normal."),
    ("extra", ["pkexec", ADMIN_PROGRAM, "updates", "off"],
     "Automatic updates are off. Run System Update yourself to update.")])
def test_paused_updates_can_resume_now_or_turn_off(monkeypatch, screen, answer, cmd, said):
    automatic(monkeypatch, True, 5000)
    screen.answers = [answer]
    assert updates_tool.updates() == 0
    assert screen.asked[0][0].startswith("Automatic updates are paused until Friday, after an undo")
    assert screen.asked[0][1:4] == ("Resume now", "Keep the pause", "Turn off")
    assert [job[1] for job in screen.jobs] == [cmd]
    assert screen.said == [("info", said, "Automatic updates")]


@pytest.mark.parametrize(("on", "until"), [(True, 5000), (True, None), (False, None)])
def test_keeping_things_as_they_are_changes_nothing(monkeypatch, screen, on, until):
    automatic(monkeypatch, on, until)
    screen.answers = ["cancel"]
    assert updates_tool.updates() == 1
    assert screen.jobs == []


def test_turning_automatic_updates_on_needs_no_password(monkeypatch, screen):
    automatic(monkeypatch, False)
    screen.answers = ["ok"]
    assert updates_tool.updates() == 0
    assert screen.asked[0][1:3] == ("Turn on", "Keep them off")
    assert screen.jobs == [("Turning on automatic updates.", ["pkexec", common_tool.SAFE, "updates", "on"], None,
                            "Automatic updates")]
    assert screen.said == [("info", "Automatic updates are on.", "Automatic updates")]


def test_a_change_to_automatic_updates_that_fails_says_nothing_changed(monkeypatch, screen):
    automatic(monkeypatch, False)
    screen.answers = ["ok"]
    screen.codes = [126]
    assert updates_tool.updates() == 1
    assert screen.said == [("warning", "The administrator password wasn't given, so nothing was changed.",
                            "Automatic updates")]


@pytest.mark.parametrize("listed", [{}, {"timestamp": "soon"}, {"timestamp": None}])
def test_a_version_without_a_readable_time_is_from_an_earlier_date(listed):
    assert updates_tool.when(listed) == "an earlier date"
