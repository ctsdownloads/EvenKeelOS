import importlib.util
import runpy
import sys

import evenkeel_os_health as health
import pytest
from evenkeel_os_packages import artcraft
from shell_stand_ins import BUILD_FILES

PROGRAM = BUILD_FILES / "build-values.py"


@pytest.fixture
def values(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))      # it adds the module folder: put it back afterwards
    spec = importlib.util.spec_from_file_location("build_values", PROGRAM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("name", "said"), [("artcraft-fingerprint", [artcraft.FINGERPRINT]),
                                            ("test-services", list(health.TEST_SERVICES)),
                                            ("update-worked", ["Updates Completed Successfully"]),
                                            ("updaters", ["uupd", "uupd-manual", "evenkeel-os-app-updates"])])
def test_each_value_comes_from_the_module_one_a_line(values, capsys, name, said):
    assert values.main(["build-values.py", name]) == 0
    assert capsys.readouterr().out.splitlines() == said


def test_the_fingerprint_readers_value_is_how_many_the_trial_check_knows(values, capsys, monkeypatch):
    monkeypatch.setattr(health, "fprint_ids", lambda: {"27c6:609c", "06cb:00bd"})
    assert values.main(["build-values.py", "fingerprint-readers"]) == 0
    assert capsys.readouterr().out == "2\n"


@pytest.mark.parametrize("arguments", [["build-values.py"], ["build-values.py", "everything"]])
def test_anything_else_gives_the_usage(values, arguments):
    assert values.main(arguments) == ("usage: build-values.py artcraft-fingerprint | test-services | "
                                      "fingerprint-readers | update-worked | updaters")


def test_it_runs_as_a_program(monkeypatch, capsys):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", [str(PROGRAM), "artcraft-fingerprint"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    assert stopped.value.code == 0
    assert capsys.readouterr().out == f"{artcraft.FINGERPRINT}\n"
