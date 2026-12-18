import ast
import collections
import json
import runpy
import subprocess
import sys
from pathlib import Path

import evenkeel_os_ui
import pytest

design = evenkeel_os_ui.load_program("build_files/check-design.py", "check_design")

LIMITS = {"python-file-lines": 3, "shell-file-lines": 2, "class-lines": 6, "class-methods": 2, "copied-tokens": 30,
          "repeated-text-words": 3, "repeated-path-files": 2,
          "switched-off": {"markers": ["noqa", "shellcheck disable"], "allowed": ["noqa: E402"]}}
RULES = "/main/check-rules.py"
SAMPLES = Path(__file__).with_name("design-samples")    # texts with markers in them, kept out of the scanned code
FAILED = 1
PASSED = 0
KNOWN_NOW = "big-file | a.py | lines of code | 700\ntext-key | a.py | show\ntext-key | a.py | show\n"


def write(folder, name, text):
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return str(path)


def test_files_over_their_size_count_code_lines_only_and_record_their_size(tmp_path):
    small = write(tmp_path, "small.py", "# a note\n\na = 1\nb = 2\nc = 3\n")
    big = write(tmp_path, "big.py", "a = 1\nb = 2\nc = 3\nd = 4\n")
    assert list(design.big_files([small, big], 3)) == [("big-file", big, "lines of code", 4)]


def test_a_class_is_too_big_by_its_lines_or_its_methods_and_records_its_lines():
    long_class = "class Long:\n" + "    a = 1\n" * 7
    busy = "class Busy:\n    def a(self): ...\n    def b(self): ...\n    def c(self): ...\n"
    fine = "class Fine:\n    def a(self): ...\n"
    found = list(design.big_classes("x.py", ast.parse(long_class + busy + fine), LIMITS))
    assert found == [("big-class", "x.py", "Long", 8), ("big-class", "x.py", "Busy", 4)]


def test_screen_text_used_as_a_key_directly_through_a_name_or_through_a_function_that_looks_it_up():
    code = '''
LABEL = _("Wi-Fi settings")

def set_subtitle(self, title, text):
    for r in self.rows.get(title, []):
        r.set(text)

def show(self, name):
    return self.rows[name]

def show_plain(self, text):
    print(text)

def go(self):
    self.set_subtitle(N_("Automatic updates"), "on")
    self.show(LABEL)
    self.show_plain(_("Wi-Fi"))
    self.rows[_("Sound")]
    self.rows.pop(N_("Disk"))
    self.show(KEY)
'''
    found = list(design.text_keys("x.py", ast.parse(code)))
    assert sorted(found) == [("text-key", "x.py", "self.rows"), ("text-key", "x.py", "self.rows.pop"),
                             ("text-key", "x.py", "set_subtitle"), ("text-key", "x.py", "show")]


def test_a_yes_no_argument_that_picks_what_the_function_does_is_found_in_any_test():
    code = '''
def setup(first_login=False):
    if first_login and ready:
        return 1
    return 2

def note(text, *, quiet=True):
    return None if not quiet else text

def wait(verbose: bool):
    while verbose:
        pass

def size(width=False):
    return width
'''
    found = list(design.flag_params("x.py", ast.parse(code)))
    assert found == [("flag-argument", "x.py", "setup(first_login)"), ("flag-argument", "x.py", "note(quiet)"),
                     ("flag-argument", "x.py", "wait(verbose)")]


def test_a_switch_handed_over_as_options_is_found_but_a_real_list_a_lookup_or_a_plain_question_is_not():
    code = '''
def wait(proc, options):
    cancels = ui.NO_CANCEL not in options
    return cancels

def plain(text, options=()):
    if PULSATE in options:
        return 1
    return 2

def show(text, options):
    return ui.progress(text, *options) if NO_CANCEL in options else None

def wanted(hits, names):
    return [h for h in hits if h in names]

def kinds(found):
    return "service" in found

def starred(text, *options):
    return 1 if NO_CANCEL in options else 2

def keyword(text, **opts):
    cancels: bool = NO_CANCEL not in opts
    return cancels

def can_admin(caps):
    ok = CAP_SYS_ADMIN in caps
    return ok

def missing(installed):
    return FLATPAK not in installed
'''
    found = list(design.flag_params("x.py", ast.parse(code)))
    assert found == [("flag-argument", "x.py", "wait(options)"), ("flag-argument", "x.py", "plain(options)"),
                     ("flag-argument", "x.py", "starred(options)"), ("flag-argument", "x.py", "keyword(opts)")]


def test_python_checks_cover_every_file_given(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code = ("class Busy:\n    def a(self): ...\n    def b(self): ...\n"
            "    def c(self, flag=True):\n        if flag: ...\n")
    write(tmp_path, "prog.py", code)
    found = list(design.python_problems(["prog.py"], LIMITS))
    assert found == [("big-class", "prog.py", "Busy", 5), ("flag-argument", "prog.py", "c(flag)")]


def test_python_inside_a_shell_script_is_counted_by_its_lines(tmp_path):
    pasted = write(tmp_path, "a.sh", "python3 -I - <<'PY'\nprint(1)\nprint(2)\nPY\necho done\n")
    other_name = write(tmp_path, "b.sh", '"$PY" -c \'print(1)\'\npython -c "x"\n')
    own_file = write(tmp_path, "c.sh", "python3 -I /ctx/check.py  # runs a file\n")
    found = list(design.shell_problems([pasted, other_name, own_file]))
    assert found == [("python-in-shell", pasted, "lines of Python", 3),
                     ("python-in-shell", other_name, "lines of Python", 2)]


def test_each_switched_off_warning_counts_once_except_the_allowed_import_after_the_path(tmp_path):
    text = ("import x  # noqa: E402\nimport y  # noqa: E402\ndef a():  # noqa: C901  # one flat case\n"
            "# shellcheck disable=SC2016\nb = 1  # noqa: C901\n")
    path = write(tmp_path, "a.py", text)
    found = list(design.suppressions([path], LIMITS["switched-off"]))
    assert found == [("switched-off-warning", path, "noqa: C901"),
                     ("switched-off-warning", path, "shellcheck disable=SC2016"),
                     ("switched-off-warning", path, "noqa: C901")]


def sample(tmp_path, name, as_name):
    return write(tmp_path, as_name, (SAMPLES / name).read_text())


def last_comment(path):
    return Path(path).read_text().rsplit("# ", 1)[1].strip()


def test_python_text_in_strings_is_no_switched_off_warning_and_a_shell_comment_is(tmp_path):
    python = sample(tmp_path, "strings-and-a-comment.py.txt", "a.py")
    shell = sample(tmp_path, "a-comment.sh.txt", "b.sh")
    found = list(design.suppressions([python, shell], LIMITS["switched-off"]))
    assert found == [("switched-off-warning", python, last_comment(python)),
                     ("switched-off-warning", shell, last_comment(shell))]


def test_block_comments_in_javascript_are_comments_too(tmp_path):
    path = sample(tmp_path, "js-comments.js.txt", "a.js")
    expected = (SAMPLES / "js-comments.expected.txt").read_text().splitlines()
    rules = {"markers": [expected[0], LIMITS["switched-off"]["markers"][1]], "allowed": []}
    assert [marker for *_, marker in design.suppressions([path], rules)] == expected


@pytest.mark.parametrize(("name", "marker"), [("pieces-side-by-side.txt", 0), ("pieces-added.txt", 0),
                                              ("pieces-over-two-lines.txt", 0),
                                              ("pieces-in-shell.txt", 1)])
def test_a_switched_off_warning_put_together_from_pieces_is_found(tmp_path, name, marker):
    path = sample(tmp_path, name, "a")
    marker = LIMITS["switched-off"]["markers"][marker]
    assert list(design.pieced_markers([path], LIMITS["switched-off"])) == [("pieced-warning-off", path, marker)]


def test_every_marker_in_one_comment_counts_even_after_an_allowed_one(tmp_path):
    path = sample(tmp_path, "two-markers.py.txt", "a.py")
    assert list(design.suppressions([path], LIMITS["switched-off"])) == [
        ("switched-off-warning", path, last_comment(path))]


def test_a_marker_written_whole_or_words_that_only_look_alike_are_no_pieced_marker(tmp_path):
    whole = sample(tmp_path, "whole-marker.py.txt", "a.py")
    assert list(design.pieced_markers([whole], LIMITS["switched-off"])) == []


@pytest.mark.parametrize(("lines", "found"), [(1, True), (2, True), (design.SHORT_TEXT_LINES, True),
                                              (design.SHORT_TEXT_LINES + 1, False)])
def test_a_few_lines_read_back_through_cat_are_found_and_a_long_block_is_not(tmp_path, lines, found):
    body = "".join(f"echo '$x{n}'\n" for n in range(lines))
    path = write(tmp_path, "a.sh", f"run=$(cat <<'EOF'\n{body}EOF\n)\nbash -c \"$run\"\n")
    expected = [("hidden-from-shellcheck", path, "$(cat <<EOF)")] if found else []
    assert list(design.hidden_shell_text([path])) == expected


@pytest.mark.parametrize("start", ["$(cat <<-EOF", '$(cat <<"EOF"', "$(cat << 'EOF'"])
def test_short_text_through_cat_is_found_however_the_end_word_is_written_and_blank_lines_do_not_count(tmp_path, start):
    path = write(tmp_path, "a.sh", f"run={start}\necho '$x'\n" + "\n" * (design.SHORT_TEXT_LINES + 3) + "EOF\n)\n")
    assert list(design.hidden_shell_text([path])) == [("hidden-from-shellcheck", path, "$(cat <<EOF)")]


@pytest.mark.parametrize("start", ["run=`cat <<'EOF'", "run=$(cat <<'EOF' | tr a-z A-Z", "run=$(cat <<EOF  # a note"])
def test_short_text_through_cat_is_found_in_backticks_or_with_more_after_the_end_word(tmp_path, start):
    path = write(tmp_path, "a.sh", f"{start}\necho '$x'\nEOF\n)\n")
    assert list(design.hidden_shell_text([path])) == [("hidden-from-shellcheck", path, "$(cat <<EOF)")]


def test_a_short_message_through_cat_with_no_shell_in_it_is_not_hidden_text(tmp_path):
    path = write(tmp_path, "a.sh", "msg=$(cat <<EOF\nYour disk is full.\nFree some space.\nEOF\n)\n")
    assert list(design.hidden_shell_text([path])) == []


def test_text_through_cat_that_never_ends_is_not_counted_as_short(tmp_path):
    path = write(tmp_path, "a.sh", "run=$(cat <<'EOF'\necho '$x'\n")
    assert list(design.hidden_shell_text([path])) == []


def test_a_heredoc_that_is_not_read_back_through_cat_is_not_hidden_text(tmp_path):
    path = write(tmp_path, "a.sh", "cat >file <<'EOF'\nx\nEOF\nwhile read -r a; do :; done <<EOF\ny\nEOF\n")
    assert list(design.hidden_shell_text([path])) == []


def test_a_system_path_in_enough_programs_is_found_once(tmp_path):
    a = write(tmp_path, "a.py", 'X = "/usr/libexec/evenkeel-os-tools-admin"\nY = "/etc/os-release"\n')
    b = write(tmp_path, "b.sh", "/usr/libexec/evenkeel-os-tools-admin on\ncat /etc/os-release\n")
    c = write(tmp_path, "c.py", 'Z = "a/usr/lib/x"\n')
    found = list(design.repeated_paths([a, b, c], 2))
    assert found == [("repeated-path", "/etc/os-release", "in several programs"),
                     ("repeated-path", "/usr/libexec/evenkeel-os-tools-admin", "in several programs")]


def test_the_interpreter_on_the_first_line_is_no_repeated_path(tmp_path):
    a = write(tmp_path, "a", "#!/usr/bin/bash\necho a\n")
    b = write(tmp_path, "b", "#!/usr/bin/bash\nexec /usr/bin/bash -c b\n")
    c = write(tmp_path, "c", "#!/usr/bin/bash\nexec /usr/bin/bash -c c\n")
    assert list(design.repeated_paths([a, b], 2)) == []
    assert list(design.repeated_paths([a, b, c], 2)) == [("repeated-path", "/usr/bin/bash", "in several programs")]


def test_a_long_sentence_written_in_two_programs_is_found_in_python_or_shell(tmp_path):
    a = write(tmp_path, "a.py", 'A = N_("Remove things you no longer need")\nB = _("Close")\nC = _(name)\n')
    b = write(tmp_path, "b", '#!/usr/bin/bash\nsay "$(gettext "Remove things you no longer need")"\n')
    c = write(tmp_path, "c.py", 'B = _("Close")\n')
    found = list(design.repeated_texts([a, b, c], 3))
    assert found == [("repeated-text", "Remove things you no longer need", "in several programs")]


@pytest.fixture
def builds(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(design, "BUILD_SCRIPTS", {"build_files/build.sh": ("/ctx/", "build_files/"),
                                                  "iso/build.sh": ("/src/", "iso/")})
    return tmp_path


def test_installed_programs_and_modules_need_a_test_that_names_them_in_code(builds):
    for name in ("tested-tool", "untested-tool", "untested-tool-two"):
        write(builds, f"build_files/{name}", "#!/usr/bin/bash\n")
    write(builds, "build_files/shared_module.py", "a = 1\n")
    write(builds, "build_files/pkg/__init__.py", "")
    write(builds, "build_files/pkg/boxes.py", "a = 1\n")
    write(builds, "build_files/settings.conf", "a=1\n")
    write(builds, "iso/screen.py", "a = 1\n")
    write(builds, "build_files/build.sh", "install -Dm755 /ctx/tested-tool /usr/bin/tested-tool\n"
                                         "install -Dm755 -t /usr/libexec /ctx/untested-tool \\\n"
                                         "  /ctx/untested-tool-two\n"
                                         "install -Dm644 /ctx/shared_module.py /usr/lib/x/shared_module.py\n"
                                         "install -m644 /ctx/pkg/*.py /usr/lib/x/pkg/\n"
                                         "install -Dm644 /ctx/settings.conf /etc/x.conf\n")
    write(builds, "iso/build.sh", "install -m644 /src/*.py /usr/lib/installer/\n")
    test = write(builds, "tests/test_a.py", "import shared_module\nfrom pkg import boxes\n"
                                            "# untested-tool-two in a comment doesn't count\n"
                                            "RUN = 'build_files/tested-tool'\nOTHER = 'untested-tool-x'\n")
    found = list(design.untested_programs(list(design.BUILD_SCRIPTS), [test]))
    assert found == [("untested-program", "build_files/untested-tool", "no test names it"),
                     ("untested-program", "build_files/untested-tool-two", "no test names it"),
                     ("untested-program", "iso/screen.py", "no test names it")]


def test_a_module_loaded_by_its_path_counts_as_named(builds):
    write(builds, "build_files/panel.py", "a = 1\n")
    write(builds, "build_files/build.sh", "install -Dm644 /ctx/panel.py /usr/lib/x/panel.py\n")
    write(builds, "iso/build.sh", "")
    test = write(builds, "tests/test_a.py", 'load("build_files/panel.py")\n')
    assert list(design.untested_programs(list(design.BUILD_SCRIPTS), [test])) == []


def test_dialog_options_the_dialog_program_does_not_know_are_found(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path, design.DIALOG, 'import x\nKINDS = ("question",)\nFLAGS = {"no-markup"}\nVALUES = {"text"}\n'
                                   "OTHER = make()\n")
    py = write(tmp_path, "tool.py", 'zenity("--question", f"--text={t}", "--timeout=30")\n'
                                    'subprocess.run([ui.DIALOGS, "--password"])\nprint("--other")\n')
    sh = write(tmp_path, "tool", '#!/usr/bin/bash\ndialog --question --no-markup --icon=x\necho --skipped\n'
                                 'out=$(dialog --info --width=1) | dialog --progress --auto-close\n'
                                 'echo my-dialog --nope\n')
    found = list(design.unsupported_dialog_options([py, sh]))
    assert found == [("dialog-option", py, "--password"), ("dialog-option", py, "--timeout"),
                     ("dialog-option", sh, "--auto-close"), ("dialog-option", sh, "--icon"),
                     ("dialog-option", sh, "--info"), ("dialog-option", sh, "--progress"),
                     ("dialog-option", sh, "--width")]


def test_copied_code_in_any_language_is_found_by_jscpd_on_copies_named_by_kind(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write(tmp_path, "build_files/tool", "#!/usr/bin/bash\necho a\n")
    write(tmp_path, "build_files/other.sh", "echo a\n")
    seen = {}

    def scan(cmd, *_args, **_kwargs):
        work = Path(cmd[1])
        seen["files"] = sorted(str(p.relative_to(work)) for p in work.rglob("*") if p.is_file())
        (work / "jscpd-report.json").write_text(json.dumps({"duplicates": [
            {"firstFile": {"name": str(work / "build_files/tool.sh")},
             "secondFile": {"name": "build_files/other.sh"}}]}))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", scan)
    found = list(design.copies({"shell": ["build_files/tool", "build_files/other.sh"]}, 30))
    assert seen["files"] == ["build_files/other.sh", "build_files/tool.sh"]
    assert found == [("copied-code", "build_files/other.sh", "build_files/tool")]


def test_every_kind_of_problem_is_looked_for_in_the_right_files(monkeypatch):
    lists = {"python": ["a.py", "tests/test_a.py", "build_files/check-a.py"], "shell": ["build_files/build.sh", "b"],
             "js": ["c.js"]}
    asked = collections.defaultdict(list)
    monkeypatch.setattr(design, "listed", lambda kind, rules: lists[kind] if rules == RULES else [])
    for name in ("big_files", "python_problems", "shell_problems", "suppressions", "pieced_markers",
                 "hidden_shell_text", "repeated_paths", "repeated_texts", "untested_programs",
                 "unsupported_dialog_options", "copies"):
        monkeypatch.setattr(design, name, lambda *args, name=name: asked[name].append(args) or iter([(name,)]))
    found = list(design.problems(LIMITS, RULES))
    assert len(found) == len(asked) + 1     # big_files is asked twice
    assert asked["big_files"] == [(["a.py", "build_files/check-a.py"], 3), (["build_files/build.sh", "b"], 2)]
    assert asked["repeated_paths"] == [(["a.py", "b"], 2)]
    assert asked["repeated_texts"] == [(["a.py", "build_files/build.sh", "b"], 3)]
    assert asked["untested_programs"] == [(list(design.BUILD_SCRIPTS), ["tests/test_a.py"])]
    assert asked["unsupported_dialog_options"] == [(["a.py", "build_files/build.sh", "b"],)]
    assert asked["suppressions"] == [(["a.py", "build_files/check-a.py", "build_files/build.sh", "b", "c.js",
                                       "tests/test_a.py"], LIMITS["switched-off"])]
    assert asked["pieced_markers"] == asked["suppressions"]
    assert asked["hidden_shell_text"] == [(["build_files/build.sh", "b"],)]
    assert asked["copies"] == [({"python": ["a.py", "build_files/check-a.py"], "shell": ["build_files/build.sh", "b"],
                                 "js": ["c.js"]}, 30)]


def test_the_file_list_comes_from_the_house_rules_checker_given(commands):
    commands.answer(design.sys.executable, "-I", RULES, "--list", "shell", stdout="a\nb\n")
    assert design.listed("shell", RULES) == ["a", "b"]


def test_a_tally_counts_repeats_and_reads_sizes():
    lines = ["a | b", "a | b", "big-file | x.py | lines of code | 700", ""]
    assert design.tally(lines) == {"a | b": 2, "big-file | x.py | lines of code": 700}


def test_the_known_list_at_a_commit_is_none_when_missing(commands):
    commands.answer("git", "show", f"main:{design.KNOWN}", stdout="a | b\na | b\n")
    commands.answer("git", "show", f"old:{design.KNOWN}", returncode=128)
    assert design.known_at("main") == {"a | b": 2}
    assert design.known_at("old") is None


def test_a_moved_problem_and_a_renamed_file_keep_their_identity(commands):
    commands.answer("git", "diff", "--name-status", "-M", "main", "HEAD", stdout="M\ta.py\nR097\told.py\tnew.py\n")
    moved = design.renames("main")
    assert moved == {"old.py": "new.py"}
    assert design.identity("flag-argument | old.py | setup(first)", moved) == "flag-argument | setup(first)"
    assert design.identity("big-file | old.py | lines of code", moved) == "big-file | new.py | lines of code"
    counts = collections.Counter({"text-key | a.py | show": 1, "text-key | b.py | show": 2})
    assert design.by_identity(counts, {}) == {"text-key | show": 3}


def pyproject(**changes):
    settings = {"line-length": 120, "max-complexity": 10, "ignore": ["TRY003"], "select": ["E", "PL"],
                "per-file-ignores": {}, "similar": 4, "limits": {"class-lines": 300},
                "off": {"markers": ["noqa"], "allowed": []}} | changes
    lines = ["[tool.ruff]", f"line-length = {settings['line-length']}", "[tool.ruff.lint]",
             f"select = {json.dumps(settings['select'])}", f"ignore = {json.dumps(settings['ignore'])}",
             "[tool.ruff.lint.mccabe]", f"max-complexity = {settings['max-complexity']}",
             "[tool.ruff.lint.per-file-ignores]"]
    lines += [f'"{k}" = {json.dumps(v)}' for k, v in settings["per-file-ignores"].items()]
    lines += ["[tool.pylint.similarities]", f"min-similarity-lines = {settings['similar']}"]
    if settings["limits"] is not None:
        lines += ["[tool.design-limits]"] + [f"{k} = {v}" for k, v in settings["limits"].items()]
        lines += ["[tool.design-limits.switched-off]", f"markers = {json.dumps(settings['off']['markers'])}",
                  f"allowed = {json.dumps(settings['off']['allowed'])}"]
    return "\n".join(lines) + "\n"


def test_design_limits_may_only_get_stricter():
    old = {"class-lines": 300, "copied-tokens": 30, "switched-off": {"markers": ["noqa"], "allowed": []}}
    now = {"class-lines": 299, "copied-tokens": 40, "switched-off": {"markers": [], "allowed": ["noqa: C901"]}}
    assert sorted(design.loosened(old, now)) == ["copied-tokens", "switched-off.allowed", "switched-off.markers"]
    stricter = {"class-lines": 200, "copied-tokens": 30, "switched-off": {"markers": ["noqa", "nosec"], "allowed": []}}
    assert list(design.loosened(old, stricter)) == []


def test_the_other_checkers_settings_may_only_get_stricter():
    looser = pyproject(**{"line-length": 130, "max-complexity": 12, "ignore": ["TRY003", "E501"], "select": ["E"],
                          "per-file-ignores": {"a.py": ["PLR0912"]}, "similar": 6})
    assert list(design.loosened_settings(pyproject(), looser)) == [
        "ruff line-length", "ruff max-complexity", "ruff ignores E501", "ruff no longer selects PL",
        "ruff per-file-ignores a.py:PLR0912", "pylint min-similarity-lines"]
    stricter = pyproject(**{"line-length": 100, "ignore": [], "select": ["E", "PL", "S"], "similar": 3})
    assert list(design.loosened_settings(pyproject(), stricter)) == []


def test_warnings_switched_off_in_shellcheck_or_eslint_settings_count_as_loosened(commands):
    commands.answer("git", "diff", "main", "HEAD", "--", ".shellcheckrc",
                    stdout="+++ b/.shellcheckrc\n+disable=SC2086\n")
    commands.answer("git", "diff", "main", "HEAD", "--", ".github/code-checks/eslint.config.js",
                    stdout='+++ b/x\n+      "no-unused-vars": "off",\n-      "x": "error",\n')
    assert list(design.loosened_files("main")) == ["a ShellCheck warning switched off in .shellcheckrc",
                                                   "an ESLint rule switched off or down"]
    commands.answer("git", "diff", "main", "HEAD", "--", ".shellcheckrc", stdout="+# a note\n")
    commands.answer("git", "diff", "main", "HEAD", "--", ".github/code-checks/eslint.config.js", stdout="")
    assert list(design.loosened_files("main")) == []


@pytest.fixture
def repo(tmp_path, monkeypatch, commands):
    commands.answer("git", "rev-parse", "--show-toplevel", stdout=f"{tmp_path}\n")
    monkeypatch.chdir(tmp_path)
    write(tmp_path, "pyproject.toml", pyproject())
    (tmp_path / design.KNOWN).parent.mkdir(parents=True)
    monkeypatch.setattr(design, "problems", lambda _limits, _rules: iter([("big-file", "a.py", "lines of code", 700),
                                                                        ("text-key", "a.py", "show"),
                                                                        ("text-key", "a.py", "show")]))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return tmp_path


def test_everything_loosened_is_found_and_a_first_list_compares_no_design_limits(repo, commands):
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject(limits=None))
    commands.answer("git", "diff", "main", "HEAD", "--", stdout="")
    assert list(design.weakened("main")) == []
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject(limits={"class-lines": 100}))
    assert list(design.weakened("main")) == ["class-lines"]


def test_the_verdict_names_new_grown_and_fixed_problems():
    found = collections.Counter({"kept | a": 3, "brand new | a": 1, "big-file | a.py | lines of code": 800,
                                 "big-file | b.py | lines of code": 650, "big-class | c.py | W": 400})
    known = collections.Counter({"kept | a": 2, "fixed | a": 1, "big-file | a.py | lines of code": 700,
                                 "big-file | b.py | lines of code": 700})
    assert list(design.verdict(found, known, None)) == [
        "new design problem: big-class | c.py | W", "new design problem: brand new | a", "new design problem: kept | a",
        "grew: big-file | a.py | lines of code is 800, was 700",
        f"fixed, so update it in {design.KNOWN}: big-file | b.py | lines of code",
        f"fixed, so update it in {design.KNOWN}: fixed | a"]


def test_against_main_the_list_may_only_shrink_moves_are_fine_and_checks_may_only_get_stricter(repo, commands):
    commands.answer("git", "show", f"main:{design.KNOWN}",
                    stdout="text-key | old.py | show\nbig-file | old.py | lines of code | 700\n")
    commands.answer("git", "show", f"main:{design.ALLOWED}", returncode=128)
    commands.answer("git", "diff", "--name-status", "-M", "main", "HEAD", stdout="R100\told.py\tnew.py\n")
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject())
    commands.answer("git", "diff", "main", "HEAD", "--", stdout="")
    known = collections.Counter({"text-key | moved.py | show": 1, "big-file | new.py | lines of code": 700})
    assert list(design.verdict(known, known, "main")) == []
    grown = known | {"big-file | new.py | lines of code": 750, "flag-argument | x.py | f(y)": 1}
    assert list(design.verdict(grown, grown, "main")) == [
        f"{design.KNOWN} may only shrink; added: big-file | new.py | lines of code",
        f"{design.KNOWN} may only shrink; added: flag-argument | f(y)"]
    commands.answer("git", "show", f"main:{design.KNOWN}", returncode=128)
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject(**{"line-length": 100}))
    assert list(design.verdict(known, known, "main")) == ["checks may only get stricter; loosened: ruff line-length"]


def test_the_report_goes_to_the_run_summary_and_the_screen(tmp_path, monkeypatch, capsys):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    found = collections.Counter({"big-file | a | lines of code": 900, "copied-code | a | b": 2})
    design.report(found, [], [])
    assert "3 known design problems left to fix." in summary.read_text()
    assert "- big-file: 1\n- copied-code: 2" in summary.read_text()
    assert "Nothing new." in summary.read_text()
    assert capsys.readouterr().out == "Design: nothing new (3 known problems left).\n"
    design.report(collections.Counter(), ["new design problem: x"], ["pyproject.toml"])
    text = summary.read_text()
    assert "**This pull request changes the checks themselves:** pyproject.toml" in text
    assert "### Fails this run\n- new design problem: x" in text
    assert capsys.readouterr().out == "new design problem: x\n"


def test_the_checks_files_a_pull_request_changes_are_named(commands):
    commands.answer("git", "diff", "--name-only", "main", "HEAD",
                    stdout="README.md\nbuild_files/check-design.py\n.github/code-checks/known-design-problems.txt\n")
    assert design.changed_checks("main") == ["build_files/check-design.py",
                                             ".github/code-checks/known-design-problems.txt"]
    assert design.changed_checks(None) == []


def test_write_makes_the_known_list_with_every_problem_and_its_size(repo):
    assert design.main(["--write"]) == PASSED
    assert (repo / design.KNOWN).read_text() == KNOWN_NOW


def test_main_passes_when_nothing_is_new_and_fails_otherwise(repo):
    write(repo, design.KNOWN, KNOWN_NOW)
    assert design.main(["--rules", RULES]) == PASSED
    write(repo, design.KNOWN, "big-file | a.py | lines of code | 600\ntext-key | a.py | show\n")
    assert design.main([]) == FAILED


def test_main_with_no_known_list_fails_on_every_problem(repo, capsys):
    assert design.main([]) == FAILED
    assert capsys.readouterr().out == ("new design problem: big-file | a.py | lines of code\n"
                                       "new design problem: text-key | a.py | show\n")


def test_main_compares_with_the_base_when_given(repo, commands):
    write(repo, design.KNOWN, KNOWN_NOW)
    commands.answer("git", "show", f"main:{design.KNOWN}", stdout="text-key | a.py | show\n")
    commands.answer("git", "show", f"main:{design.ALLOWED}", returncode=128)
    commands.answer("git", "diff", "--name-status", "-M", "main", "HEAD", stdout="")
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject())
    commands.answer("git", "diff", "main", "HEAD", "--", stdout="")
    commands.answer("git", "diff", "--name-only", "main", "HEAD", stdout="")
    assert design.main(["--base", "main"]) == FAILED


def test_run_as_a_program_it_reads_its_arguments(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["check-design.py", "--help"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(design.__file__, run_name="__main__")
    assert stopped.value.code == PASSED


LOCKED_JOB = """jobs:
  build:
    environment:
      name: ${{ github.ref == 'refs/heads/main' && 'release' || 'pull-request' }}
    steps:
      - env: {KEY: "${{ secrets.SIGNING_SECRET }}", TOKEN: "${{ secrets.GITHUB_TOKEN }}"}
  sign:
    environment: release
    steps:
      - env: {ALL: "${{ toJSON(secrets) }}", DAY: 2024-01-01}
  token:
    steps:
      - run: echo "${{ secrets.GITHUB_TOKEN }}"
  call-own:
    uses: ./.github/workflows/other.yml
    secrets: inherit
"""
OPEN_JOBS = """env:
  TOP: ${{ secrets.REPO_KEY }}
jobs:
  pack:
    steps:
      - env: {KEY: "${{ secrets['WEBCAM_CONTROL_KEY'] }}"}
  other:
    environment: prerelease
    secrets: inherit
  mixed:
    environment: {name: "${{ github.ref == 'refs/heads/main' && 'release' || 'staging' }}"}
    steps:
      - env: {KEY: "${{ secrets.SIGNING_SECRET }}"}
  call-outside:
    uses: someone/flows/.github/workflows/sign.yml@v1
    secrets: {KEY: "${{ secrets.SIGNING_SECRET }}"}
"""


def test_keys_are_read_only_in_the_locked_environment_and_github_s_own_token_needs_none(tmp_path):
    locked, open_jobs = write(tmp_path, "locked.yml", LOCKED_JOB), write(tmp_path, "open.yml", OPEN_JOBS)
    assert list(design.unlocked_keys([locked])) == []
    assert list(design.unlocked_keys([open_jobs])) == [
        ("key-outside-release", open_jobs, name) for name in ("env: for every job", "pack", "other", "mixed",
                                                             "call-outside")]


def test_a_workflow_with_no_jobs_has_no_keys(tmp_path):
    assert list(design.unlocked_keys([write(tmp_path, "empty.yml", "name: nothing\n")])) == []


def test_the_allowed_list_counts_each_entry_and_names_lines_without_a_reason():
    lines = ["# kept on purpose", "", "switched-off-warning | a.py | noqa: BLE001 | why: a crash here is worse",
             "switched-off-warning | a.py | noqa: BLE001 | why: and here",
             "repeated-path | /usr/bin | in several programs", "dialog-option | b.py | --timeout | why:  "]
    entries, unexplained = design.allowed_entries(lines)
    assert entries == {"switched-off-warning | a.py | noqa: BLE001": 2}
    assert unexplained == ["repeated-path | /usr/bin | in several programs",
                           "dialog-option | b.py | --timeout | why:  "]


def test_the_allowed_list_at_a_commit_is_none_when_missing(commands):
    commands.answer("git", "show", f"main:{design.ALLOWED}", stdout="a | b | c | why: d\n")
    commands.answer("git", "show", f"old:{design.ALLOWED}", returncode=128)
    assert design.allowed_at("main") == {"a | b | c": 1}
    assert design.allowed_at("old") is None


def test_a_problem_allowed_on_purpose_is_neither_new_nor_fixed_and_must_still_be_there():
    allowed = collections.Counter({"kept | a": 1, "gone | a": 1})
    found = collections.Counter({"kept | a": 1, "new | a": 1})
    assert list(design.verdict(found, collections.Counter({"new | a": 1}), None, allowed)) == [
        f"allowed on purpose but no longer found, so remove it from {design.ALLOWED}: gone | a"]
    still_known = collections.Counter({"kept | a": 1, "new | a": 1})
    assert list(design.verdict(found, still_known, None, collections.Counter({"kept | a": 1}))) == []


def test_against_main_the_allowed_list_may_only_shrink(repo, commands):
    commands.answer("git", "show", f"main:{design.ALLOWED}", stdout="kept | a | why: on purpose\n")
    commands.answer("git", "show", f"main:{design.KNOWN}", stdout="")
    commands.answer("git", "diff", "--name-status", "-M", "main", "HEAD", stdout="")
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject())
    commands.answer("git", "diff", "main", "HEAD", "--", stdout="")
    found = collections.Counter({"kept | a": 1, "more | a": 1})
    allowed = collections.Counter({"kept | a": 1, "more | a": 1})
    assert list(design.verdict(found, collections.Counter(), "main", allowed)) == [
        f"{design.ALLOWED} may only shrink; added: more | a"]


def test_an_allowed_problem_in_a_renamed_file_is_still_the_same_one(repo, commands):
    commands.answer("git", "show", f"main:{design.ALLOWED}",
                    stdout="dialog-option | old.py | --timeout | why: on purpose\nbig-file | old.py | lines | why: x\n")
    commands.answer("git", "show", f"main:{design.KNOWN}", stdout="")
    commands.answer("git", "diff", "--name-status", "-M", "main", "HEAD", stdout="R100\told.py\tnew.py\n")
    commands.answer("git", "show", "main:pyproject.toml", stdout=pyproject())
    commands.answer("git", "diff", "main", "HEAD", "--", stdout="")
    allowed = collections.Counter({"dialog-option | new.py | --timeout": 1, "big-file | new.py | lines": 1})
    assert list(design.verdict(allowed, collections.Counter(), "main", allowed)) == []


def test_main_fails_on_an_allowed_line_without_a_reason_and_leaves_allowed_ones_out_of_the_count(repo, capsys):
    write(repo, design.KNOWN, "big-file | a.py | lines of code | 700\n")
    write(repo, design.ALLOWED, "text-key | a.py | show | why: on purpose\ntext-key | a.py | show | why: twice\n")
    assert design.main([]) == PASSED
    assert capsys.readouterr().out == "Design: nothing new (1 known problems left).\n"
    write(repo, design.ALLOWED, "text-key | a.py | show\n")
    assert design.main([]) == FAILED
    assert capsys.readouterr().out.startswith(f"no reason given in {design.ALLOWED}: text-key | a.py | show\n")


def test_taking_allowed_problems_out_counts_repeats_and_drops_a_sized_entry_whole():
    problems = {"big-file | a.py | lines of code": 700, "text-key | a.py | show": 3}
    allowed = collections.Counter({"big-file | a.py | lines of code": 1, "text-key | a.py | show": 1})
    assert design.without(problems, allowed) == {"text-key | a.py | show": 2}
