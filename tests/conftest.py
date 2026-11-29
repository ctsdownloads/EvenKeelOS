"""Tests load the repository's own files: programs the code expects in /usr come from build_files instead."""
import sys
from pathlib import Path

BUILD_FILES = Path(__file__).resolve().parent.parent / "build_files"
sys.path.insert(0, str(BUILD_FILES))

import evenkeel_os_ui  # noqa: E402  # after the path above

installed_program = evenkeel_os_ui.load_program


def repo_program(path, name):
    found = [p for p in BUILD_FILES.rglob(Path(path).name) if not {"windows-data", "__pycache__"} & set(p.parts)]
    if len(found) != 1:
        raise FileNotFoundError(f"{path}: {len(found)} copies in build_files, not one")
    return installed_program(found[0], name)


evenkeel_os_ui.load_program = repo_program
