"""What updated's program: what it notes before and after each update, at a start, and for each person."""
import json
import os
import runpy
import signal
import stat
import types

import evenkeel_os_health as health
import evenkeel_os_history as history
import evenkeel_os_ui as ui
import pytest
from evenkeel_os_packages import app_list, common
from shell_stand_ins import BUILD_FILES

NOW = 1_798_000_000
DAY = 86400
USAGE_ERROR = 2
STARTED = NOW - 500
note = ui.load_program("/usr/libexec/evenkeel-os-update-history", "note")
MATT = types.SimpleNamespace(pw_name="matt", pw_uid=1000, pw_gid=1000, pw_dir="/home/matt")


class Computer:
    """A computer with system versions on its disk; answers the programs the history asks."""

    def __init__(self, root):
        self.root, self.versions, self.packages = root, [], {}
        self.apps, self.own = {"org.a": ["A", "1", "x"]}, {}
        self.busy, self.asked = "", []
        self.has("old", 100, {"nano": "1-1"}, ["2026-12-01\tFirst (#1)"])
        self.has("new", 200, {"nano": "2-1", "vim": "9-1"}, ["2026-12-20\tSecond (#2)", "2026-12-01\tFirst (#1)"])

    def has(self, name, made, packages, titles):
        """Put a version on the disk; packages None: its list can't be read."""
        top = self.root / f"ostree/deploy/default/deploy/{name}.0"
        (top / "usr/share/evenkeel-os").mkdir(parents=True, exist_ok=True)
        (top / "usr/share/evenkeel-os/changes.txt").write_text("\n".join(titles))
        self.packages[str(top / "usr/share/rpm")] = packages
        self.versions = [v for v in self.versions if v["checksum"] != name]
        self.versions.append({"osname": "default", "serial": 0, "checksum": name, "timestamp": made})

    def runs(self, booted, staged=None):
        for v in self.versions:
            v["booted"], v["staged"] = v["checksum"] == booted, v["checksum"] == staged

    def lines(self, cmd, _limit=None):
        self.asked.append(cmd)
        if cmd[0] == "rpm":
            packages = self.packages[cmd[2].split("=")[1]]
            return None if packages is None else ["gpg-pubkey\tx-1", *(f"{n}\t{v}" for n, v in packages.items())]
        if cmd[0] == "flatpak":
            return None if self.apps is None else ["\t".join([key, *app]) for key, app in self.apps.items()]
        assert cmd[0] == "setpriv"
        return [json.dumps(self.own)]

    def saved(self, name=history.SHARED):
        return json.loads((self.root / history.FOLDER.lstrip("/") / name).read_text())

    def entries(self, name=history.SHARED):
        return self.saved(name)["entries"]


@pytest.fixture
def pc(computer, monkeypatch):
    """The computer runs "new", with "old" kept beside it; nobody is logged in."""
    fake = Computer(computer)
    fake.runs("new")
    monkeypatch.setattr(note, "lines_of", fake.lines)
    monkeypatch.setattr(note, "require_root", lambda: None)
    monkeypatch.setattr(note, "started_at", lambda: STARTED)
    monkeypatch.setattr(note, "people", lambda _folder: [])
    monkeypatch.setattr(note.pwd, "getpwuid", {1000: MATT}.__getitem__)
    monkeypatch.setattr(note.os, "fchown", lambda *_args: None)
    monkeypatch.setattr(note.time, "time", lambda: NOW)
    monkeypatch.setattr(note.signal, "alarm", lambda _seconds: None)
    monkeypatch.setattr(health, "deployments", lambda: fake.versions)
    monkeypatch.setattr(health, "command_output", lambda _cmd: (0, fake.busy))
    monkeypatch.delenv("SERVICE_RESULT", raising=False)
    return fake


def system(**changes):
    return {"from": "old", "to": "new", "titles": ["Second"],
            "packages": [["nano", "1-1", "2-1"], ["vim", None, "9-1"]], "started": STARTED, **changes}


def test_the_first_time_lists_the_update_the_computer_already_had(pc):
    assert note.main(["start"]) == 0
    assert pc.entries() == [{"time": STARTED, "how": "first", "system": system()}]
    assert pc.saved()["apps"] == {"store": pc.apps}


def test_a_computer_with_no_version_before_starts_with_an_empty_list(pc):
    pc.versions = pc.versions[1:]
    note.main(["start"])
    assert pc.entries() == []


def test_a_newer_version_kept_beside_the_running_one_is_no_update(pc):
    pc.runs("old")
    note.main(["start"])
    assert pc.entries() == []


def test_an_automatic_update_is_noted_with_what_it_brought_and_starts_later(pc):
    note.main(["before", "uupd"])
    assert pc.saved()["running"] == "uupd"
    pc.has("next", 300, {"nano": "2-1"}, ["2026-12-21\tREADME: words (#4)", "2026-12-21\tThird (#3)",
                                         "2026-12-20\tSecond (#2)"])
    pc.runs("new", "next")
    pc.apps = {"org.a": ["A", "2", "y"], "org.b": ["B", "1", "z"]}
    note.main(["after", "uupd"])
    waiting = {"time": NOW, "how": "uupd",
               "system": {"from": "new", "to": "next", "titles": ["Third"], "packages": [["vim", "9-1", None]]},
               "apps": [["store", "A", "1", "2"], ["store", "B", None, "1"]]}
    assert pc.entries()[1:] == [waiting]
    assert "running" not in pc.saved()
    pc.runs("next")
    note.main(["start"])
    assert pc.entries()[1]["system"]["started"] == STARTED


def test_changes_found_before_an_update_belong_to_no_update(pc):
    note.main(["start"])
    pc.apps = {}
    note.main(["before", "uupd-manual"])
    note.main(["after", "uupd-manual"])
    assert pc.entries()[1:] == [{"time": NOW, "how": "between", "apps": [["store", "A", "1", None]]}]


def test_an_update_the_power_cut_short_gets_its_changes_at_the_next_start(pc):
    note.main(["before", "uupd"])
    pc.apps["org.a"] = ["A", "2", "y"]
    note.main(["start"])
    assert pc.entries()[-1]["how"] == "uupd"


def test_going_back_and_using_the_newer_version_again_are_named(pc):
    note.main(["start"])
    for running, how in (("old", "undo"), ("new", "again")):
        pc.runs(running)
        note.main(["start"])
        assert (pc.entries()[-1]["how"], pc.entries()[-1]["system"]["titles"]) == (how, ["Second"])
    assert pc.entries()[1]["system"]["packages"] == [["nano", "2-1", "1-1"], ["vim", "9-1", None]]


def update_waits(pc):
    """An automatic update that put version "next" on the disk, to start at the next restart."""
    note.main(["before", "uupd"])
    pc.has("next", 300, {"nano": "3-1"}, ["2026-12-21\tThird (#3)"])
    pc.runs("new", "next")
    note.main(["after", "uupd"])


def test_a_waiting_version_that_went_is_taken_out_and_no_undo(pc):
    update_waits(pc)
    pc.versions.pop()
    pc.runs("new")
    note.main(["start"])
    assert [e["how"] for e in pc.entries()] == ["first", "uupd"]
    assert pc.entries()[-1]["system"]["taken_out"] is True
    update_waits(pc)
    assert [e["how"] for e in pc.entries()] == ["first", "uupd", "uupd"]
    assert "taken_out" not in pc.entries()[-1]["system"]


def test_a_new_version_that_failed_to_start_is_an_undo(pc):
    update_waits(pc)
    pc.runs("new")
    pc.versions[-1]["staged"] = False
    note.main(["start"])
    assert [e["how"] for e in pc.entries()] == ["first", "uupd", "undo"]


def test_an_app_taken_off_the_system_again_is_no_undo(pc):
    note.main(["start"])
    pc.has("with-vpn", 300, {"nano": "2-1", "vim": "9-1", "vpn": "5-1"}, [])
    pc.versions[-1]["base-checksum"] = "new"
    for running in ("with-vpn", "new"):
        pc.runs(running)
        note.main(["start"])
    assert [(e["how"], e["system"]["packages"]) for e in pc.entries()[1:]] == [
        ("between", [["vpn", None, "5-1"]]), ("between", [["vpn", "5-1", None]])]


def test_an_update_put_back_after_an_undo_is_still_that_update(pc):
    update_waits(pc)
    for running in ("next", "new"):
        pc.runs(running)
        note.main(["start"])
    update_waits(pc)
    assert [e["how"] for e in pc.entries()] == ["first", "uupd", "undo", "uupd"]


def test_the_same_version_started_again_adds_nothing(pc):
    note.main(["start"])
    note.main(["start"])
    assert len(pc.entries()) == 1


def test_a_package_list_that_cannot_be_read_leaves_its_changes_to_the_next_version(pc):
    note.main(["start"])
    pc.has("next", 300, None, ["2026-12-21\tThird (#3)"])
    pc.runs("next")
    note.main(["start"])
    assert pc.entries()[-1]["system"]["packages"] is None
    pc.has("last", 400, {"nano": "3-1", "vim": "9-1"}, [])
    pc.runs("last")
    note.main(["start"])
    assert pc.entries()[-1]["system"]["packages"] == [["nano", "2-1", "3-1"]]


def test_titles_that_only_dropped_off_the_end_of_a_list_are_not_changes():
    assert note.new_titles(["2026-12-20\tB", "2026-12-10\tA"], ["2026-12-01\tVery old", "2026-12-20\tB"]) == []
    assert note.new_titles([], ["2026-12-01\tA"]) == []


def test_apps_that_cannot_be_read_are_not_called_removed(pc):
    note.main(["start"])
    pc.apps = None
    note.main(["start"])
    assert len(pc.entries()) == 1 and pc.saved()["apps"]["store"]


def test_versions_that_cannot_be_read_still_note_the_apps(pc, monkeypatch):
    monkeypatch.setattr(health, "deployments", lambda: None)
    note.main(["start"])
    assert pc.saved().keys() == {"entries", "apps"}
    note.main(["after", "uupd"])
    monkeypatch.undo()
    assert pc.saved()["running"] == "uupd"        # its system part is still to be looked at


def test_each_persons_own_apps_are_read_as_them_and_kept_for_them_alone(pc, monkeypatch):
    given = []
    monkeypatch.setattr(note, "people", lambda _folder: [MATT])
    monkeypatch.setattr(note, "home_of", lambda _person: "matt 7")
    monkeypatch.setattr(note.os, "fchown", lambda _fd, uid, gid: given.append((uid, gid)))
    pc.own = {"brew": {"jq": ["jq", "1", ""]}}
    note.main(["before", "uupd"])
    pc.own = {"brew": {"jq": ["jq", "2", ""]}, "boxes": {}}
    note.main(["after", "uupd"])
    assert pc.entries("user-1000.json") == [{"time": NOW, "how": "uupd", "apps": [["brew", "jq", "1", "2"]]}]
    asked = next(cmd for cmd in pc.asked if cmd[0] == "setpriv")
    assert asked[1:5] == ["--reuid=1000", "--regid=1000", "--init-groups", "--reset-env"]
    folder = pc.root / history.FOLDER.lstrip("/")
    modes = [stat.filemode((folder / name).stat().st_mode) for name in ("user-1000.json", history.SHARED)]
    assert modes == ["-r--------", "-rw-r--r--"]
    assert given == [(1000, -1)] * 2


def test_a_restart_before_all_is_noted_still_tells_which_update_it_was(pc, monkeypatch):
    monkeypatch.setattr(note, "people", lambda _folder: [MATT])
    monkeypatch.setattr(note, "home_of", lambda _person: "matt 7")
    pc.own = {"brew": {"jq": ["jq", "1", ""]}}
    note.main(["before", "uupd-manual"])
    pc.own = {"brew": {"jq": ["jq", "2", ""]}}
    pc.apps = {}
    save = note.save

    def went_off(name, saved, uid=None):
        save(name, saved, uid)
        raise SystemExit
    monkeypatch.setattr(note, "save", went_off)
    with pytest.raises(SystemExit):
        note.main(["after", "uupd-manual"])
    monkeypatch.setattr(note, "save", save)
    note.main(["start"])
    assert [e["how"] for e in pc.entries("user-1000.json") + pc.entries()[1:]] == ["uupd-manual", "uupd-manual"]


def test_only_root_can_hold_the_lock(pc):
    note.main(["start"])
    assert stat.filemode((pc.root / history.FOLDER.lstrip("/") / ".lock").stat().st_mode) == "-rw-------"


def test_the_daily_check_waiting_for_an_answer_holds_up_no_other_look(monkeypatch):
    asked = []
    monkeypatch.setattr(health, "command_output", lambda cmd: asked.append(cmd[-1]) or (0, "ActiveState=inactive"))
    assert note.other_update_running("uupd-manual") is False
    assert asked == ["uupd.service", "uupd-manual.service"]


def test_lists_of_deleted_accounts_go(pc):
    folder = pc.root / history.FOLDER.lstrip("/")
    folder.mkdir(parents=True)
    for name in ("user-1000.json", "user-1001.json", "user-x.json"):
        (folder / name).write_text("{}")
    note.main(["start"])
    assert sorted(p.name for p in folder.glob("user-*")) == ["user-1000.json"]


def test_updates_over_a_year_old_drop_off(pc):
    note.main(["start"])
    saved = pc.saved()
    saved["entries"].insert(0, {"time": NOW - 400 * DAY, "how": "uupd", "apps": []})
    (pc.root / history.FOLDER.lstrip("/") / history.SHARED).write_text(json.dumps(saved))
    note.main(["start"])
    assert [e["how"] for e in pc.entries()] == ["first"]


@pytest.mark.parametrize(("states", "noted"), [("ActiveState=activating\nSubState=start\n", False),
                                               ("ActiveState=activating\nSubState=auto-restart\n", True),
                                               ("ActiveState=inactive\nSubState=dead\n", True)])
def test_another_updater_at_work_notes_the_changes_itself(pc, states, noted):
    pc.busy = states
    assert note.main(["before", "uupd-manual"]) == 0
    assert (pc.root / history.FOLDER.lstrip("/")).exists() == noted


@pytest.mark.parametrize(("result", "looked"), [("success", True), ("exit-code", True), ("exec-condition", False)])
def test_an_updater_that_ended_is_looked_at_in_a_service_of_its_own(monkeypatch, result, looked):
    asked = []
    monkeypatch.setattr(note.signal, "alarm", lambda _seconds: None)
    monkeypatch.setattr(health, "command_output", asked.append)
    monkeypatch.setenv("SERVICE_RESULT", result)
    assert note.main(["ended", "uupd"]) == 0
    start = ["systemctl", "start", "--no-block", "evenkeel-os-update-history@uupd.service"]
    assert asked == ([start] if looked else [])


@pytest.mark.parametrize("arguments", [[], ["before"], ["before", "sshd"], ["later", "uupd"]])
def test_anything_else_gives_the_usage(pc, arguments, capsys):
    assert note.main(arguments) == USAGE_ERROR
    assert "before UNIT | ended UNIT | after UNIT | start | mine" in capsys.readouterr().out


def test_a_time_limit_is_set_before_anything_else(pc, monkeypatch):
    limits = []
    monkeypatch.setattr(note.signal, "alarm", limits.append)
    note.main([])
    note.main(["before"])
    assert limits == [note.TIME_LIMIT, note.HOLD_UP]


def test_it_runs_as_a_program(monkeypatch):
    monkeypatch.setattr("sys.argv", ["evenkeel-os-update-history", "nothing"])
    monkeypatch.setattr(signal, "alarm", lambda _seconds: None)
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(BUILD_FILES / "evenkeel-os-update-history"), run_name="__main__")
    assert stopped.value.code == USAGE_ERROR


def test_program_lines_are_none_when_it_fails(commands):
    commands.answer("flatpak", stdout="a\nb\n")
    commands.answer("rpm", returncode=1, stdout="a\n")
    commands.answer("setpriv", error=OSError())
    assert [note.lines_of([p]) for p in ("flatpak", "rpm", "setpriv")] == [["a", "b"], None, None]


def test_two_kinds_of_one_package_show_both_versions(commands):
    commands.answer("rpm", stdout="mesa\t2-1\nmesa\t1-1\nmesa\t2-1\n")
    assert note.installed_packages("/x") == {"mesa": "1-1, 2-1"}


def test_the_start_time_comes_from_how_long_the_computer_has_been_on(computer, monkeypatch):
    monkeypatch.setattr(note.time, "time", lambda: NOW)
    assert note.started_at() == NOW
    (computer / "proc").mkdir()
    (computer / "proc/uptime").write_text("100.5 90\n")
    assert note.started_at() == NOW - 101


def test_people_are_those_logged_in_or_seen_before_and_homebrews_owner(computer, monkeypatch):
    owner = os.getuid()
    accounts = {uid: types.SimpleNamespace(pw_name=f"p{uid}", pw_uid=owner, pw_dir=f"/home/p{uid}")
                for uid in (1000, 1001, 1002, 1003)}
    monkeypatch.setattr(note.pwd, "getpwuid", {**accounts, 42: None}.__getitem__)
    monkeypatch.setattr(note, "PEOPLE", range(1000, 60001))
    for folder in ("run/user/1000", "run/user/42", "run/user/60578", "run/user/1002", "lists", "home/p1000",
                   "home/p1001"):
        (computer / folder).mkdir(parents=True)
    for name in ("user-1001.json", "user-1004.json", "user-x.json"):
        (computer / "lists" / name).write_text("{}")
    assert [p.pw_name for p in note.people(computer / "lists")] == ["p1000", "p1001"]       # p1002 has no home folder
    (computer / note.BREW.lstrip("/")).mkdir(parents=True)
    monkeypatch.setattr(note, "PEOPLE", range(owner, 60001))
    accounts[owner] = types.SimpleNamespace(pw_name="brew", pw_uid=owner, pw_dir="/home/p1000")
    monkeypatch.setattr(note.pwd, "getpwuid", accounts.__getitem__)
    assert "brew" in [p.pw_name for p in note.people(computer / "lists")]


def test_a_home_folder_belongs_to_its_account(computer):
    (computer / "home/matt").mkdir(parents=True)
    owner = os.getuid()
    mine = types.SimpleNamespace(pw_name="matt", pw_uid=owner, pw_dir="/home/matt")
    assert note.home_of(mine).startswith("matt ")
    assert note.home_of(types.SimpleNamespace(**{**vars(mine), "pw_uid": owner + 1})) is None


def test_a_new_account_with_a_deleted_ones_id_starts_its_own_list(pc, monkeypatch):
    homes = ["matt 7"]
    monkeypatch.setattr(note, "people", lambda _folder: [MATT])
    monkeypatch.setattr(note, "home_of", lambda _person: homes[-1])
    pc.own = {"brew": {"jq": ["jq", "1", ""]}}
    note.main(["start"])
    pc.own = {"brew": {}}
    note.main(["start"])
    assert len(pc.entries("user-1000.json")) == 1
    homes.append("ann 9")
    note.main(["start"])
    assert pc.saved("user-1000.json") == {"home": "ann 9", "entries": [], "apps": {"brew": {}}}


@pytest.mark.parametrize("text", ["", "[]", "3", '{"brew": 1}', '{"brew": {"a": 1}}', '{"other": {}}'])
def test_a_list_of_the_wrong_shape_counts_as_no_apps(text):
    assert note.checked_apps(text) == {}


def test_a_persons_list_is_cut_to_size():
    apps = {"brew": {"a": ["n" * 500, 2, None], "b": ["too", "few"]}}
    assert note.checked_apps(json.dumps(apps)) == {"brew": {"a": ["n" * note.MOST_LETTERS, "2", "None"]}}


def homebrew(computer):
    top = computer / note.BREW.lstrip("/")
    for folder in ("opt", "Cellar/jq/1.8.0", "Cellar/jq/1.8.1", "Caskroom/font/2.0", "Caskroom/font/.metadata"):
        (top / folder).mkdir(parents=True)
    (top / "opt/jq").symlink_to("../Cellar/jq/1.8.1")
    return top


def test_homebrew_lists_the_version_in_use_for_the_account_that_has_it(computer, monkeypatch):
    assert note.homebrew() == {}
    top = homebrew(computer)
    assert note.homebrew() == {"jq": ["jq", "1.8.1", ""], "font (app)": ["font (app)", "2.0", ""]}
    (top / "Cellar/half-installed").mkdir()
    assert note.homebrew()["half-installed"] == ["half-installed", "", ""]
    owner = os.getuid()
    monkeypatch.setattr(note.os, "getuid", lambda: owner + 1)
    assert note.homebrew() == {}


STATUS = """Package: hello
Status: install ok installed
Version: 2.12-1
Description: a line
 more: text

Package: gone
Status: deinstall ok config-files
Version: 1

Package: other
Status: install ok installed
Version: 3
"""


@pytest.fixture
def boxes(tmp_path, monkeypatch):
    """A person with an app in each box, and the boxes' files where podman keeps them."""
    files = tmp_path / note.BOX_FILES
    (files / "overlay-containers").mkdir(parents=True)
    (files / "overlay-containers/containers.json").write_text(json.dumps(
        [{"names": ["someone-elses"], "layer": "x"}, {"names": ["evenkeel-ubuntu"], "layer": "deb"},
         {"names": ["evenkeel-fedora"], "layer": "rpm"}]))
    (files / "overlay/deb/diff/var/lib/dpkg").mkdir(parents=True)
    (files / "overlay/deb/diff/var/lib/dpkg/status").write_text(STATUS)
    (files / "overlay/rpm/diff" / note.BOX_RPM_LIST).mkdir(parents=True)
    (files / "overlay/rpm/diff" / note.BOX_RPM_LIST / "rpmdb.sqlite").write_text("list")
    monkeypatch.setattr(common, "HOME", tmp_path)
    records = [{"package": "hello", "where": "evenkeel-ubuntu", "title": "Hello"},
               {"package": "brave", "where": "evenkeel-fedora", "title": "Brave"},
               {"package": "org.a", "where": "flathub", "title": "A"}]
    monkeypatch.setattr(app_list, "load", lambda: records)
    return types.SimpleNamespace(files=files, records=records)


def test_box_apps_are_read_from_the_boxes_files(boxes, commands):
    commands.answer("rpm", stdout="brave\t1.9-1\n")
    assert note.box_apps() == {"rpm:brave": ["Brave", "1.9-1", ""], "deb:hello": ["Hello", "2.12-1", ""]}
    (asked,) = commands.ran
    assert str(boxes.files) not in " ".join(asked) and asked[-1] == "brave"      # a copy, not the box's own list


def test_a_box_that_cannot_be_read_says_nothing_about_its_apps(boxes, commands):
    commands.answer("rpm", returncode=1)
    assert note.box_apps() is None
    commands.answer("rpm", stdout="brave\t1.9-1\n")
    (boxes.files / "overlay/deb/diff/var/lib/dpkg/status").unlink()
    assert note.box_apps() is None
    (boxes.files / "overlay-containers/containers.json").write_text("[]")
    assert note.box_apps() is None


def test_nobody_without_box_apps_needs_a_box(boxes):
    boxes.records.clear()
    assert note.box_apps() == {}


def test_mine_prints_the_apps_it_could_read(monkeypatch, capsys):
    monkeypatch.setattr(note.signal, "alarm", lambda _seconds: None)
    monkeypatch.setattr(note, "flatpaks", lambda where: {where: ["A", "1", "x"]})
    monkeypatch.setattr(note, "homebrew", dict)
    monkeypatch.setattr(note, "box_apps", lambda: None)
    assert note.main(["mine"]) == 0
    assert json.loads(capsys.readouterr().out) == {"store": {"--user": ["A", "1", "x"]}, "brew": {}}


def test_every_updater_tells_the_program_and_none_can_be_stopped_by_it():
    lines = (BUILD_FILES / "52-evenkeel-os-history.conf").read_text().splitlines()
    assert lines[2:] == ["ExecStartPre=-/usr/libexec/evenkeel-os-update-history before %N",
                         "ExecStopPost=-/usr/libexec/evenkeel-os-update-history ended %N"]
