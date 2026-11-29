#!/usr/bin/python3
"""Fails when a pull request changes a line of Python that no test runs; prints file:line for each one."""
import ast
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import coverage

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def changed_lines(base):
    """{file: changed line numbers}; a renamed file counts only the lines that changed."""
    lines, path = {}, None
    for row in git("diff", "-U0", "-M", f"{base}...HEAD").splitlines():
        if row.startswith("+++ "):
            path = row[len("+++ b/"):] if row != "+++ /dev/null" else None
        elif path and (m := HUNK.match(row)):
            start = int(m[1])
            lines.setdefault(path, set()).update(range(start, start + int(m[2] if m[2] is not None else 1)))
    return lines


def no_tests(ref):
    """The files that can't be run by a test, as main has them: a pull request can't add its own."""
    return set(tomllib.loads(git("show", f"{ref}:pyproject.toml"))["tool"]["house-rules"].get("no-tests", []))


def statement_starts(path):
    """{line: the first line of the statement it's in}; coverage reports only first lines."""
    starts = {}
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"), path)):
        if isinstance(node, ast.stmt):
            body_start = min((s.lineno for f in ("body", "orelse", "finalbody", "handlers")
                              for s in getattr(node, f, []) if isinstance(s, (ast.stmt, ast.excepthandler))),
                             default=node.end_lineno + 1)
            for line in range(node.lineno, min(node.end_lineno, body_start - 1) + 1):
                starts[line] = max(starts.get(line, 0), node.lineno)
    return starts


def main(base):
    python = set(subprocess.run([sys.executable, "build_files/check-rules.py", "--list", "python"],
                                capture_output=True, text=True, check=True).stdout.split())
    exempt = no_tests(base)
    found = [("pyproject.toml", 1, f"no-tests lists {p}, which isn't a Python file here")
             for p in sorted(no_tests("HEAD") - python)]
    measured = coverage.Coverage()
    measured.load()
    for path, lines in sorted(changed_lines(base).items()):
        if path not in python or path in exempt or path.startswith("tests/") \
                or Path(path).name.startswith(("check-", "check_")):
            continue
        missing, starts = set(measured.analysis2(path)[3]), statement_starts(path)
        found += [(path, line, "changed line that no test runs") for line in sorted(lines)
                  if starts.get(line, line) in missing]
    for path, line, why in found:
        print(f"{path}:{line}: {why}")
    print(f"{len(found)} problems" if found else "Every changed line is run by a test.")
    return 1 if found else 0


sys.exit(main(sys.argv[1]))
