"""Runs a repository shell program inside a tmp folder: its paths point into the folder, its commands are stand-ins."""
import subprocess
from pathlib import Path

REAL, REAL_POPEN = subprocess.run, subprocess.Popen  # taken before any test: conftest replaces both
BUILD_FILES = Path(__file__).resolve().parent.parent / "build_files"


def image_build():
    """The image build's whole text: build.sh, then its steps (build-steps/) in the order it runs them."""
    steps = sorted((BUILD_FILES / "build-steps").glob("*.sh"))
    return "".join(p.read_text(encoding="utf-8") for p in [BUILD_FILES / "build.sh", *steps])


class Sandbox:
    """A tmp folder with a bin folder of stand-in commands that note every call in one log; real commands run."""

    def __init__(self, root):
        self.root = root
        self.bin = root / "bin"
        self.bin.mkdir()
        self.log = root / "calls"

    def stand_in(self, name, body=""):
        """Puts a command on the path that notes its name and arguments, then runs body."""
        program = self.bin / name
        program.write_text(f'#!/usr/bin/bash\necho "{name} $*" >> "{self.log}"\n{body}\n')
        program.chmod(0o755)
        return program

    def calls(self):
        """Every stand-in call so far, as 'name arguments' lines."""
        return self.log.read_text().splitlines() if self.log.exists() else []

    def program(self, source, swaps):
        """A copy of the program with each path in swaps pointed elsewhere; a path the program lacks is an error."""
        text = Path(source).read_text()
        for old, new in swaps.items():
            assert old in text, f"{source} no longer contains {old}"
            text = text.replace(old, str(new))
        copy = self.root / f"copy-{Path(source).name}"
        copy.write_text(text)
        copy.chmod(0o755)
        return copy

    def environment(self, path=None, **env):
        """The environment programs run in: the path given, or the stand-ins and the basic tools, and HOME here."""
        return {"PATH": path or f"{self.bin}:/usr/bin:/bin", "HOME": str(self.root), "LANG": "C", "TZ": "UTC", **env}

    def execute(self, program, *args, shell="bash", path=None, **env):
        """Runs the program in that environment; gives the finished process."""
        return REAL([shell, str(program), *args], env=self.environment(path, **env), capture_output=True, text=True,
                    check=False)
