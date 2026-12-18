import importlib.util
import runpy
import sys

import pytest
from shell_stand_ins import BUILD_FILES

CHECK = BUILD_FILES / "check-modules-load.py"
spec = importlib.util.spec_from_file_location("check_modules_load", CHECK)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def path_put_back(monkeypatch):
    """The check adds the module folder to the search path: undo that after the test."""
    monkeypatch.setattr(sys, "path", list(sys.path))


@pytest.mark.parametrize(("kind", "first"), [("shared", "evenkeel_os_ui"), ("packages", "evenkeel_os_packages."),
                                             ("jobs", "evenkeel_os_tool_common")])
def test_each_kind_names_the_modules_the_image_has(kind, first):
    assert check.modules(kind, str(BUILD_FILES))[0].startswith(first)


@pytest.mark.parametrize(("kind", "said"), [("shared", "The shared modules: all 4 load\n"),
                                            ("jobs", "Wheelhouse's jobs: all 8 load\n")])
def test_each_kind_loads_and_says_how_many(monkeypatch, capsys, kind, said):
    path_put_back(monkeypatch)
    assert check.main(["check-modules-load.py", kind], str(BUILD_FILES)) == 0
    assert capsys.readouterr().out == said


def test_install_package_files_parts_all_load(monkeypatch, capsys):
    path_put_back(monkeypatch)
    assert check.main(["check-modules-load.py", "packages"], str(BUILD_FILES)) == 0
    assert capsys.readouterr().out.startswith("Install Package File's parts: all ")


def test_no_modules_of_a_kind_stops_the_build(monkeypatch, tmp_path):
    path_put_back(monkeypatch)
    assert check.main(["check-modules-load.py", "jobs"], str(tmp_path)) == (
        f"ERROR: none of Wheelhouse's jobs is in {tmp_path}")


def test_a_module_that_does_not_load_stops_the_build(monkeypatch, tmp_path):
    path_put_back(monkeypatch)
    (tmp_path / "evenkeel_os_tool_broken.py").write_text("import evenkeel_os_no_such_module\n")
    with pytest.raises(ModuleNotFoundError):
        check.main(["check-modules-load.py", "jobs"], str(tmp_path))


@pytest.mark.parametrize("arguments", [["check-modules-load.py"], ["check-modules-load.py", "everything"]])
def test_anything_else_gives_the_usage(arguments):
    assert check.main(arguments) == "usage: check-modules-load.py shared | packages | jobs"


def test_it_runs_as_a_program(monkeypatch, capsys):
    path_put_back(monkeypatch)
    monkeypatch.setattr(sys, "argv", [str(CHECK), "shared"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(CHECK), run_name="__main__")
    assert stopped.value.code == 0
    assert capsys.readouterr().out == "The shared modules: all 4 load\n"
