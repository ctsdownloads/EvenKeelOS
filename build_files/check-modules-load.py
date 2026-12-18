#!/usr/bin/python3 -I
"""Build check: EvenKeelOS's modules load in the image: the shared ones, Install Package File's or Wheelhouse's jobs."""
import importlib
import pkgutil
import sys
from pathlib import Path

LIB = "/usr/lib/evenkeel-os"
SHARED = ("evenkeel_os_ui", "evenkeel_os_health", "evenkeel_os_trial", "evenkeel_os_bootspace", "evenkeel_os_paths")
ARGUMENTS = 2      # the program and the kind
WHAT = {"shared": "The shared modules", "packages": "Install Package File's parts", "jobs": "Wheelhouse's jobs"}


def modules(kind, lib):
    """The module names of one kind, as the image has them."""
    if kind == "shared":
        return list(SHARED)
    if kind == "packages":
        parts = importlib.import_module("evenkeel_os_packages")
        return [f"evenkeel_os_packages.{m.name}" for m in pkgutil.iter_modules(parts.__path__)]
    return sorted(p.stem for p in Path(lib).glob("evenkeel_os_tool_*.py"))


def main(arguments, lib=LIB):
    if len(arguments) != ARGUMENTS or arguments[1] not in WHAT:
        return f"usage: check-modules-load.py {' | '.join(WHAT)}"
    kind = arguments[1]
    sys.path.insert(0, lib)
    names = modules(kind, lib)
    if not names:
        return f"ERROR: none of {WHAT[kind]} is in {lib}"
    for name in names:
        importlib.import_module(name)
    print(f"{WHAT[kind]}: all {len(names)} load")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
