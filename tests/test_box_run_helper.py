"""Starting and quitting box apps: evenkeel-os-box-run, with a stand-in distrobox-enter that runs the command here."""
import os
import shutil
import signal
import subprocess
import time

import pytest
from shell_stand_ins import BUILD_FILES, REAL_POPEN

BOX_RUN = BUILD_FILES / "evenkeel-os-box-run"
BIG_LOG = 5_000_001
WAIT_SECONDS = 10
SIGNALLED = 128
USAGE = "usage: evenkeel-os-box-run BOX COMMAND [ARGS...]\n"
STOP_USAGE = "usage: evenkeel-os-box-run --stop KEY\n"
ODD_CODE = 3
STOP_WAITS = 20


class Apps:
    """The box-run program run in a Sandbox: start(*args) gives the started process; state and logs are its folders."""

    def __init__(self, box):
        self.box = box
        self.state = box.root / "runtime" / "evenkeel-os-box-apps"
        self.logs = box.root / ".cache" / "evenkeel-os" / "logs"
        self.started = []

    def start(self, *args, **env):
        full = self.box.environment(FAKE_DIR=str(self.box.root), XDG_RUNTIME_DIR=str(self.box.root / "runtime"),
                                    TEXTDOMAIN="x", **env)
        process = REAL_POPEN(["bash", str(BOX_RUN), *args], env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             text=True, start_new_session=True)
        self.started.append(process)
        return process


@pytest.fixture
def box_run(box):
    """The box-run program with stand-ins for the box and the apps in it."""
    box.stand_in("distrobox-enter", 'shift 3; exec "$@"')      # -n BOX -- COMMAND...
    box.stand_in("notify-send")
    box.stand_in("myapp", 'echo "output of myapp $*"; echo "problem" >&2; echo "textdomain=${TEXTDOMAIN-unset}"; '
                 'exit "${APP_EXIT:-0}"')
    box.stand_in("sleeper", 'sleep 60 & echo $! > "$FAKE_DIR/child"; wait')
    (box.root / "runtime").mkdir()
    apps = Apps(box)
    yield apps
    for process in apps.started:
        kill_group(process)
        process.wait()
        process.stdout.close()
        process.stderr.close()


def kill_group(process):
    """Ends a started process and everything it started: each leads a group of its own."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        return


def wait_for(path):
    deadline = time.monotonic() + WAIT_SECONDS
    while not (path.exists() and path.read_text().strip()):
        assert time.monotonic() < deadline, f"{path} never appeared"
        time.sleep(0.05)
    return path.read_text().strip()


def is_alive(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    return True


def wait_until_gone(pid):
    deadline = time.monotonic() + WAIT_SECONDS
    while is_alive(pid):
        assert time.monotonic() < deadline, f"process {pid} is still running"
        time.sleep(0.05)


def finished(process):
    out, err = process.communicate(timeout=WAIT_SECONDS)
    return process.returncode, out, err


def desktop_file(box, name, key):
    folder = box.root / ".local" / "share" / "applications"
    folder.mkdir(parents=True)
    (folder / "other.desktop").write_text("Name=Other\nExec=other --stop nothing\n")
    (folder / f"{key}.desktop").write_text(f"[Desktop Entry]\nName={name}\nExec=evenkeel-os-box-run --stop {key}\n")


def test_an_app_runs_in_its_box_with_its_output_in_a_log(box_run):
    code, out, err = finished(box_run.start("mybox", str(box_run.box.bin / "myapp"), "--flag"))
    assert (code, out, err) == (0, "", "")
    assert box_run.box.calls()[0].startswith("distrobox-enter -n mybox -- env EVENKEEL_PID=")
    assert box_run.box.calls()[1] == "myapp --flag"
    assert (box_run.logs / "myapp.log").read_text() == "output of myapp --flag\nproblem\ntextdomain=unset\n"


def test_the_apps_exit_code_comes_back_and_its_pid_is_forgotten(box_run):
    assert finished(box_run.start("mybox", "myapp", APP_EXIT=str(ODD_CODE)))[0] == ODD_CODE
    assert not list(box_run.state.glob("*.pid"))


def test_a_big_log_is_set_aside_but_a_small_one_is_added_to(box_run):
    box_run.logs.mkdir(parents=True)
    log = box_run.logs / "myapp.log"
    log.write_text("earlier\n")
    finished(box_run.start("mybox", "myapp"))
    assert log.read_text().startswith("earlier\noutput of myapp")
    with log.open("w") as big:
        big.truncate(BIG_LOG)
    finished(box_run.start("mybox", "myapp"))
    assert log.read_text() == "output of myapp \nproblem\ntextdomain=unset\n"
    assert (box_run.logs / "myapp.log.old").stat().st_size == BIG_LOG


@pytest.mark.parametrize("args", [[], ["mybox"]])
def test_starting_without_a_command_shows_the_usage(box_run, args):
    assert finished(box_run.start(*args)) == (2, USAGE, "")
    assert box_run.box.calls() == []


def test_quitting_without_a_key_shows_the_usage(box_run):
    assert finished(box_run.start("--stop")) == (2, STOP_USAGE, "")


@pytest.fixture
def running(box_run):
    """An app running in its box: (the box-run process, the app's process id, the id of the app's own child)."""
    process = box_run.start("mybox", "sleeper")
    child = wait_for(box_run.box.root / "child")
    app = wait_for(next(box_run.state.glob("sleeper.*.pid")))
    return process, app, child


def test_quitting_stops_the_app_and_everything_it_started_and_says_so(box_run, running):
    process, app, child = running
    desktop_file(box_run.box, "My Sleeper", "sleeper")
    assert finished(box_run.start("--stop", "sleeper")) == (0, "", "")
    assert finished(process)[0] == SIGNALLED + signal.SIGTERM
    assert not is_alive(app)
    assert not is_alive(child)
    assert not list(box_run.state.glob("*.pid"))
    notice = [call for call in box_run.box.calls() if call.startswith("notify-send")]
    assert len(notice) == 1
    assert notice[0].startswith("notify-send --app-name=My Sleeper --icon=application-exit-symbolic Quitting My")
    assert "Stopping My Sleeper in its box. This takes a few seconds." in notice[0]


def test_an_app_that_ignores_the_stop_request_is_killed_after_the_wait(box_run):
    real_sleep = shutil.which("sleep")
    box = box_run.box
    box.stand_in("sleep")   # the helper's half-second waits pass at once; the app below keeps the real one
    box.stand_in("stubborn", 'trap "" TERM; "$REAL_SLEEP" 60 & echo $! > "$FAKE_DIR/child"; wait')
    process = box_run.start("mybox", "stubborn", REAL_SLEEP=real_sleep)
    child = wait_for(box.root / "child")
    app = wait_for(next(box_run.state.glob("stubborn.*.pid")))
    assert finished(box_run.start("--stop", "stubborn", EVENKEEL_QUIET="1")) == (0, "", "")
    assert box.calls().count("sleep 0.5") == STOP_WAITS
    wait_until_gone(app)
    wait_until_gone(child)
    assert finished(process)[0] == SIGNALLED + signal.SIGKILL


def test_an_app_without_a_launcher_is_named_by_its_key_in_the_notice(box_run, running):
    finished(box_run.start("--stop", "sleeper"))
    assert [call for call in box_run.box.calls() if call.startswith("notify-send --app-name=sleeper ")]


def test_a_quiet_quit_shows_no_notice(box_run, running):
    finished(box_run.start("--stop", "sleeper", EVENKEEL_QUIET="1"))
    assert not is_alive(running[1])
    assert not [call for call in box_run.box.calls() if call.startswith("notify-send")]


def test_stopping_the_helper_itself_stops_the_app_and_ends_quietly_with_success(box_run, running):
    process, app, child = running
    process.send_signal(signal.SIGTERM)
    assert finished(process)[0] == 0
    wait_until_gone(app)
    wait_until_gone(child)
    assert not list(box_run.state.glob("*.pid"))


def test_quitting_an_app_that_has_already_ended_only_clears_its_pid_file(box_run):
    gone = REAL_POPEN(["true"])
    gone.wait()
    box_run.state.mkdir(parents=True)
    stale = box_run.state / f"myapp.{gone.pid}.pid"
    stale.write_text(f"{gone.pid}\n")
    assert finished(box_run.start("--stop", "myapp")) == (0, "", "")
    assert not stale.exists()
    assert not [call for call in box_run.box.calls() if call.startswith("notify-send")]


def test_quitting_an_app_that_is_not_running_does_nothing(box_run):
    assert finished(box_run.start("--stop", "myapp")) == (0, "", "")
    assert box_run.box.calls() == []
