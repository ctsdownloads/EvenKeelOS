"""The installing, done and error screens of the installer."""
import datetime
import json
import types
import urllib.parse

import pytest
from installer_fakes import titles

DISK = {"path": "/dev/nvme0n1", "model": "Samsung", "size": "1 TB", "encrypted": False, "identity": "a|b|1"}
STICK = {"path": "/dev/sdb1", "name": "BLUE", "size": "16 GB"}
LOG = "/tmp/evenkeel-os-install.log"
STOPPED = "The installer stopped unexpectedly."
NOW = datetime.datetime(2027, 3, 5, 14, 30)
SAVED_AS = "evenkeel-os-install-log-20270305-1430.txt"
LINE_SIZE = 10
KEPT_AFTER_THREE_QUARTER_CUTS = 1477  # 3500 -> 2625 -> 1969 -> 1477, each cut keeping three quarters


class FixedNow(datetime.datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


@pytest.fixture
def installing(make):
    return make("InstallingScreen", disk=DISK)


def test_the_install_starts_at_nothing_done(installing):
    assert installing.status() == "0% done. Getting ready..."
    assert installing.bar.told("set_fraction") == [(0,)]
    assert (installing.back, installing.next_label, installing.intro) == (False, None, "This takes a while.")


def test_progress_moves_the_bar_and_says_the_step_and_the_window_shows_it(installing):
    installing.win.current = installing
    installing.progress(0.456, "Copying files")
    assert installing.status() == "46% done. Copying files..."
    assert installing.bar.told("set_fraction")[-1] == (0.456,)
    assert installing.win.updates == 1


def test_progress_on_a_screen_that_is_not_showing_does_not_update_the_window(installing):
    installing.progress(0.5, "Copying files")
    assert installing.win.updates == 0


def test_a_step_that_cannot_be_measured_pulses_the_bar_until_the_next_progress(installing, installer):
    pulses = []
    installing.bar.pulse = lambda: pulses.append("pulse")
    installing.pulse("Updating the boot loader")
    installing.pulse("Updating the boot loader")
    assert installing.status() == "Updating the boot loader. This is the longest step..."
    (tick, args), = installer.scheduled
    assert (args, tick(), pulses) == ((120,), True, ["pulse"])
    installing.progress(0.9, "Finishing")
    assert installer.scheduled[-1] == ("removed", 1)
    assert installing.pulsing is None


ENGINE_ASKED = ["pkexec", "/usr/libexec/evenkeel-os-install-engine"]


def test_the_install_sends_the_choices_to_the_engine_as_root_and_reads_its_reply(installing, installer):
    c = installing.c
    c.hostname, c.username, c.full_name, c.user_password = "ada-pc", "ada", "Ada Lovelace", "pw"
    c.experience, c.layouts, c.clock_24, c.manual_time = "windows", ["de", "fr"], True, NOW
    c.root_enabled, c.root_password, c.disk_password = False, "rootpw", "diskpw"
    installing.start()
    child, = installer.launcher.children
    flags = installer.toolkit.Gio.SubprocessFlags
    assert (child.argv, child.flags) == (ENGINE_ASKED, flags.STDIN_PIPE | flags.STDOUT_PIPE)
    assert json.loads(child.stdin.written[0]) == {
        "disk": "/dev/nvme0n1", "disk_identity": "a|b|1", "encrypt": True, "disk_password": "diskpw",
        "locale": "en_US.UTF-8", "layouts": ["de", "fr"], "boot_layout": "de", "timezone": None,
        "time_automatic": True, "manual_time": "2027-03-05T14:30:00", "time_servers": [], "clock_24": True,
        "hostname": "ada-pc", "root_password": None, "full_name": "Ada Lovelace", "username": "ada",
        "admin": True, "user_password": "pw", "layout": "current", "experience": "windows"}
    assert child.stdin.closed is True


def test_the_root_password_is_sent_only_when_root_is_enabled(installing, installer):
    installing.c.root_enabled, installing.c.root_password = True, "rootpw"
    installing.c.boot_layout = "fr"
    installing.start()
    sent = json.loads(installer.launcher.children[0].stdin.written[0])
    assert (sent["root_password"], sent["boot_layout"]) == ("rootpw", "fr")


def test_an_engine_that_cannot_start_ends_the_install_with_the_reason(installing, installer):
    installer.launcher.refuse = "no polkit agent"
    installing.start()
    assert installing.win.calls == [("install_failed", "The installer could not start: no polkit agent", LOG,
                                     "The installer could not start: no polkit agent")]


def feed(installing, installer, *lines):
    installer.launcher.lines = list(lines)
    installing.start()
    return installer.launcher.children[0].stdout


def test_each_report_from_the_engine_updates_the_screen_and_the_next_one_is_awaited(installing, installer):
    out = feed(installing, installer, '{"progress": 0.25, "step": "Partitioning"}',
               '{"pulse": true, "step": "Installing"}')
    out.deliver()
    assert installing.status() == "25% done. Partitioning..."
    out.deliver()
    assert installing.status() == "Installing. This is the longest step..."
    assert out.waiting is not None


def test_a_line_that_is_not_a_report_is_skipped(installing, installer):
    out = feed(installing, installer, "not json", '{"unknown": 1}')
    out.deliver()
    out.deliver()
    assert (installing.win.calls, out.waiting is not None) == ([], True)


def test_an_error_from_the_engine_ends_the_install_with_its_text_log_and_english_text(installing, installer):
    out = feed(installing, installer, '{"error": "Fehler", "log": "/tmp/x.log", "error_en": "Failed"}')
    out.deliver()
    assert installing.win.calls == [("install_failed", "Fehler", "/tmp/x.log", "Failed")]
    assert out.waiting is None


def test_an_error_without_english_text_passes_none(installing, installer):
    feed(installing, installer, '{"error": "Failed", "log": "/tmp/x.log"}').deliver()
    assert installing.win.calls == [("install_failed", "Failed", "/tmp/x.log", None)]


def test_an_error_stops_the_pulsing_bar(installing, installer):
    installing.pulse("Installing")
    feed(installing, installer, '{"error": "Failed", "log": "/tmp/x.log"}').deliver()
    assert installing.pulsing is None


def test_done_from_the_engine_ends_the_install_well_and_reading_stops(installing, installer):
    out = feed(installing, installer, '{"done": true}')
    out.deliver()
    assert (installing.win.calls, out.waiting) == ([("install_done",)], None)


def test_an_engine_that_ends_without_saying_how_is_an_error(installing, installer):
    installing.pulse("Installing")
    out = feed(installing, installer)
    out.deliver()
    assert installing.win.calls == [("install_failed", STOPPED, LOG, STOPPED)]
    assert (installing.pulsing, out.waiting) == (None, None)


@pytest.fixture
def done(make):
    return make("DoneScreen", disk=DISK)


@pytest.fixture
def sticks(installer, monkeypatch):
    """The USB sticks plugged in (found), the saves asked for, and the answer to them; the time read is NOW."""
    state = types.SimpleNamespace(found=[STICK], saves=[], problem="")
    monkeypatch.setattr(installer.finish_screens, "datetime", types.SimpleNamespace(datetime=FixedNow))
    monkeypatch.setattr(installer.data, "sticks", lambda: state.found)
    monkeypatch.setattr(installer.data, "save_to_stick",
                        lambda path, source, name: state.saves.append((path, source, name)) or state.problem)
    return state


def test_the_done_screen_offers_restart_and_save_the_log(done):
    assert [name for name, _action in done.actions()] == ["Restart", "Save the log"]
    assert (done.next_label, done.main, done.back) == (None, "Restart", False)
    assert done.intro.startswith("Click Restart to start EvenKeelOS.")


def test_the_restart_button_restarts(done):
    done.actions()[0][1]()
    assert done.win.calls == [("restart",)]


def test_no_stick_plugged_in_says_so_and_stays_on_the_list(done, sticks):
    sticks.found = []
    done.find_sticks()
    assert (done.status(), done.stage, done.back, titles(done)) == (
        "No USB stick found. Plug one in, then try again.", "sticks", True, [])
    assert "Plug in a second USB stick" in done.intro


def test_the_sticks_found_are_listed_by_name_and_size_with_their_device(done, sticks):
    done.find_sticks()
    assert done.items() == [("BLUE, 16 GB", "/dev/sdb1", False)]
    assert (done.status(), done.list.told("set_visible")[-1]) == ("", (True,))


def test_picking_a_stick_saves_the_log_there_under_a_name_with_the_date_and_time(done, sticks):
    done.find_sticks()
    done.pick(0)
    assert sticks.saves == [("/dev/sdb1", LOG, SAVED_AS)]
    assert done.status() == f"Saved on BLUE as {SAVED_AS}. You can take the stick out now."
    assert (done.stage, done.list.told("set_visible")[-1]) == ("main", (False,))


def test_a_log_that_could_not_be_saved_says_why_and_stays_on_the_sticks(done, sticks):
    sticks.problem = "The file could not be written: No space left on device."
    done.find_sticks()
    done.pick(0)
    assert done.status() == "Not saved: The file could not be written: No space left on device."
    assert done.stage == "sticks"


def test_back_from_the_sticks_returns_to_the_main_screen_and_showing_it_again_clears_the_message(done, sticks):
    done.find_sticks()
    assert done.go_back() is True
    assert (done.stage, done.go_back()) == ("main", False)
    done.saved = "old"
    done.stage = "sticks"
    done.enter()
    assert (done.stage, done.saved) == ("main", "")


def test_the_error_screens_stick_list_tells_to_plug_one_in_and_click_it(stopped, sticks):
    stopped.find_sticks()
    assert stopped.intro.startswith("Plug in a USB stick, then click it to save the log on it.")


@pytest.fixture
def log_file(tmp_path):
    """The installer's log, with two lines in it."""
    path = tmp_path / "install.log"
    path.write_text("first\nsecond\n")
    return path


@pytest.fixture
def stopped(make, log_file):
    screen = make("ErrorScreen", disk=DISK)
    screen.failed("Fehler beim Kopieren", str(log_file), "Copying failed")
    return screen


def query(url):
    head, _mark, rest = url.partition("?")
    return head, {key: value[0] for key, value in urllib.parse.parse_qs(rest).items()}


def test_the_error_screen_shows_what_went_wrong(stopped):
    assert stopped.what.told("set_text") == [("Fehler beim Kopieren",)]
    assert stopped.title == "The install stopped"
    assert "Nothing more was changed on the disk." in stopped.intro


def test_the_error_screen_offers_the_four_ways_out(stopped):
    assert [name for name, _action in stopped.actions()] == ["Save the log", "Show a QR code", "Report on GitHub",
                                                             "Restart"]
    stopped.actions()[3][1]()
    assert stopped.win.calls == [("restart",)]


def test_the_error_screens_log_can_be_saved_to_a_stick(stopped, sticks):
    stopped.actions()[0][1]()
    assert [name for name, _action in stopped.actions()] == ["Refresh"]
    stopped.pick(0)
    assert sticks.saves == [("/dev/sdb1", LOG, SAVED_AS)]


def test_the_report_link_uses_the_english_text_and_the_end_of_the_log(stopped):
    head, found = query(stopped.issue_url())
    assert head == "https://github.com/ctsdownloads/EvenKeelOS/issues/new"
    assert found["title"] == "Install stopped: Copying failed"
    assert found["body"] == ("The installer stopped with:\n\n    Copying failed\n\n"
                             "The end of the installer's log:\n\n```\nfirst\nsecond\n```")


def test_a_problem_with_no_english_text_is_reported_as_it_is(make, tmp_path):
    screen = make("ErrorScreen", disk=DISK)
    screen.failed("It broke", str(tmp_path / "missing.log"))
    assert query(screen.issue_url())[1]["title"] == "Install stopped: It broke"


def test_a_log_that_cannot_be_read_is_left_out_of_the_report(make, tmp_path):
    screen = make("ErrorScreen", disk=DISK)
    screen.failed("It broke", str(tmp_path / "missing.log"))
    assert query(screen.issue_url())[1]["body"].endswith("```\n```")


def test_the_title_is_cut_to_what_github_accepts(make, tmp_path):
    screen = make("ErrorScreen", disk=DISK)
    screen.failed("x" * 400, str(tmp_path / "missing.log"))
    assert query(screen.issue_url())[1]["title"] == ("Install stopped: " + "x" * 400)[:256]


def test_a_long_log_is_cut_from_the_start_so_its_end_is_kept(stopped, log_file):
    log_file.write_text("".join(f"line {n}\n" for n in range(3000)))
    body = query(stopped.issue_url())[1]["body"]
    assert len(body) <= stopped.BODY_MAX
    assert body.endswith("line 2999\n```")
    assert "line 0\n" not in body


def test_the_report_keeps_as_many_whole_lines_as_fit_in_the_limit(stopped, log_file):
    log_file.write_text("".join(f"line{n:05d}\n" for n in range(3000)))
    body = query(stopped.issue_url())[1]["body"]
    assert stopped.BODY_MAX - LINE_SIZE < len(body) <= stopped.BODY_MAX


def test_a_link_for_a_qr_code_is_cut_until_it_is_short_enough(stopped, log_file):
    log_file.write_text("".join(f"line {n}\n" for n in range(3000)))
    url = stopped.issue_url(stopped.QR_URL_MAX)
    assert len(url) <= stopped.QR_URL_MAX
    assert query(url)[1]["body"].endswith("line 2999\n```")


def test_one_line_longer_than_the_whole_report_keeps_only_its_end(stopped, log_file):
    log_file.write_text("a" * 20000 + "END")
    body = query(stopped.issue_url())[1]["body"]
    assert len(body) <= stopped.BODY_MAX
    assert body.endswith("aaaEND```")


def test_a_single_long_line_is_cut_down_until_the_code_link_fits(stopped, log_file):
    log_file.write_text("a" * 20000 + "END")
    url = stopped.issue_url(stopped.QR_URL_MAX)
    assert len(url) <= stopped.QR_URL_MAX
    kept = query(url)[1]["body"].partition("```\n")[2]
    assert kept == "a" * (KEPT_AFTER_THREE_QUARTER_CUTS - 3) + "END```"


def test_a_line_just_over_the_limit_is_cut_to_its_last_half_limit(stopped, log_file):
    log_file.write_text("a" * (stopped.BODY_MAX + 500) + "END")
    kept = query(stopped.issue_url())[1]["body"].partition("```\n")[2]
    assert kept == "a" * (stopped.BODY_MAX // 2 - 3) + "END```"


def test_a_code_link_too_long_even_for_its_header_drops_the_log_altogether(stopped, log_file):
    log_file.write_text("a" * 20000)
    stopped.problem_en = "p" * 3000
    url = stopped.issue_url(stopped.QR_URL_MAX)
    assert query(url)[1]["body"].endswith("```\n```")


def test_the_report_button_opens_the_link_from_the_window(stopped, installer):
    stopped.report()
    (url, where), = installer.browser.opened
    assert (url, where) == (stopped.issue_url(), (stopped.win, None, None, None))


def test_the_qr_code_is_made_from_the_short_link_and_shown(stopped, commands):
    commands.answer("qrencode", stdout=b"PNGDATA")
    stopped.show_code()
    assert commands.ran == [["qrencode", "-t", "PNG", "-l", "L", "-s", "8", "-m", "4", "-o", "-",
                             stopped.issue_url(stopped.QR_URL_MAX)]]
    assert stopped.code.told("set_paintable") == [(("texture", ("bytes", b"PNGDATA")),)]
    assert (stopped.stage, stopped.back, stopped.actions(), stopped.code.told("set_visible")[-1]) == (
        "code", True, [], (True,))
    assert "Point your phone's camera at the code." in stopped.intro


def test_when_the_qr_code_cannot_be_made_it_says_to_save_the_log_instead(stopped, commands):
    commands.answer("qrencode", returncode=1)
    stopped.show_code()
    assert (stopped.status(), stopped.stage, stopped.code.told("set_paintable")) == (
        "The QR code could not be made. Save the log to a stick instead.", "main", [])


def test_back_from_the_qr_code_returns_to_the_choices(stopped, commands):
    commands.answer("qrencode", stdout=b"PNG")
    stopped.show_code()
    assert stopped.go_back() is True
    assert (stopped.stage, stopped.code.told("set_visible")[-1]) == ("main", (False,))


def test_a_qr_code_made_after_a_failure_clears_the_message(stopped, commands):
    commands.answer("qrencode", returncode=1)
    stopped.show_code()
    commands.answers.clear()
    commands.answer("qrencode", stdout=b"PNG")
    stopped.show_code()
    assert stopped.status() == ""
