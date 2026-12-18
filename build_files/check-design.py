#!/usr/bin/python3 -I
"""The design checks: fails on any design problem that isn't on the known list, and on any list entry now fixed."""
import argparse
import ast
import collections
import glob
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
import tomllib
from pathlib import Path

import yaml

KNOWN = ".github/code-checks/known-design-problems.txt"
ALLOWED = ".github/code-checks/allowed-on-purpose.txt"     # problems kept on purpose, each with the reason why
WHY = " | why: "
DIALOG = "build_files/evenkeel-os-dialog"
DIALOG_SETS = ("KINDS", "FLAGS", "VALUES")
JSCPD = "jscpd"
EXTENSIONS = {"python": ".py", "shell": ".sh", "js": ".js"}
# Where each build takes its files from: build.sh and its steps /ctx/ from build_files, the live USB /src/ from iso/src.
BUILD_SCRIPTS = {"build_files/build.sh": ("/ctx/", "build_files/"), "iso/src/build.sh": ("/src/", "iso/src/"),
                 **{str(p): ("/ctx/", "build_files/") for p in sorted(Path("build_files/build-steps").glob("*.sh"))}}
GETTEXT = {"_", "N_"}
SECRET = re.compile(r"\bsecrets\b(?!\.GITHUB_TOKEN\b)")         # any key but GitHub's own token for the run
LOCKED = "release"          # the GitHub environment only main's builds may open (Settings, Environments)
SAFE_ENVIRONMENTS = {LOCKED, "pull-request"}                    # the other one holds no keys
LOOKUPS = {"get", "pop", "setdefault"}
SYSTEM_PATH = re.compile(r"(?<![\w/.$-])/(?:usr|etc|var|run)/[\w.@-]+(?:/[\w.@-]+)*")
PYTHON_CALL = re.compile(r"(?:\bpython[\d.]*|\$\{?\w*PY\w*\}?)\b[^#\n]*?(?:\s-c\s|<<-?\s*['\"]?(\w+))")
COMMENT = re.compile(r"(?:#|//).*")
JS_COMMENT = re.compile(r"//.*|/\*[\s\S]*?\*/")
QUOTE_JOIN = re.compile(r"""["']\s*[+\\]?\s*["']""")   # two quoted pieces meeting: side by side, +, or \ newline
CAT_TEXT = re.compile(r"(?:\$\(|`)\s*cat\s+<<-?\s*['\"]?(\w+)\b")
OPTION_NAMES = {"options", "opts", "flags", "modes"}     # names a set of on/off options goes by
SHORT_TEXT_LINES = 5        # longer text for another shell (like iso/verify-image.sh's checks) is a real here-document
SHELL_TEXT = re.compile(r"\bgettext \"([^\"$]+)\"")
DIALOG_NAMES = re.compile(r"\bzenity\b|\bDIALOGS\b")
OPTION = re.compile(r"(?<![\w-])--([a-z][a-z-]*)")
SHELL_DIALOG = re.compile(r"(?<![\w$-])dialog --")         # evenkeel-os-dialog-lib.sh's window, in a shell tool
SIZED = {"big-file", "big-class", "python-in-shell"}          # the last field is a size: it may only go down
MOVABLE = {"flag-argument", "text-key", "repeated-text", "switched-off-warning",
           "dialog-option"}                                    # the same problem in another file is the same problem
CHECKS_THEMSELVES = ("build_files/check-design.py", "build_files/check-rules.py", "build_files/check-tests.py",
                     "build_files/run-code-checks.sh", ".github/workflows/rules.yml", ".github/code-checks/",
                     "pyproject.toml", ".shellcheckrc")


def listed(kind, rules):
    out = subprocess.run([sys.executable, "-I", rules, "--list", kind], capture_output=True, text=True,
                         check=True).stdout
    return [p for p in out.split("\n") if p]


def limits(text):
    return tomllib.loads(text)["tool"]["design-limits"]


def code_lines(text):
    return sum(1 for line in text.split("\n") if line.strip() and not line.lstrip().startswith("#"))


def environments(job):
    """Every environment a job can open: a plain name, or each name its expression picks (after && or ||)."""
    value = job.get("environment", "")
    text = value.get("name", "") if isinstance(value, dict) else str(value)
    return set(re.findall(r"(?:&&|\|\|)\s*'([^']+)'", text)) if "${{" in text else {text}


def unlocked_keys(paths):
    """A workflow reading a key outside the locked environment: a pull request's build could read it too."""
    for path in paths:
        flow = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if SECRET.search(json.dumps(flow.get("env", {}), default=str)):
            yield "key-outside-release", path, "env: for every job"
        for name, job in (flow.get("jobs") or {}).items():
            local_call = str(job.get("uses", "")).startswith("./")     # its own file is checked as well
            uses_key = SECRET.search(json.dumps(job, default=str)) or job.get("secrets") == "inherit"
            if uses_key and not local_call and not (LOCKED in environments(job) <= SAFE_ENVIRONMENTS):
                yield "key-outside-release", path, name


def big_files(paths, limit):
    for path in paths:
        if (n := code_lines(Path(path).read_text(encoding="utf-8"))) > limit:
            yield "big-file", path, "lines of code", n


def big_classes(path, tree, limit):
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef):
            methods = sum(isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) for m in n.body)
            size = n.end_lineno - n.lineno + 1
            if size > limit["class-lines"] or methods > limit["class-methods"]:
                yield "big-class", path, n.name, size


def functions(tree):
    return [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def is_text(node):
    return isinstance(node, ast.Call) and getattr(node.func, "id", "") in GETTEXT


def lookup_key(node):
    """What a lookup uses as its key: x[key], x.get(key), x.pop(key) or x.setdefault(key, ...)."""
    if isinstance(node, ast.Subscript):
        return node.slice
    if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in LOOKUPS and node.args:
        return node.args[0]
    return None


def text_names(scope):
    """Names set to screen text in this function or file, like label = _("...")."""
    return {t.id for s in ast.walk(scope) if isinstance(s, ast.Assign) and is_text(s.value)
            for t in s.targets if isinstance(t, ast.Name)}


def keyed_params(tree):
    """{function name: positions of the arguments it uses as a lookup key}, for this file's own functions."""
    found = {}
    for fn in functions(tree):
        names = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
        keys = {getattr(lookup_key(s), "id", None) for s in ast.walk(fn)}
        if spots := [i for i, name in enumerate(names) if name in keys]:
            found[fn.name] = spots
    return found


def text_keys(path, tree):
    keyed, names = keyed_params(tree), text_names(tree)

    def text(node):
        return is_text(node) or isinstance(node, ast.Name) and node.id in names

    for n in ast.walk(tree):
        if text(lookup_key(n)):
            yield "text-key", path, ast.unparse(n.value if isinstance(n, ast.Subscript) else n.func)
        if isinstance(n, ast.Call):
            name = getattr(n.func, "attr", getattr(n.func, "id", ""))
            if any(i < len(n.args) and text(n.args[i]) for i in keyed.get(name, ())):
                yield "text-key", path, name


def yes_no_args(fn):
    """Arguments that are only yes or no: a True/False default, or marked bool."""
    a = fn.args
    plain = a.posonlyargs + a.args
    given = dict(zip([p.arg for p in plain[len(plain) - len(a.defaults):]], a.defaults, strict=True))
    given |= {p.arg: d for p, d in zip(a.kwonlyargs, a.kw_defaults, strict=True) if d is not None}
    by_default = {name for name, d in given.items() if isinstance(d, ast.Constant) and isinstance(d.value, bool)}
    return by_default | {p.arg for p in plain + a.kwonlyargs if getattr(p.annotation, "id", "") == "bool"}


def is_option(node):
    """A fixed option's name, like NO_CANCEL or ui.NO_CANCEL."""
    name = getattr(node, "attr", getattr(node, "id", ""))
    return name.isupper()


def asked_only_what_is_in(fn):
    """Options handed over only to be asked whether a fixed option is in them: a yes/no switch in disguise."""
    a = fn.args
    names = {p.arg for p in [*a.posonlyargs, *a.args, *a.kwonlyargs] if p.arg in OPTION_NAMES}
    names |= {p.arg for p in (a.vararg, a.kwarg) if p}
    uses = collections.defaultdict(set)
    for n in ast.walk(fn):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in names:
            uses[n.id].add(id(n))
    asked = {id(c.comparators[0]) for c in ast.walk(fn) if isinstance(c, ast.Compare) and len(c.ops) == 1
             and isinstance(c.ops[0], (ast.In, ast.NotIn)) and isinstance(c.comparators[0], ast.Name)
             and is_option(c.left)}
    return {name for name, found in uses.items() if found <= asked}


def flag_params(path, tree):
    """A yes/no argument that switches what a function does: two functions, each with one job, instead."""
    for fn in functions(tree):
        tests = {n.id for s in ast.walk(fn) if isinstance(s, (ast.If, ast.IfExp, ast.While))
                 for n in ast.walk(s.test) if isinstance(n, ast.Name)}
        for name in sorted(yes_no_args(fn) & tests | asked_only_what_is_in(fn)):
            yield "flag-argument", path, f"{fn.name}({name})"


def python_problems(paths, limit):
    for path in paths:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"), path)
        yield from big_classes(path, tree, limit)
        yield from text_keys(path, tree)
        yield from flag_params(path, tree)


def python_lines(text):
    """Lines of Python written inside a shell script: a -c one-liner counts one, a here-document all of its lines."""
    count, end = 0, None
    for line in text.split("\n"):
        if end is not None:
            end = None if line.strip() == end else end
            count += end is not None
        elif m := PYTHON_CALL.search(line):
            count, end = count + 1, m.group(1)
    return count


def shell_problems(paths):
    for path in paths:
        if n := python_lines(Path(path).read_text(encoding="utf-8")):
            yield "python-in-shell", path, "lines of Python", n


def comments(path, text):
    """The comments in a file: Python's comment tokens (text in strings is none), JavaScript's // and /* */."""
    if path.endswith(".js"):
        return [line for m in JS_COMMENT.finditer(text) for line in m.group(0).split("\n")]
    if not is_python(path, text):
        return [m.group(0) for m in COMMENT.finditer(text)]
    return [t.string for t in tokenize.generate_tokens(io.StringIO(text).readline) if t.type == tokenize.COMMENT]


def suppressions(paths, rules):
    """Each switched-off warning, by file and the warnings it switches off; one comment may hold several."""
    marker = re.compile("(?:" + "|".join(map(re.escape, rules["markers"])) + r")[:= ]*[\w,\- ]*")
    for path in paths:
        for comment in comments(path, Path(path).read_text(encoding="utf-8")):
            for m in marker.finditer(comment):
                if m.group(0).strip() not in rules["allowed"]:
                    yield "switched-off-warning", path, m.group(0).strip()


def pieced_markers(paths, rules):
    """A switched-off warning's marker put together from pieces, so the comment scan above never sees it."""
    for path in paths:
        text = Path(path).read_text(encoding="utf-8")
        joined = QUOTE_JOIN.sub("", text)
        for marker in rules["markers"]:
            if joined.count(marker) > text.count(marker):
                yield "pieced-warning-off", path, marker


def short_shell_text(lines, end):
    """Whether a here-document ends within SHORT_TEXT_LINES lines that aren't blank and has a $ in it, as code does."""
    filled, dollar = 0, False
    for line in lines:
        if line.strip() == end:
            return dollar
        filled += bool(line.strip())
        dollar = dollar or "$" in line
        if filled > SHORT_TEXT_LINES:
            return False
    return False


def hidden_shell_text(paths):
    """A few lines read back through $(cat <<EOF): ShellCheck skips them, where a quoted string would be checked."""
    for path in paths:
        lines = Path(path).read_text(encoding="utf-8").split("\n")
        for i, line in enumerate(lines):
            if (m := CAT_TEXT.search(line)) and short_shell_text(lines[i + 1:], m.group(1)):
                yield "hidden-from-shellcheck", path, "$(cat <<EOF)"


def repeated_paths(paths, min_files):
    """System paths written out in several programs: say them once, in a shared file."""
    where = collections.defaultdict(set)
    for path in paths:
        text = Path(path).read_text(encoding="utf-8")
        for found in SYSTEM_PATH.findall(text.split("\n", 1)[1] if text.startswith("#!") else text):
            where[found].add(path)      # the #! line names the interpreter, not a path the program uses
    for found, files in sorted(where.items()):
        if len(files) >= min_files:
            yield "repeated-path", found, "in several programs"


def is_python(path, text):
    return path.endswith(".py") or text.startswith("#!/usr/bin/python3")


def screen_texts(path, text):
    """The sentences people read: _("...") in Python, gettext "..." in shell."""
    if not is_python(path, text):
        yield from SHELL_TEXT.findall(text)
        return
    for n in ast.walk(ast.parse(text, path)):
        if is_text(n) and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            yield n.args[0].value


def repeated_texts(paths, min_words):
    """The same sentence people read, written in two programs: they drift apart, so keep one and share it."""
    where = collections.defaultdict(set)
    for path in paths:
        for text in screen_texts(path, Path(path).read_text(encoding="utf-8")):
            if len(text.split()) >= min_words:
                where[text].add(path)
    for text, files in sorted(where.items()):
        if len(files) > 1:
            yield "repeated-text", text[:60], "in several programs"


def is_program(path):
    p = Path(path)
    return p.suffix == ".py" or p.is_file() and p.read_bytes()[:2] == b"#!"


def installed(script, prefix, folder):
    """Each program or module a build script installs, as its file in this repository."""
    joined = Path(script).read_text(encoding="utf-8").replace("\\\n", " ")
    for line in (r for r in joined.split("\n") if r.lstrip().startswith("install ")):
        for src in re.findall(re.escape(prefix) + r"([\w./*-]+)", line):
            yield from (p for p in sorted(glob.glob(folder + src)) if is_program(p) and Path(p).name != "__init__.py")


def names_in_tests(tests):
    """What the tests name in their code, not their comments: what they import, and the words in their strings."""
    named = set()
    for t in tests:
        for n in ast.walk(ast.parse(Path(t).read_text(encoding="utf-8"), t)):
            if isinstance(n, ast.Import):
                named |= {a.name for a in n.names}
            elif isinstance(n, ast.ImportFrom):
                named |= {f"{n.module}.{a.name}" for a in n.names}
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                named |= {w.removesuffix(".py") for w in re.findall(r"[\w.-]+", n.value)}
    return named


def test_name(path):
    """How a test names a program: its file name; a module, its import name (with its package, if it's in one)."""
    p = Path(path)
    if p.suffix != ".py":
        return p.name
    return f"{p.parent.name}.{p.stem}" if (p.parent / "__init__.py").exists() else p.stem


def untested_programs(build_scripts, tests):
    """Every program and module an image build installs is named in the code of at least one test."""
    named = names_in_tests(tests)
    for script in build_scripts:
        prefix, folder = BUILD_SCRIPTS[script]
        for path in installed(script, prefix, folder):
            if test_name(path) not in named:
                yield "untested-program", path, "no test names it"


def dialog_options():
    """Every option the dialog inside Wheelhouse knows, read from its three option lists."""
    known = {"column"}
    for s in ast.parse(Path(DIALOG).read_text(encoding="utf-8")).body:
        if isinstance(s, ast.Assign) and any(getattr(t, "id", "") in DIALOG_SETS for t in s.targets):
            known |= set(ast.literal_eval(s.value))
    return known


def dialog_calls(path, text):
    """The --options a file hands to the dialog program, in Python calls or shell lines that run it."""
    if is_python(path, text):
        for n in ast.walk(ast.parse(text, path)):
            if isinstance(n, ast.Call) and DIALOG_NAMES.search(ast.unparse(n)):
                yield from OPTION.findall(" ".join(ast.unparse(a) for a in n.args))
    else:
        for line in text.split("\n"):
            if SHELL_DIALOG.search(line):
                yield from OPTION.findall(line)


def unsupported_dialog_options(paths):
    known = dialog_options()
    for path in paths:
        for option in sorted(set(dialog_calls(path, Path(path).read_text(encoding="utf-8"))) - known):
            yield "dialog-option", path, f"--{option}"


def copies(by_kind, min_tokens):
    """Copied code in any language: every file copied under one extension per kind, then jscpd."""
    with tempfile.TemporaryDirectory() as work:
        names = {}
        for kind, paths in by_kind.items():
            for path in paths:
                copy = Path(work, path + ("" if path.endswith(EXTENSIONS[kind]) else EXTENSIONS[kind]))
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(Path(path).read_bytes())
                names[str(copy.relative_to(work))] = path
        subprocess.run([JSCPD, work, "--min-tokens", str(min_tokens), "--reporters", "json", "--output", work,
                        "--silent"], capture_output=True, check=True)
        report = json.loads(Path(work, "jscpd-report.json").read_text(encoding="utf-8"))
    for clone in report["duplicates"]:
        pair = sorted(names[os.path.relpath(clone[side]["name"], work) if os.path.isabs(clone[side]["name"])
                            else clone[side]["name"]] for side in ("firstFile", "secondFile"))
        yield "copied-code", pair[0], pair[1]


def problems(limit, rules):
    by_kind = {kind: listed(kind, rules) for kind in EXTENSIONS}
    tests = [p for p in by_kind["python"] if p.startswith("tests/")]
    code = {kind: [p for p in paths if not p.startswith("tests/")] for kind, paths in by_kind.items()}
    python, shell = code["python"], code["shell"]
    programs = [p for p in python + shell if not Path(p).name.startswith("check-")]
    yield from big_files(python, limit["python-file-lines"])
    yield from big_files(shell, limit["shell-file-lines"])
    yield from python_problems(python, limit)
    yield from shell_problems(shell)
    yield from suppressions(python + shell + code["js"] + tests, limit["switched-off"])
    yield from pieced_markers(python + shell + code["js"] + tests, limit["switched-off"])
    yield from hidden_shell_text(shell)
    yield from repeated_paths([p for p in programs if p not in BUILD_SCRIPTS], limit["repeated-path-files"])
    yield from repeated_texts(programs, limit["repeated-text-words"])
    yield from untested_programs(list(BUILD_SCRIPTS), tests)
    yield from unsupported_dialog_options(programs)
    yield from copies(code, limit["copied-tokens"])
    yield from unlocked_keys(sorted(glob.glob(".github/workflows/*.y*ml")))


def key(problem):
    return " | ".join(map(str, problem))


def tally(lines):
    """{entry: its size, or how many times it's there}; a sized entry's last field is its size."""
    found = collections.Counter()
    for line in (r for r in lines if r):
        fields = line.split(" | ")
        if fields[0] in SIZED:
            found[" | ".join(fields[:-1])] = int(fields[-1])
        else:
            found[line] += 1
    return found


def allowed_entries(lines):
    """{entry: how many times it's allowed}, and the lines that give no reason why."""
    entries, unexplained = collections.Counter(), []
    for line in (r for r in lines if r and not r.startswith("#")):
        entry, _, why = line.partition(WHY)
        if why.strip():
            entries[entry] += 1
        else:
            unexplained.append(line)
    return entries, unexplained


def allowed_at(ref):
    """The allowed list as a commit has it; None when that commit has no list yet."""
    shown = subprocess.run(["git", "show", f"{ref}:{ALLOWED}"], capture_output=True, text=True, check=False)
    return allowed_entries(shown.stdout.splitlines())[0] if shown.returncode == 0 else None


def known_at(ref):
    """The known list as a commit has it; None when that commit has no list yet."""
    shown = subprocess.run(["git", "show", f"{ref}:{KNOWN}"], capture_output=True, text=True, check=False)
    return tally(shown.stdout.splitlines()) if shown.returncode == 0 else None


def git_lines(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.splitlines()


def renames(base):
    """{old path: new path} for files a pull request renamed."""
    rows = (r.split("\t") for r in git_lines("diff", "--name-status", "-M", base, "HEAD"))
    return {f[1]: f[2] for f in rows if f[0].startswith("R")}


def identity(entry, moved):
    """An entry as the same problem, wherever it is: a moved problem keeps its name, a renamed file its entries."""
    fields = entry.split(" | ")
    if fields[0] in MOVABLE:
        return " | ".join([fields[0], *fields[2:]])
    return " | ".join(moved.get(f, f) for f in fields)


def by_identity(counts, moved):
    total = collections.Counter()
    for entry, n in counts.items():
        total[identity(entry, moved)] += n
    return total


def loosened(old, now):
    """Limits raised, warnings allowed or markers dropped since old: each one weakens the checks."""
    for name, value in now.items():
        before = old.get(name, value)
        if isinstance(value, dict):
            yield from (f"{name}.{n}" for n in loosened(before, value))
            continue
        dropped = name == "markers" and set(before) - set(value)
        added = name == "allowed" and set(value) - set(before)
        if dropped or added or isinstance(value, int) and value > before:
            yield name


def ruff_settings(text):
    ruff = tomllib.loads(text)["tool"]["ruff"]
    lint = ruff.get("lint", {})
    ignored = lint.get("per-file-ignores", {})
    return {"line-length": ruff.get("line-length", 0),
            "max-complexity": lint.get("mccabe", {}).get("max-complexity", 0),
            "ignore": set(lint.get("ignore", [])), "select": set(lint.get("select", [])),
            "per-file-ignores": {f"{k}:{c}" for k, v in ignored.items() for c in v}}


def similar_lines(text):
    return tomllib.loads(text)["tool"]["pylint"]["similarities"]["min-similarity-lines"]


def loosened_settings(old, now):
    """The other checkers' own settings, loosened: a number raised, a rule ignored, or a selected group dropped."""
    a, b = ruff_settings(old), ruff_settings(now)
    yield from (f"ruff {k}" for k in ("line-length", "max-complexity") if b[k] > a[k])
    yield from (f"ruff ignores {r}" for r in sorted(b["ignore"] - a["ignore"]))
    yield from (f"ruff no longer selects {r}" for r in sorted(a["select"] - b["select"]))
    yield from (f"ruff per-file-ignores {r}" for r in sorted(b["per-file-ignores"] - a["per-file-ignores"]))
    if similar_lines(now) > similar_lines(old):
        yield "pylint min-similarity-lines"


def added_lines(base, path):
    return [r[1:] for r in git_lines("diff", base, "HEAD", "--", path) if r.startswith("+") and not r.startswith("+++")]


def loosened_files(base):
    """Warnings switched off in ShellCheck's or ESLint's own settings."""
    if any(r.strip().startswith("disable") for r in added_lines(base, ".shellcheckrc")):
        yield "a ShellCheck warning switched off in .shellcheckrc"
    if any(re.search(r"[\"'](?:off|warn)[\"']", r) for r in added_lines(base, ".github/code-checks/eslint.config.js")):
        yield "an ESLint rule switched off or down"


def weakened(base):
    """Every way a pull request loosened the checks since base."""
    old = "\n".join(git_lines("show", f"{base}:pyproject.toml"))
    now = Path("pyproject.toml").read_text(encoding="utf-8")
    if "design-limits" in tomllib.loads(old)["tool"]:
        yield from loosened(limits(old), limits(now))
    yield from loosened_settings(old, now)
    yield from loosened_files(base)


def sized(entry):
    return entry.split(" | ")[0] in SIZED


def without(problems, allowed):
    """The problems left once the allowed ones are taken out; an allowed sized entry goes whatever its size."""
    left = collections.Counter(problems)
    for entry, times in allowed.items():
        left[entry] = 0 if sized(entry) else left[entry] - times
    return +left


def verdict(found, known, base, allowed=None):
    """Each reason to fail, in plain words; a problem allowed on purpose is neither new nor fixed."""
    allowed = allowed or collections.Counter()
    yield from (f"allowed on purpose but no longer found, so remove it from {ALLOWED}: {k}"
                for k in sorted(allowed) if found[k] < allowed[k])
    if base is not None and (allowed_before := allowed_at(base)) is not None:
        moved = renames(base)
        was, now = by_identity(allowed_before, moved), by_identity(allowed, moved)    # a renamed file keeps its entries
        yield from (f"{ALLOWED} may only shrink; added: {k}" for k in sorted(now) if now[k] > was[k])
    found, known = without(found, allowed), without(known, allowed)
    more = sorted(k for k in found if found[k] > known[k])
    yield from (f"new design problem: {k}" for k in more if not sized(k) or not known[k])
    yield from (f"grew: {k} is {found[k]}, was {known[k]}" for k in more if sized(k) and known[k])
    yield from (f"fixed, so update it in {KNOWN}: {k}" for k in sorted(known) if known[k] > found[k])
    if base is None:
        return
    if (before := known_at(base)) is not None:
        moved = renames(base)
        was, now = by_identity(before, moved), by_identity(known, moved)
        yield from (f"{KNOWN} may only shrink; added: {k}" for k in sorted(now) if now[k] > was[k])
    yield from (f"checks may only get stricter; loosened: {name}" for name in weakened(base))


def changed_checks(base):
    """The files of the checks themselves a pull request changes, for the report."""
    if base is None:
        return []
    return [p for p in git_lines("diff", "--name-only", base, "HEAD") if p.startswith(CHECKS_THEMSELVES)]


def report(found, failures, touched):
    entries = [k for k in found for _n in range(1 if sized(k) else found[k])]
    counts = collections.Counter(k.split(" | ", 1)[0] for k in entries)
    lines = ["## Design report", "", f"{len(entries)} known design problems left to fix."]
    lines += [f"- {name}: {n}" for name, n in sorted(counts.items())]
    if touched:
        lines += ["", "**This pull request changes the checks themselves:** " + ", ".join(touched)]
    lines += ["", "### Fails this run"] + [f"- {f}" for f in failures] if failures else ["", "Nothing new."]
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    print("\n".join(failures) or f"Design: nothing new ({len(entries)} known problems left).")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="the commit a pull request is compared with")
    parser.add_argument("--rules", default="build_files/check-rules.py", help="the house rules, which list the files")
    parser.add_argument("--write", action="store_true", help="write the known list (only when it's first made)")
    args = parser.parse_args(argv)
    rules = os.path.abspath(args.rules)
    os.chdir(git_lines("rev-parse", "--show-toplevel")[0])
    lines = [key(p) for p in problems(limits(Path("pyproject.toml").read_text(encoding="utf-8")), rules)]
    if args.write:
        Path(KNOWN).write_text("".join(f"{k}\n" for k in sorted(lines)), encoding="utf-8")
        return 0
    known = tally(Path(KNOWN).read_text(encoding="utf-8").splitlines() if Path(KNOWN).exists() else [])
    allowed, unexplained = allowed_entries(Path(ALLOWED).read_text(encoding="utf-8").splitlines()
                                           if Path(ALLOWED).exists() else [])
    failures = [f"no reason given in {ALLOWED}: {line}" for line in unexplained]
    failures += verdict(tally(lines), known, args.base, allowed)
    report(without(tally(lines), allowed), failures, changed_checks(args.base))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
