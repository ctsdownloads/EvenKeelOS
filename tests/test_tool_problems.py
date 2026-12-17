from pathlib import Path

import evenkeel_os_ui
import pytest
from tool_fakes import common_tool, everywhere, problems_tool

NAME = "problem-details-2026-12-16-0900.txt"


@pytest.mark.parametrize(("found", "folder"), [(Path.home(), Path.home() / "Documents"),
                                               (Path("/home/someone/Dokumente"), Path("/home/someone/Dokumente"))])
def test_the_file_goes_in_the_documents_folder_by_its_name_in_the_persons_language(monkeypatch, found, folder):
    monkeypatch.setattr(evenkeel_os_ui, "user_folder", lambda kind: found if kind == "DOCUMENTS" else None)
    assert problems_tool.documents() == folder


@pytest.mark.parametrize(("text", "kept"), [("a\nb\nc", "(... 1 earlier lines left out ...)\nb\nc"), ("a", "a")])
def test_only_the_last_lines_are_kept_with_a_note_of_how_many_were_left_out(text, kept):
    assert problems_tool.tail(text, 2) == kept


@pytest.fixture
def details(monkeypatch, tmp_path, commands):
    """No desktop, a fixed time, fpaste missing, every other command answering, and two logs (one unreadable)."""
    everywhere(monkeypatch, "GUI", False)
    monkeypatch.setattr(problems_tool, "documents", lambda: tmp_path / "Documents")
    monkeypatch.setattr(common_tool, "CACHE", tmp_path / "cache")
    (tmp_path / "cache" / "unreadable.log").mkdir(parents=True)
    (tmp_path / "cache" / "tools.log").write_text("a job ran\n")
    monkeypatch.setattr(problems_tool.time, "strftime",
                        lambda pattern, *_t: "2026-12-16-0900" if "%H%M" in pattern else "2026-12-16 09:00")
    monkeypatch.setattr(problems_tool.shutil, "which", lambda name: None if name == "fpaste" else f"/usr/bin/{name}")
    commands.answer("rpm-ostree", stdout="version 45\n")
    commands.answer("journalctl", stdout="\n".join(f"line {n}" for n in range(1600)))
    commands.answer("flatpak", stdout="")
    commands.answer("podman", stderr="no boxes\n")
    launched = []
    monkeypatch.setattr(evenkeel_os_ui, "launch", launched.append)
    return tmp_path / "Documents" / NAME, launched


def test_problem_details_can_be_declined_and_then_nothing_is_saved(details, screen):
    saved, _launched = details
    screen.answers = ["cancel"]
    assert problems_tool.problem_details() == 1
    assert screen.asked[0][0].startswith(f"This saves the computer's recent error messages, its system version and "
                                         f"the list of your apps to one file, {NAME}, in your Documents folder.")
    assert not saved.exists()


def test_problem_details_saves_one_file_with_each_part_and_can_show_it(details, screen, capsys):
    saved, launched = details
    screen.answers = ["ok", "ok"]
    assert problems_tool.problem_details() == 0
    text = saved.read_text()
    assert text.startswith("Problem details from EvenKeelOS, 2026-12-16 09:00\n\n===== System version =====\n"
                           "version 45\n\n===== Computer =====\n(not available)\n")
    assert "===== Warnings and errors since this start =====\n(... 100 earlier lines left out ...)\nline 100\n" in text
    assert "===== Flatpak apps =====\n(nothing)\n" in text
    assert "===== App boxes =====\nno boxes\n" in text
    assert "===== tools.log =====\na job ran\n" in text
    assert "===== unreadable.log =====\n(couldn't be read: Is a directory)\n" in text
    assert capsys.readouterr().out == "Collecting the problem details.\n"
    assert screen.asked[1][1:3] == ("Show the file", "Close")
    assert launched == [["nautilus", "--select", str(saved)]]


def test_without_files_the_folder_opens_and_close_opens_nothing(details, screen, monkeypatch):
    saved, launched = details
    monkeypatch.setattr(problems_tool.shutil, "which", lambda name: None)
    screen.answers = ["ok", "ok", "ok", "cancel"]
    assert problems_tool.problem_details() == 0
    assert problems_tool.problem_details() == 0
    assert launched == [["xdg-open", str(saved.parent)]]


def test_a_file_that_cannot_be_saved_says_so(details, screen, tmp_path):
    (tmp_path / "Documents").write_text("a file, not a folder")
    screen.answers = ["ok"]
    assert problems_tool.problem_details() == 1
    assert screen.said == [("warning", f"Couldn't save the file in {tmp_path / 'Documents'}. Check that there's free "
                            "disk space and try again.", "Save problem details")]
