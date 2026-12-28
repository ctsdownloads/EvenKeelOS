import json
import sys

import evenkeel_os_ui
import pytest

update_helper = evenkeel_os_ui.load_program("/usr/libexec/evenkeel-os-update-helper", "update_helper")
START = 1000.0


@pytest.fixture
def clock(monkeypatch):
    """The time, moved by hand: clock[0] is now."""
    now = [START]
    monkeypatch.setattr(update_helper.time, "time", lambda: now[0])
    return now


@pytest.fixture
def update(monkeypatch, clock):
    """A Progress with the system's apps and network counter faked: .received is the bytes downloaded so far."""
    fresh = update_helper.Progress()
    fresh.received = [0]
    monkeypatch.setattr(update_helper, "added_to_system", lambda: True)
    monkeypatch.setattr(update_helper, "received", lambda: fresh.received[0])
    return fresh


def line(**fields):
    return json.dumps(fields).encode()


def started(update, capsys, title="System", **fields):
    update.read_line(line(msg="Updating", title=title, description="the base", **fields))
    return capsys.readouterr().out


def test_bar_moves_only_inside_the_share_of_the_step(update, capsys):
    update.bar(0.5)
    assert capsys.readouterr().out == ""
    update.low, update.width = 20.0, 40.0
    update.bar(0.5)
    update.bar(7)
    update.bar(-1)
    assert capsys.readouterr().out == "40\n60\n20\n"


def test_a_new_step_resets_the_bar_to_its_share(update, capsys):
    update.parts, update.done, update.stage = 4, 2, "apps"
    assert started(update, capsys, title="Flatpak", overall=30) == "30\n# Updating Flatpak: the base\n"
    assert (update.parts, update.done, update.stage, update.width, update.order) == (0, 0, "", 0.0, [])


def test_the_system_step_takes_its_share_and_lists_its_stages(update, capsys, monkeypatch):
    assert started(update, capsys, overall=10, total=4) == "10\n# Updating System: the base\n"
    assert (update.width, update.order) == (25.0, ["unpack", "apps", "save"])
    monkeypatch.setattr(update_helper, "added_to_system", lambda: False)
    started(update, capsys, total=0)
    assert (update.width, update.order) == (100.0, ["unpack", "save"])


def test_lines_that_are_not_the_updaters_are_ignored(update, capsys):
    update.read_line(b"not json")
    update.read_line(line(msg="Something else"))
    update.read_line(line(msg="Updating"))
    assert capsys.readouterr().out == ""
    assert update.step == ""


def test_download_sizes_and_parts_are_said_and_counted(update, capsys, clock):
    update.read_line(line(msg="layers needed: 3 (1.5 MB)"))
    assert capsys.readouterr().out == "# Updating the system: downloading the new version, 2 MB in 3 parts.\n"
    assert (update.parts, update.size) == (3, 1.5e6)
    clock[0] += 5
    assert (update.since, update.shown, update.said) == (clock[0] - 5, 0, clock[0] - 5)


def test_a_size_that_cannot_be_read_is_said_as_it_was_written(update, capsys):
    update.read_line(line(msg="layers needed: 1 (a lot)"))
    assert capsys.readouterr().out == "# Updating the system: downloading the new version, a lot in 1 parts.\n"
    update.read_line(line(msg="layers needed: 2 (1 GB)"))
    assert capsys.readouterr().out.endswith("1.0 GB in 3 parts.\n")


def test_finished_parts_move_the_bar_and_the_last_one_starts_unpacking(update, capsys):
    started(update, capsys, overall=0, total=1)
    update.read_line(line(msg="[1/4] layer done"))
    assert capsys.readouterr().out == "17\n# Updating the system: downloaded part 1 of 4.\n"
    update.read_line(line(msg="[4/4] layer done"))
    assert capsys.readouterr().out == (
        "70\n# Updating the system: step 1 of 3, unpacking the new version.\n")
    assert update.stage == "unpack"


def test_the_last_part_without_stages_says_nothing(update, capsys):
    update.read_line(line(msg="[2/2] layer done"))
    assert capsys.readouterr().out == ""


def test_a_part_line_that_is_not_done_is_not_a_download_step(update, capsys):
    update.read_line(line(msg="[1/2] layer started"))
    assert capsys.readouterr().out == ""


def test_the_stages_follow_the_updaters_own_lines(update, capsys):
    started(update, capsys, total=1)
    update.read_line(line(msg="Pulling manifest: ghcr.io/x"))
    update.read_line(line(msg="Checking out tree abc"))
    update.read_line(line(msg="Writing OSTree commit abc"))
    update.read_line(line(msg="Staging deployment: done"))
    assert capsys.readouterr().out.splitlines() == [
        "# Updating the system: checking for a new version.", "80",
        "# Updating the system: step 2 of 3, adding the apps you put on the system to the new version.", "89",
        "# Updating the system: step 3 of 3, saving the new version so it starts at your next restart.", "100",
        "# Updating the system: the new version is installed. It starts at your next restart."]
    assert update.stage == ""


def test_lines_for_stages_that_have_not_begun_are_ignored(update, capsys):
    update.read_line(line(msg="Checking out tree abc"))
    update.read_line(line(msg="Writing OSTree commit abc"))
    update.read_line(line(msg="Staging deployment: working"))
    assert capsys.readouterr().out == ""


def test_an_update_with_nothing_new_says_so(update, capsys):
    update.read_line(line(msg="No upgrade available."))
    assert capsys.readouterr().out == "# Updating the system: it is already up to date.\n"


def test_a_stage_that_runs_long_reports_its_time_every_ten_seconds(update, capsys, clock):
    started(update, capsys, total=1)
    update.read_line(line(msg="Pulling manifest"))
    update.install("unpack")
    capsys.readouterr()
    clock[0] += update_helper.PROGRESS_INTERVAL - 1
    update.report_quiet_time()
    assert capsys.readouterr().out == ""
    clock[0] += 1
    update.report_quiet_time()
    assert capsys.readouterr().out == ("# Updating the system: step 1 of 3, unpacking the new version "
                                       "(10 seconds so far).\n")


def test_a_quiet_download_reports_how_far_it_got(update, capsys, clock):
    started(update, capsys, total=1)
    update.read_line(line(msg="layers needed: 2 (200 MB)"))
    capsys.readouterr()
    assert not update.is_downloading_quietly()
    clock[0] += update_helper.PROGRESS_INTERVAL
    assert update.is_downloading_quietly()
    update.received[0] = 100_000_000
    update.report_quiet_time()
    assert capsys.readouterr().out == (
        "35\n# Updating the system: downloading part 1 of 2, about 100 MB of 200 MB so far.\n")
    assert update.said == clock[0]


def test_a_download_without_a_network_reading_says_nothing(update, capsys, clock, monkeypatch):
    update.read_line(line(msg="layers needed: 2 (200 MB)"))
    capsys.readouterr()
    clock[0] += update_helper.PROGRESS_INTERVAL
    monkeypatch.setattr(update_helper, "received", lambda: None)
    update.report_quiet_time()
    assert capsys.readouterr().out == ""


def test_a_long_step_says_it_is_still_working_each_minute(update, capsys, clock):
    started(update, capsys, title="Flatpak")
    update.report_quiet_time()
    assert capsys.readouterr().out == ""
    clock[0] += 125
    update.report_quiet_time()
    update.report_quiet_time()
    assert capsys.readouterr().out == "# Updating Flatpak: the base  (still working, 2 min so far)\n"


def test_nothing_is_said_before_any_step_began(update, capsys):
    update.report_quiet_time()
    assert capsys.readouterr().out == ""


class Pipe:
    """Standard input fed in pieces: None is a pause of PAUSE seconds with nothing to read, b"" is the end."""

    PAUSE = 125

    def __init__(self, clock, *pieces):
        self.clock, self.pieces = clock, list(pieces)

    def fileno(self):
        return 0

    def select(self, *_args):
        if self.pieces[0] is None:
            self.pieces.pop(0)
            self.clock[0] += self.PAUSE
            return [], [], []
        return [self], [], []

    def read(self, _fd, _size):
        return self.pieces.pop(0)


def test_progress_reads_lines_split_across_reads_and_reports_quiet_times(update, clock, monkeypatch, capsys):
    first = line(msg="Updating", title="Flatpak", description="x")
    pipe = Pipe(clock, first[:20], first[20:] + b"\n{", None, b'"msg": "No upgrade available"}\n', b"")
    monkeypatch.setattr(sys, "stdin", pipe)
    monkeypatch.setattr(update_helper, "Progress", lambda: update)
    monkeypatch.setattr(update_helper.select, "select", pipe.select)
    monkeypatch.setattr(update_helper.os, "read", pipe.read)
    update_helper.progress()
    assert capsys.readouterr().out == ("0\n# Updating Flatpak: x\n"
                                       "# Updating Flatpak: x  (still working, 2 min so far)\n"
                                       "# Updating the system: it is already up to date.\n")


def version_with(computer, titles, **fields):
    """A system version on the disk with these lines in its list of changes."""
    d = {"osname": "default", "checksum": "abc", "serial": 0, "timestamp": 1_798_000_000, **fields}
    share = update_helper.health.version_folder(d) / "usr/share/evenkeel-os"
    share.mkdir(parents=True)
    (share / "changes.txt").write_text("\n".join(titles))
    return d


def whats_new_says(monkeypatch, versions, capsys):
    monkeypatch.setattr(update_helper.health, "deployments", lambda: versions)
    update_helper.whats_new()
    return capsys.readouterr().out


def test_whats_new_lists_the_waiting_versions_own_changes(computer, monkeypatch, capsys):
    here = computer / "usr/share/evenkeel-os"
    here.mkdir(parents=True)
    (here / "changes.txt").write_text("2026-12-26\tAlready here (#1)\n")
    waiting = version_with(computer, ["2026-12-27\tFish & chips (#3)", "2026-12-27\tBuild: tidy (#2)",
                                      "2026-12-26\tAlready here (#1)", "2020-01-01\tLong ago"], staged=True)
    running = {**waiting, "staged": False, "booted": True, "timestamp": 1_798_000_000}
    assert whats_new_says(monkeypatch, [waiting, running], capsys) == "What is new:\n- Fish &amp; chips\n"


def test_whats_new_shows_eight_and_counts_the_rest(computer, monkeypatch, capsys):
    waiting = version_with(computer, [f"2027-01-01\tChange {n}" for n in range(10)], staged=True)
    said = whats_new_says(monkeypatch, [waiting, {**waiting, "staged": False, "booted": True}], capsys)
    assert said.splitlines()[-2:] == ["- Change 7", "- and 2 more"]


def test_whats_new_says_nothing_with_no_version_waiting(monkeypatch, capsys):
    assert whats_new_says(monkeypatch, None, capsys) == ""
