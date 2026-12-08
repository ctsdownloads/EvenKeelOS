import runpy
import sys

import pytest

CHECK = "build_files/check-polkit.py"
EVERY_TIME = """<defaults>
      <allow_any>auth_admin</allow_any>
      <allow_inactive>auth_admin</allow_inactive>
      <allow_active>auth_admin</allow_active>
    </defaults>"""


def action(name, program, defaults=EVERY_TIME):
    return (f'<action id="io.github.ctsdownloads.evenkeel-os.{name}">{defaults}\n'
            f'<annotate key="org.freedesktop.policykit.exec.path">/usr/libexec/{program}</annotate></action>\n')


GOOD_POLICY = action("settings-test", "evenkeel-os-settings-test") + action("boot-options", "evenkeel-os-boot-options")


def checked(root, monkeypatch, capsys, **files):
    """Lay out permission files (policy, rules, etc_rules, groups) under root, run the check: exit code, output."""
    actions = root / "usr/share/polkit-1/actions"
    actions.mkdir(parents=True)
    (actions / "io.github.ctsdownloads.evenkeel-os.tools.policy").write_text(files.get("policy", GOOD_POLICY))
    for folder, key in ((root / "usr/share/polkit-1/rules.d", "rules"), (root / "etc/polkit-1/rules.d", "etc_rules")):
        folder.mkdir(parents=True)
        for name, text in files.get(key, {}).items():
            (folder / name).write_text(text)
    (root / "usr/lib").mkdir(parents=True)
    (root / "etc/group").write_text(files.get("groups", "empower:x:990:\n"))
    (root / "usr/lib/group").write_text("")
    monkeypatch.setattr(sys, "argv", [CHECK, str(root)])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(CHECK, run_name="__main__")
    return stopped.value.code, capsys.readouterr().out


def test_a_computer_whose_permissions_are_right_passes(tmp_path, monkeypatch, capsys):
    rules = {"40-evenkeel-os-uupd.rules": 'if (subject.local && subject.active && (verb == "start" || '
                                          'verb == "stop")) return polkit.Result.AUTH_ADMIN;',
             "uupd.rules": "return polkit.Result.YES;  // action.id checked",
             "50-evenkeel-os-codecs.rules": 'if (action.id == "x" && subject.local && subject.active) '
                                             "return polkit.Result.YES;"}
    code, out = checked(tmp_path, monkeypatch, capsys, rules=rules)
    assert code == 0
    assert out.startswith("Permissions: no-password ones are for the person at the computer only")


def test_every_kind_of_permission_problem_is_named(tmp_path, monkeypatch, capsys):
    policy = (action("settings-test", "evenkeel-os-settings-test", EVERY_TIME.replace(
        "<allow_active>auth_admin<", "<allow_active>auth_admin_keep<")) +
        action("odd", "evenkeel-os-odd", EVERY_TIME.replace("<allow_any>auth_admin<", "<allow_any>yes<")
               .replace("<allow_active>auth_admin<", "<allow_active>yes<")))
    rules = {"50-evenkeel-os-x.rules": "return polkit.Result.YES;", "uupd.rules": 'if (action.id) {}',
             "60-other.rules": 'if (action.id.indexOf("boot-options") >= 0) return polkit.Result.YES;'}
    etc_rules = {"10-all.rules": "return polkit.Result.YES;", "empower.rules": "return polkit.Result.YES;"}
    code, out = checked(tmp_path, monkeypatch, capsys, policy=policy, rules=rules, etc_rules=etc_rules,
                        groups="empower:x:990:matt\nwheel:x:10:\n")
    assert code == 1
    root = tmp_path
    assert out.splitlines() == [
        "ERROR: permission check failed:",
        "  - 50-evenkeel-os-x.rules lets someone not at the computer act without a password",
        "  - uupd's rule (any account starts, stops or restarts updates) isn't narrowed by 40-evenkeel-os-uupd.rules",
        "  - io.github.ctsdownloads.evenkeel-os.tools.policy: allow_any is yes, so someone not at the computer could "
        "act",
        "  - io.github.ctsdownloads.evenkeel-os.tools.policy: allow_active is yes; a no-password action needs a rule "
        "limited to the computer",
        "  - evenkeel-os-settings-test's polkit action doesn't ask for the admin password every time",
        "  - evenkeel-os-boot-options has no polkit action of its own",
        f"  - {root}/etc/polkit-1/rules.d/10-all.rules says yes to every action",
        f"  - {root}/usr/share/polkit-1/rules.d/50-evenkeel-os-x.rules says yes to every action",
        f"  - {root}/usr/share/polkit-1/rules.d/60-other.rules could cover the settings test's or boot options' "
        "polkit action",
        "  - the empower group has members (matt): they could do anything without a password",
    ]


def test_an_uupd_guard_that_no_longer_limits_updates_is_named(tmp_path, monkeypatch, capsys):
    rules = {"40-evenkeel-os-uupd.rules": "return polkit.Result.AUTH_ADMIN;  // action.id",
             "uupd.rules": "// action.id"}
    code, out = checked(tmp_path, monkeypatch, capsys, rules=rules)
    assert code == 1
    assert "  - 40-evenkeel-os-uupd.rules no longer limits updates to start and stop at the computer" in out


def test_a_computer_with_no_rules_at_all_passes(tmp_path, monkeypatch, capsys):
    assert checked(tmp_path, monkeypatch, capsys)[0] == 0
