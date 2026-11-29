import shutil
import subprocess
from pathlib import Path

import pytest

REAL = (subprocess.run, subprocess.Popen)  # taken before any test: conftest replaces both while a test runs
SCRIPT = Path(__file__).resolve().parent.parent / "build_files" / "run-code-checks.sh"
REFUSED = 1


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repository holding a copy of the checker and one other file, all committed; git and bash really run."""
    monkeypatch.setattr(subprocess, "run", REAL[0])
    monkeypatch.setattr(subprocess, "Popen", REAL[1])
    (tmp_path / "build_files").mkdir()
    shutil.copy(SCRIPT, tmp_path / "build_files")
    (tmp_path / "notes.py").write_text("x = 1\n")
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-qm", "start"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    return tmp_path


@pytest.mark.parametrize("change", ["new.py", "notes.py"])
def test_the_checks_refuse_to_run_until_everything_is_committed(repo, change):
    (repo / change).write_text("x = 2\n")
    done = subprocess.run(["bash", "build_files/run-code-checks.sh"], cwd=repo, capture_output=True, text=True,
                          check=False)
    assert done.returncode == REFUSED
    assert done.stdout.startswith("Commit every change first, so every check sees it. Not committed:\n")
    assert change in done.stdout
    assert not (repo / "code-checks-report.txt").exists()
