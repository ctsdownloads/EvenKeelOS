"""The question asked about a new Wi-Fi network: evenkeel-os-network-ask, its watcher and its window."""
import sys

import evenkeel_os_ui
import pytest
from panel_fakes import Widget, install_toolkit, network
from recorder import recording

ask_program = evenkeel_os_ui.load_program("build_files/evenkeel-os-network-ask", "network_ask")
net = ask_program.net
UUID = "0123456789abcdef0123456789abcdef0123"
ASKED = network("Cafe")
ASKED.uuid, ASKED.zone = UUID, ""
USAGE_EXIT = 2
LOOKS_WITH_TWO_CHANGES = 3   # once at the start, then after each of the two changes
LOOKS_WITH_A_BURST = 3     # a, b and c settle into one look; then d; then the end of the lines


class StopWatchingError(Exception):
    """Ends the watcher's endless loop."""


class Check(Widget):
    """A radio button that says whether it is picked."""

    def get_active(self):
        return self.kwargs.get("active", False)


class Monitor:
    """nmcli monitor: says one line for each line given, then that NetworkManager has gone."""

    def __init__(self, lines):
        self.lines = iter(lines)
        self.stdout = self
        self.waited = False

    def readline(self):
        return next(self.lines, "")

    def wait(self):
        self.waited = True


class Question(Widget):
    """A question window as a started program: poll() gives its exit code once finished, and is counted."""

    def __init__(self, code):
        super().__init__()
        self.code, self.polls = code, 0

    def poll(self):
        self.polls += 1
        return self.code


class Programs:
    """Stands in for Popen: nmcli monitor gets the next scripted monitor, anything else is a question window."""

    def __init__(self, monitors, finished=()):
        self.monitors, self.windows, self.started, self.cut_short = list(monitors), [], [], False
        self.finished = set(finished)

    def __call__(self, argv, **_kwargs):
        self.started.append(argv)
        if argv[0] == "nmcli":
            if not self.monitors:
                raise OSError("no nmcli")
            return self.monitors.pop(0)
        window = Question(0 if argv[1] in self.finished else None)
        self.windows.append(window)
        return window


@pytest.fixture
def watching(monkeypatch):
    """Runs watch() on a scripted nmcli; gives (watch_with, programs, sleeps, listed networks)."""
    sleeps, listed = [], []

    def sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) > 1:
            raise StopWatchingError

    monkeypatch.setattr(ask_program.time, "sleep", sleep)
    monkeypatch.setattr(ask_program.select, "select", lambda *_args: ([], [], []))
    monkeypatch.setattr(net, "networks", lambda: listed)
    monkeypatch.setattr(sys, "argv", ["/usr/bin/evenkeel-os-network-ask"])

    def watch_with(*monitors, finished=()):
        programs = Programs(monitors, finished)
        monkeypatch.setattr(ask_program.subprocess, "Popen", programs)
        try:
            ask_program.watch()
        except StopWatchingError:
            programs.cut_short = True
        return programs

    return watch_with, sleeps, listed


def test_a_new_password_network_gets_one_question_window_for_its_uuid(watching):
    watch_with, sleeps, listed = watching
    listed.append(ASKED)
    programs = watch_with(Monitor(["connected\n"]))
    window = ["/usr/bin/evenkeel-os-network-ask", UUID]
    assert programs.started == [["nmcli", "monitor"], window, ["nmcli", "monitor"]]
    assert sleeps == [10]


def test_a_finished_question_is_dropped_and_its_network_is_not_asked_again(watching):
    watch_with, _sleeps, listed = watching
    other = network("Hotel")
    other.uuid = "fedcba9876543210fedcba9876543210fedc"
    listed += [ASKED, other]
    programs = watch_with(Monitor(["a\n", "b\n"]), finished={UUID})
    done, open_one = programs.windows
    assert [argv[1] for argv in programs.started if argv[0] != "nmcli"] == [UUID, other.uuid]
    assert (done.polls, open_one.polls) == (1, LOOKS_WITH_TWO_CHANGES)


def test_networks_that_are_not_waiting_for_an_answer_get_no_window(watching):
    watch_with, _sleeps, listed = watching
    listed += [network("Home", zone="evenkeel-home"), network("Open", secured=False), network("Off", device="")]
    programs = watch_with(Monitor(["connected\n"]))
    assert programs.windows == []


def test_a_network_is_asked_about_once_even_after_networkmanager_restarts(watching):
    watch_with, sleeps, listed = watching
    listed.append(ASKED)
    first, second = Monitor(["a\n", "b\n"]), Monitor(["c\n"])
    programs = watch_with(first, second)
    assert programs.started == [["nmcli", "monitor"], ["/usr/bin/evenkeel-os-network-ask", UUID], ["nmcli", "monitor"]]
    assert len(programs.windows) == 1
    assert programs.cut_short
    assert (first.waited, second.waited, sleeps) == (True, True, [10, 10])


def test_a_burst_of_changes_is_read_through_before_looking_again(watching, monkeypatch):
    watch_with, _sleeps, _listed = watching
    monitor = Monitor(["a\n", "b\n", "c\n", "d\n"])
    settling = iter([True, True, False])
    monkeypatch.setattr(ask_program.select, "select",
                        lambda *_args: ([monitor] if next(settling, False) else [], [], []))
    looks = []
    monkeypatch.setattr(net, "networks", lambda: looks.append(1) or [])
    watch_with(monitor)
    assert len(looks) == LOOKS_WITH_A_BURST


def test_networkmanager_going_away_during_a_burst_stops_the_settling_instead_of_spinning(watching, monkeypatch):
    watch_with, sleeps, _listed = watching
    monitor, asked = Monitor(["a\n"]), []

    def closed_pipe_is_always_readable(*_args):
        asked.append(1)
        if len(asked) > 1:
            raise StopWatchingError
        return [monitor], [], []
    monkeypatch.setattr(ask_program.select, "select", closed_pipe_is_always_readable)
    programs = watch_with(monitor)
    assert (programs.cut_short, len(asked), monitor.waited, sleeps) == (False, 1, True, [10])


def test_the_watcher_stops_with_a_message_when_nmcli_cannot_start(watching, capsys):
    watch_with, sleeps, _listed = watching
    programs = watch_with()
    assert not programs.cut_short
    assert capsys.readouterr().err == "nmcli couldn't start, so new networks aren't asked about: no nmcli\n"
    assert sleeps == []


def test_a_network_that_is_gone_or_already_answered_is_not_asked_about(monkeypatch):
    monkeypatch.setattr(net, "networks", lambda: [network("Home", zone="evenkeel-home")])
    assert ask_program.ask("uuid-Home") == 0
    assert ask_program.ask(UUID) == 0


@pytest.mark.parametrize(("argv", "expected"), [(["--watch"], "watch"), ([UUID], f"ask {UUID}")])
def test_the_watch_option_and_a_uuid_start_the_right_thing(monkeypatch, argv, expected):
    seen = []
    monkeypatch.setattr(ask_program, "watch", lambda: seen.append("watch"))
    monkeypatch.setattr(ask_program, "ask", lambda uuid: seen.append(f"ask {uuid}") or 7)
    code = ask_program.main(["prog", *argv])
    assert seen == [expected]
    assert code == (0 if expected == "watch" else 7)


@pytest.mark.parametrize("argv", [[], ["--other"], ["short"], [UUID, "extra"]])
def test_anything_else_prints_the_usage_and_exits_with_2(capsys, argv):
    assert ask_program.main(["prog", *argv]) == USAGE_EXIT
    assert "evenkeel-os-network-ask --watch" in capsys.readouterr().err


class Window:
    """The question window as built: what was made, and how to press Save."""

    def __init__(self, monkeypatch, saved):
        self.toolkit = toolkit = install_toolkit(monkeypatch)
        self.windows, self.checks, self.buttons, self.labels, self.rows, self.apps = [], [], [], [], [], []
        toolkit.Adw.ApplicationWindow = recording(toolkit.Adw.ApplicationWindow, self.windows)
        toolkit.Adw.ActionRow = recording(toolkit.Adw.ActionRow, self.rows)
        toolkit.Adw.Application = recording(toolkit.Adw.Application, self.apps)
        toolkit.Gtk.CheckButton = recording(Check, self.checks)
        toolkit.Gtk.Button = recording(toolkit.Gtk.Button, self.buttons)
        toolkit.Gtk.Label = recording(toolkit.Gtk.Label, self.labels)
        monkeypatch.setattr(net, "networks", lambda: [ASKED])
        self.saved = saved
        monkeypatch.setattr(net, "set_place", lambda found, zone: saved.append((found, zone)) or self.result)
        self.result = "now"
        self.exit = ask_program.ask(UUID)

    def open(self):
        (_name, build, _args), = self.apps[0].handlers
        build(self.apps[0])
        return self

    def pick(self, zone):
        for check, (found, _title) in zip(self.checks, self.zones(), strict=True):
            check.kwargs["active"] = found == zone

    def zones(self):
        return list(zip(net.ABOUT, [row.kwargs["title"] for row in self.rows], strict=True))

    def press_save(self):
        (_name, on_save, _args), = self.buttons[0].handlers
        on_save(self.buttons[0])

    def error(self):
        return next(label for label in self.labels if label.kwargs.get("css_classes") == ["error"])


@pytest.fixture
def window(monkeypatch):
    return Window(monkeypatch, []).open()


def test_the_question_names_the_network_and_runs_one_window_per_network(window):
    assert window.apps[0].told("run") == [([],)]
    assert window.apps[0].kwargs["flags"] is window.toolkit.Gio.ApplicationFlags.NON_UNIQUE
    assert window.windows[0].kwargs["title"] == "Network safety"
    assert "Where is Cafe?" in [label.kwargs.get("label") for label in window.labels]


def test_the_choices_are_home_work_and_public_place_with_public_place_picked(window):
    assert [row.kwargs["title"] for row in window.rows] == ["Home", "Work", "Public place"]
    assert [check.get_active() for check in window.checks] == [False, False, True]


@pytest.mark.parametrize("zone", list(net.ABOUT))
def test_save_stores_the_picked_place_and_closes_the_window(window, zone):
    window.pick(zone)
    window.press_save()
    assert window.saved == [(ASKED, zone)]
    assert window.windows[0].told("close") == [()]
    assert window.error().told("set_visible") == []


def test_a_place_that_did_not_save_shows_an_error_and_keeps_the_window_open(window):
    window.result = ""
    window.press_save()
    assert window.windows[0].told("close") == []
    assert window.error().told("set_label") == [("That didn't save. Try again in Wheelhouse, Network safety.",)]
    assert window.error().told("set_visible") == [(True,)]
