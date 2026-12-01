import subprocess

import pytest

import evenkeel_os_ui as ui


class Opened(list):
    """The windows opened, and the exit code each one gives."""

    code = 0


@pytest.fixture
def window(monkeypatch):
    opened = Opened()
    monkeypatch.setattr(ui, "GUI", True)
    monkeypatch.setattr(ui, "zenity", lambda *args, title=None: opened.append((args, title)) or
                        subprocess.CompletedProcess(args, opened.code, "", ""))
    return opened


@pytest.mark.parametrize(("code", "answer"), [(0, "ok"), (1, None)])
def test_a_default_no_question_puts_enter_on_no(window, code, answer):
    window.code = code
    assert ui.ask_default_no("Add it?", "Yes", "No", title="w") == answer
    assert window == [(("--question", "--no-markup", "--default-cancel", "--text=Add it?", "--ok-label=Yes",
                        "--cancel-label=No"), "w")]


def test_without_a_screen_it_is_the_usual_question(monkeypatch):
    monkeypatch.setattr(ui, "GUI", False)
    monkeypatch.setattr(ui, "ask", lambda *args, **kwargs: (args, kwargs))
    assert ui.ask_default_no("Add it?", "Yes", "No", "w") == (("Add it?", "Yes", "No"), {"title": "w"})
