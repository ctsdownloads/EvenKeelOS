"""Which plural form a translation picks for each number, read from its Plural-Forms rule."""
import importlib.util
import runpy
import sys

import pytest
from shell_stand_ins import BUILD_FILES

PROGRAM = BUILD_FILES / "plural-forms.py"
HEADER = 'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'


@pytest.fixture
def plurals():
    spec = importlib.util.spec_from_file_location("plural_forms", PROGRAM)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_each_number_gets_the_form_the_rule_picks(plurals):
    said = plurals.forms(HEADER + '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n').split()
    assert len(said) == len(plurals.NUMBERS)
    assert said[:3] == ["1", "0", "1"]


def test_a_rule_split_over_the_headers_quoted_lines_is_read_whole(plurals):
    rule = "(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2)"
    whole = f'"Plural-Forms: nplurals=3; plural={rule};\\n"\n'
    split = whole.replace("&& n%10<=4", '&& "\n"n%10<=4')
    assert plurals.forms(HEADER + split) == plurals.forms(HEADER + whole)
    assert plurals.forms(HEADER + whole).split()[:6] == ["2", "0", "1", "1", "1", "2"]


def test_a_file_with_no_rule_says_none(plurals):
    assert plurals.forms(HEADER) == "none"


def test_the_program_prints_the_forms_of_the_file_it_is_given(plurals, tmp_path, capsys):
    po = tmp_path / "de.po"
    po.write_text(HEADER + '"Plural-Forms: nplurals=1; plural=0;\\n"\n', encoding="utf-8")
    assert plurals.main(["plural-forms.py", str(po)]) == 0
    assert capsys.readouterr().out == " ".join("0" for _ in plurals.NUMBERS) + "\n"


def test_anything_else_gives_the_usage(plurals):
    assert plurals.main(["plural-forms.py"]) == "usage: plural-forms.py <file.po>"


def test_it_runs_as_a_program(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["plural-forms.py"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(PROGRAM), run_name="__main__")
    assert stopped.value.code == "usage: plural-forms.py <file.po>"
