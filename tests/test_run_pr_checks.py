import datetime
import json
import runpy
import sys
from pathlib import Path

import pytest

import evenkeel_os_ui

SCRIPT = Path(__file__).resolve().parent.parent / "build_files" / "run-pr-checks.py"
checks = evenkeel_os_ui.load_program(SCRIPT, "run_pr_checks")
SHA = "abc123"
BRANCH = "update-locked-versions"
REPO = "owner/repo"
SITE = f"https://github.com/{REPO}"
NAMES = [name for _flow, name in checks.CHECKS]
SINCE = "2026-11-29T10:00:00Z"
COUNTED_RUN = 9


class FakeGitHub:
    """Answers the gh commands the script runs, and reads back the statuses it put on the commit."""

    def __init__(self, commands):
        self.commands = commands
        self.pauses = []

    def statuses_now(self, states):
        found = {"statuses": [{"context": name, "state": state} for name, state in states.items()]}
        self.commands.answer("gh", "api", f"repos/{REPO}/commits/{SHA}/status", stdout=json.dumps(found))

    def runs_listed(self, flow, runs):
        self.commands.answer("gh", "run", "list", "--workflow", flow, "--branch", BRANCH, "--event",
                             "workflow_dispatch", "--commit", SHA, "--json", "databaseId,createdAt",
                             stdout=json.dumps(runs))

    def every_check_runs(self, failing=()):
        self.commands.answer("gh", "api", "-X", "POST")
        self.commands.answer("gh", "workflow", "run")
        for number, (flow, name) in enumerate(checks.CHECKS, start=1):
            self.runs_listed(flow, [{"databaseId": number, "createdAt": SINCE}])
            self.commands.answer("gh", "run", "watch", str(number), "--exit-status", "--interval", "60",
                                 returncode=1 if name in failing else 0)

    def posted(self):
        """The statuses put on the commit, in order: (state, check name, link); each one must be on SHA."""
        found = [cmd for cmd in self.commands.ran if cmd[:4] == ["gh", "api", "-X", "POST"]]
        assert {cmd[4] for cmd in found} <= {f"repos/{REPO}/statuses/{SHA}"}
        return [(cmd[6].removeprefix("state="), cmd[8].removeprefix("context="), cmd[12].removeprefix("target_url="))
                for cmd in found]


@pytest.fixture
def github(commands, monkeypatch):
    monkeypatch.setattr(checks, "REPO", REPO)
    monkeypatch.setattr(checks, "SITE", SITE)
    monkeypatch.setattr(checks, "time_now", lambda: SINCE)
    fake = FakeGitHub(commands)
    monkeypatch.setattr(checks.time, "sleep", fake.pauses.append)
    return fake


def test_nothing_runs_when_every_check_already_passed(github, capsys):
    github.statuses_now(dict.fromkeys(NAMES, "success"))
    assert checks.main(["run-pr-checks.py", BRANCH, SHA]) == 0
    assert len(github.commands.ran) == 1
    assert capsys.readouterr().out == "Every check already passed on this commit.\n"


def test_every_check_runs_and_its_result_is_put_on_the_commit(github, capsys):
    github.statuses_now({**dict.fromkeys(NAMES[:3], "success"), NAMES[3]: "failure"})
    github.every_check_runs()
    assert checks.main(["run-pr-checks.py", BRANCH, SHA]) == 0
    started = [cmd for cmd in github.commands.ran if cmd[1:3] == ["workflow", "run"]]
    assert started == [["gh", "workflow", "run", flow, "--ref", BRANCH] for flow, _name in checks.CHECKS]
    pages = [f"{SITE}/actions/workflows/{flow}" for flow, _name in checks.CHECKS]
    runs = [f"{SITE}/actions/runs/{number}" for number in range(1, 5)]
    assert github.posted() == ([("pending", name, page) for name, page in zip(NAMES, pages, strict=True)]
                               + [("success", name, link) for name, link in zip(NAMES, runs, strict=True)])
    assert capsys.readouterr().out.splitlines()[-1] == "Image build: passed"


def test_a_failed_check_is_put_on_the_commit_as_failed_and_the_job_fails(github, capsys):
    github.statuses_now({})
    github.every_check_runs(failing=("Image build",))
    assert checks.main(["run-pr-checks.py", BRANCH, SHA]) == 1
    assert [state for state, _name, _link in github.posted()[4:]] == ["success", "success", "success", "failure"]
    assert github.posted()[-1] == ("failure", "Image build", f"{SITE}/actions/runs/4")
    assert "Image build: did not pass" in capsys.readouterr().out


def test_only_a_run_started_since_then_counts_and_the_newest_comes_first(github):
    github.runs_listed("build.yml", [{"databaseId": COUNTED_RUN, "createdAt": "2026-11-29T10:00:05Z"},
                                     {"databaseId": 8, "createdAt": "2026-11-29T10:00:01Z"},
                                     {"databaseId": 7, "createdAt": "2026-11-29T09:59:59Z"}])
    assert checks.find_run("build.yml", BRANCH, SHA, SINCE) == COUNTED_RUN


def test_a_check_that_never_starts_is_an_error_on_the_commit(github):
    github.runs_listed("docs.yml", [])
    github.commands.answer("gh", "api", "-X", "POST")
    assert not checks.wait_for("docs.yml", "Check the README and the guides", BRANCH, SHA, SINCE)
    looked = [cmd for cmd in github.commands.ran if cmd[1:3] == ["run", "list"]]
    assert len(looked) == checks.TRIES
    assert github.pauses == [checks.PAUSE] * checks.TRIES
    assert github.posted() == [("error", "Check the README and the guides", f"{SITE}/actions/workflows/docs.yml")]


def test_the_time_is_written_the_way_github_writes_it(monkeypatch):
    late_evening = datetime.datetime(2026, 1, 2, 23, 4, 5, 678, tzinfo=datetime.timezone(datetime.timedelta(hours=-8)))

    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return late_evening.astimezone(tz) if tz else late_evening.replace(tzinfo=None)  # a clock 8 hours behind

    monkeypatch.setattr(checks.datetime, "datetime", Clock)
    assert checks.time_now() == "2026-01-03T07:04:05Z"


def test_run_as_a_program_it_reads_the_repository_from_the_environment(commands, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setattr(sys, "argv", ["run-pr-checks.py", BRANCH, SHA])
    FakeGitHub(commands).statuses_now(dict.fromkeys(NAMES, "success"))
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    assert stopped.value.code == 0
