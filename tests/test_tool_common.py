
import evenkeel_os_ui
import pytest
from tool_fakes import common_tool, everywhere

JOB_EXIT = 3
CANNOT_START = 127      # what a shell gives for a command that isn't there


@pytest.mark.parametrize(("rc", "typed", "got"), [(0, "secret\n", "secret"), (0, "\n", None), (1, "", None)])
def test_the_password_box_has_the_usual_width_and_gives_what_was_typed(monkeypatch, commands, rc, typed, got):
    everywhere(monkeypatch, "GUI", True)
    commands.answer(evenkeel_os_ui.DIALOGS, returncode=rc, stdout=typed)
    assert common_tool.password("Your disk password:") == got
    ui = evenkeel_os_ui
    assert commands.ran[-1] == [ui.DIALOGS, f"--title={ui.TITLE}", f"--width={ui.DIALOG_WIDTH}", "--password",
                                "--text=Your disk password:"]


@pytest.mark.parametrize(("typed", "got"), [("secret", "secret"), ("", None), (EOFError(), None)])
def test_without_a_desktop_the_password_is_typed_in_the_terminal(monkeypatch, typed, got):
    everywhere(monkeypatch, "GUI", False)

    def typed_in(prompt):
        assert prompt == "Your disk password: "
        if isinstance(typed, Exception):
            raise typed
        return typed
    monkeypatch.setattr(common_tool.getpass, "getpass", typed_in)
    assert common_tool.password("Your disk password:") == got


def test_without_a_desktop_the_progress_is_printed(monkeypatch, capsys):
    everywhere(monkeypatch, "GUI", False)
    assert common_tool.busy("Working.") is None
    assert capsys.readouterr().out == "Working.\n"


def test_on_the_desktop_the_progress_shows_in_a_window(monkeypatch):
    everywhere(monkeypatch, "GUI", True)
    monkeypatch.setattr(evenkeel_os_ui, "progress", lambda text, title=None: ("window", text, title))
    assert common_tool.busy("Working.", "A tool") == ("window", "Working.", "A tool")


@pytest.fixture
def log(monkeypatch, tmp_path):
    """No desktop; the jobs' log in its own folder here."""
    everywhere(monkeypatch, "GUI", False)
    monkeypatch.setattr(common_tool, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(common_tool, "LOG", tmp_path / "cache" / "tools.log")
    return tmp_path / "cache" / "tools.log"


def test_a_job_is_logged_with_its_command_and_gives_its_exit_code(log, commands, capsys):
    commands.answer("false", returncode=JOB_EXIT)
    assert common_tool.run_with_progress("Doing it.", ["false", "now"]) == JOB_EXIT
    assert "Doing it.\n$ false now\n" in log.read_text()
    assert capsys.readouterr().out == "Doing it.\n"


def test_a_job_that_cannot_start_is_127_with_the_reason_in_the_log(log, commands):
    commands.answer("missing", error=FileNotFoundError(2, "No such file or directory"))
    assert common_tool.run_with_progress("Doing it.", ["missing"]) == CANNOT_START
    assert log.read_text().endswith("$ missing\n[Errno 2] No such file or directory\n")


@pytest.mark.parametrize(("rc", "start"), [(1, "It didn't work, and nothing was changed. Try again later.\n\nThe "
                                               "details are in "),
                                           (126, "The administrator password wasn't given, so nothing was changed.")])
def test_disk_unlock_that_fails_another_way_says_why(screen, rc, start):
    assert common_tool.done_disk(rc, "Done.", "A tool") == 1
    [(kind, text, title)] = screen.said
    assert (kind, title) == ("warning", "A tool")
    assert text.startswith(start)
