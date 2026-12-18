#!/usr/bin/python3 -I
"""Build step: prints the plural form a translation picks for each number from 0 to 999, from its Plural-Forms rule."""
import gettext
import re
import sys
from pathlib import Path

RULE = re.compile(r'plural=([^;\\"]*)')
NUMBERS = range(1000)
ARGUMENTS = 2       # the program and the file


def forms(text):
    """The form picked for each number, or "none"; the header's quoted lines are read as one."""
    rule = RULE.search(text.replace('"\n"', ""))
    if not rule:
        return "none"
    pick = gettext.c2py(rule.group(1))
    return " ".join(str(pick(n)) for n in NUMBERS)


def main(arguments):
    if len(arguments) != ARGUMENTS:
        return "usage: plural-forms.py <file.po>"
    print(forms(Path(arguments[1]).read_text(encoding="utf-8")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
