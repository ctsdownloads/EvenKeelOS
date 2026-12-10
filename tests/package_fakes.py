"""Stand-ins the package tests share: what the person sees and answers, replaced functions, and where files go."""
from fake_screen import Screen
from evenkeel_os_packages import after_restart, common, windows

FAILED_EXIT = 1
SCREEN_FUNCTIONS = ("say", "ask", "notify", "offer_restart", "pick_from_list", "launch")


def watch(monkeypatch, *modules):
    """A Screen that stands in for the person in each of these modules."""
    screen = Screen()
    for module in modules:
        for name in SCREEN_FUNCTIONS:
            if hasattr(module, name):
                monkeypatch.setattr(module, name, getattr(screen, name))
    return screen


def stub(monkeypatch, module, **replacements):
    """Replace functions in a module; a value that is not a function is given back by every call."""
    for name, value in replacements.items():
        function = value if callable(value) else lambda *_args, _given=value, **_kwargs: _given
        monkeypatch.setattr(module, name, function)


def move_files(monkeypatch, tmp_path):
    """Send the app list, the pending list, the cache and the logs into tmp_path."""
    (tmp_path / "cache").mkdir(exist_ok=True)
    monkeypatch.setattr(common, "STATE", tmp_path / "apps.json")
    monkeypatch.setattr(common, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(common, "LOG", tmp_path / "cache" / "last.log")
    monkeypatch.setattr(windows, "BUSY", tmp_path / "cache" / ".busy")
    monkeypatch.setattr(after_restart, "PENDING", tmp_path / "pending.json")
    monkeypatch.setattr(common, "SOURCED", set())


class Runs:
    """windows' step runners and failed, noted; run_results gives each run's result, else the run works."""

    def __init__(self):
        self.runs, self.failures, self.run_results, self.press_offer = [], [], [], False

    def run_steps(self, text, steps):
        self.runs.append((text, steps))
        return self.run_results.pop(0) if self.run_results else True

    def run_steps_or_stop(self, text, steps):
        self.runs.append((text, steps))
        return self.run_results.pop(0) if self.run_results else windows.DONE

    def failed(self, what, offer=None, reason=""):
        self.failures.append((what, offer and offer[0], reason))
        return offer[1]() if offer and self.press_offer else FAILED_EXIT

    def failed_names(self):
        return [what for what, _button, _reason in self.failures]


class Pkg:
    """A package as the readers give it: only what the install code looks at."""

    def __init__(self, kind="rpm", name="foo", evr="0:1", path=None):
        self.kind, self.name, self.evr, self.path, self.arch = kind, name, evr, path, "x86_64"
        self.nevra = f"{name}-{evr}.{self.arch}"


def recorder(calls, name, codes=None):
    """A function that notes each call as (name, args, kwargs) in calls and answers codes[name]."""
    def call(*args, **kwargs):
        calls.append((name, args, kwargs))
        return (codes or {}).get(name)
    return call
