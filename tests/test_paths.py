import os
import re

import evenkeel_os_paths as paths
import pytest
from shell_stand_ins import BUILD_FILES

NAMED = {name: path for name, path in vars(paths).items() if name.isupper()}
REPO = BUILD_FILES.parent


@pytest.mark.parametrize("path", NAMED.values())
def test_the_image_build_installs_each_named_program_at_that_path(path):
    build = (BUILD_FILES / "build.sh").read_text()
    assert re.search(rf"^install -Dm755 \S+ {re.escape(path)}$", build, re.M)


@pytest.mark.parametrize("path", NAMED.values())
def test_every_copy_of_a_named_program_still_left_in_a_script_points_at_the_same_installed_place(path):
    folders = ("build_files", "iso", "boot_test", "system_files", ".github")
    files = [f for folder in folders for f in (REPO / folder).rglob("*")
             if f.is_file() and not {"__pycache__", "node_modules"} & set(f.parts)]
    copy = re.compile(rf"/(?:usr|etc|var|run|opt)/[\w./-]*/{re.escape(os.path.basename(path))}(?![\w.-])")
    found = {c for f in files for c in copy.findall(f.read_text(errors="replace"))}
    assert found == {path}
