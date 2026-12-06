import os
import shutil
import subprocess
from pathlib import Path

import pytest

REAL = (subprocess.run, subprocess.Popen)  # taken before any test: conftest replaces both while a test runs
SCRIPT = Path(__file__).resolve().parent.parent / "build_files" / "check-pr-title.sh"
LOCAL = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}  # as on a computer, even on GitHub
REFUSED = 1


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repository with the real title check and a What is new list holding two titles; git and bash really run."""
    monkeypatch.setattr(subprocess, "run", REAL[0])
    monkeypatch.setattr(subprocess, "Popen", REAL[1])
    (tmp_path / "po").mkdir()
    (tmp_path / "po" / "whats-new.txt").write_text("Bigger start button\nKeep gettext in the image\n")
    shutil.copy(SCRIPT, tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def check_title(repo, *args, env=None):
    """Runs the title check in the repository, as on a computer unless env says otherwise."""
    return subprocess.run(["bash", "check-pr-title.sh", *args], cwd=repo, capture_output=True, text=True, check=False,
                          env=env or LOCAL)


def commit(repo, title, author="ctsdownloads"):
    """Commits everything with this title and author."""
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", f"user.name={author}", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                    "commit", "-qm", title], cwd=repo, check=True)


@pytest.mark.parametrize("title", ["Build: add design checks", "README: fix a link", "Update locked versions",
                                   "Bigger start button"])
def test_titles_shown_translated_or_hidden_pass(repo, title):
    done = check_title(repo, title)
    assert done.returncode == 0
    assert done.stdout == ""


@pytest.mark.parametrize("title", ["Add design checks", "Buildings get bigger", "Bigger start button (#110)",
                                   "bigger start button", "Bigger start"])
def test_titles_missing_from_the_list_fail(repo, title):
    done = check_title(repo, title)
    assert done.returncode == REFUSED
    assert done.stdout.startswith("ERROR: add this PR's title to po/whats-new.txt")


def test_a_missing_title_is_refused(repo):
    done = check_title(repo)
    assert done.returncode == REFUSED
    assert "usage: check-pr-title.sh TITLE" in done.stderr


@pytest.mark.parametrize("title", ["Bigger start button", "Bigger start button (#110)", "Build: split files (#112)",
                                   "Update locked versions (#86)"])
def test_a_commit_title_passes_with_or_without_its_merge_number(repo, title):
    commit(repo, title)
    assert check_title(repo, "--commit").returncode == 0


@pytest.mark.parametrize("title", ["Add design checks", "Bigger start button (#5) (#120)"])
def test_a_commit_title_missing_from_the_list_fails(repo, title):
    commit(repo, title)
    done = check_title(repo, "--commit")
    assert done.returncode == REFUSED
    assert done.stdout.startswith("ERROR: add this PR's title to po/whats-new.txt")


@pytest.mark.parametrize("bot", ["dependabot[bot]", "github-actions[bot]"])
def test_bots_commits_are_skipped(repo, bot):
    commit(repo, "Bump sigstore/cosign-installer from 4.1.3 to 4.1.4 (#83)", author=bot)
    assert check_title(repo, "--commit").returncode == 0


def test_on_github_the_commit_check_leaves_it_to_the_translation_check(repo):
    commit(repo, "Add design checks")
    assert check_title(repo, "--commit", env={**LOCAL, "GITHUB_ACTIONS": "true"}).returncode == 0
