import ast

import evenkeel_os_ui
import pytest
from shell_stand_ins import BUILD_FILES

tools = evenkeel_os_ui.load_program("/usr/bin/evenkeel-os-tools", "tools")
CHECKS = sorted(BUILD_FILES.glob("check-*.py"))


def read_from_tools(tree):
    """The names a build check reads or replaces in the tools script it loaded with load_program(..., "tools")."""
    loaded = {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
              and getattr(n.value.func, "id", "") == "load_program" and n.value.args[1:]
              and getattr(n.value.args[1], "value", None) == "tools" for t in n.targets if isinstance(t, ast.Name)}
    return {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and getattr(n.value, "id", None) in loaded}


@pytest.mark.parametrize("check", CHECKS, ids=lambda p: p.name)
def test_every_name_a_build_check_reads_or_replaces_in_the_tools_script_is_there(check):
    assert {name for name in read_from_tools(ast.parse(check.read_text())) if not hasattr(tools, name)} == set()


def test_the_build_checks_that_load_the_tools_script_are_found():
    readers = {p.name for p in CHECKS if read_from_tools(ast.parse(p.read_text()))}
    assert {"check-restart-question.py", "check-panel.py"} <= readers
