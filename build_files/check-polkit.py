#!/usr/bin/python3 -I
"""Build check: no-password permissions stay at the computer only, and no rule skips a password-every-time action."""
import re
import sys
from pathlib import Path

GROUP_MEMBERS_FIELD = 3
EVERY_TIME = (("settings-test", "evenkeel-os-settings-test"), ("boot-options", "evenkeel-os-boot-options"))


def no_password_rules(rules_d):
    """Anything that needs no password is for the person at the computer only."""
    for f in sorted(rules_d.glob("*evenkeel-os*.rules")):
        if "Result.YES" in (t := f.read_text()) and not re.search(r"subject\.local\s*&&\s*subject\.active", t):
            yield f"{f.name} lets someone not at the computer act without a password"
    uupd, guard = rules_d / "uupd.rules", rules_d / "40-evenkeel-os-uupd.rules"
    if not uupd.exists():
        return
    if not guard.exists() or not guard.name < uupd.name:
        yield "uupd's rule (any account starts, stops or restarts updates) isn't narrowed by 40-evenkeel-os-uupd.rules"
    elif not all(k in guard.read_text() for k in ('subject.local && subject.active', 'verb == "start"',
                                                  'verb == "stop"', "Result.AUTH_ADMIN")):
        yield "40-evenkeel-os-uupd.rules no longer limits updates to start and stop at the computer"


def action_defaults(actions):
    """Our actions: asking someone not at the computer is never less than the admin password."""
    for f in sorted(actions.glob("io.github.ctsdownloads.evenkeel-os.*.policy")):
        t = f.read_text()
        for kind in ("allow_any", "allow_inactive"):
            yield from (f"{f.name}: {kind} is {v}, so someone not at the computer could act"
                        for v in re.findall(rf"<{kind}>([^<]*)</{kind}>", t)
                        if v not in ("no", "auth_admin", "auth_admin_keep"))
        yield from (f"{f.name}: allow_active is {v}; a no-password action needs a rule limited to the computer"
                    for v in re.findall(r"<allow_active>([^<]*)</allow_active>", t)
                    if v not in ("auth_admin", "auth_admin_keep"))


def every_time_actions(policy):
    """The settings test and boot options each have their own action, with the admin password every time."""
    for name, program in EVERY_TIME:
        m = re.search(rf'<action id="io\.github\.ctsdownloads\.evenkeel-os\.{name}">(.*?)</action>', policy, re.S)
        if not m or f"/usr/libexec/{program}</annotate>" not in m.group(1):
            yield f"{program} has no polkit action of its own"
        elif sorted(re.findall(r"<allow_\w+>([^<]*)</allow_\w+>", m.group(1))) != ["auth_admin"] * 3:
            yield f"{program}'s polkit action doesn't ask for the admin password every time"


def rule_files(files):
    """No rule may skip those passwords, name our actions other than whole, or say yes to everything."""
    for f in files:
        t = f.read_text()
        # Our actions may only be named whole (action.id == "..."); any other use could match several at once.
        rest = re.sub(r'action\.id\s*===?\s*"io\.github\.ctsdownloads\.evenkeel-os\.[a-z0-9.-]+"', "", t)
        if any(name in t for name, _program in EVERY_TIME) or "ctsdownloads" in rest:
            yield f"{f} could cover the settings test's or boot options' polkit action"
        # systemd's empower.rules is checked through its group, below.
        if "Result.YES" in t and "action.id" not in t and f.name != "empower.rules":
            yield f"{f} says yes to every action"


def empower_members(group_files):
    """systemd's empower.rules says yes to everything for its "empower" group (run0 --empower): nobody may be in it."""
    for line in (line for f in group_files for line in f.read_text().splitlines()):
        f = line.split(":")
        if f[0] == "empower" and len(f) > GROUP_MEMBERS_FIELD and f[GROUP_MEMBERS_FIELD].strip():
            yield f"the empower group has members ({f[GROUP_MEMBERS_FIELD]}): they could do anything without a password"


def main(root):
    rules_d, actions = root / "usr/share/polkit-1/rules.d", root / "usr/share/polkit-1/actions"
    problems = [*no_password_rules(rules_d), *action_defaults(actions),
                *every_time_actions((actions / "io.github.ctsdownloads.evenkeel-os.tools.policy").read_text()),
                *rule_files(sorted([*rules_d.glob("*.rules"), *(root / "etc/polkit-1/rules.d").glob("*.rules")])),
                *empower_members([root / "etc/group", root / "usr/lib/group"])]
    if problems:
        print("ERROR: permission check failed:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("Permissions: no-password ones are for the person at the computer only; no rule skips a password")
    return 0


sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/")))
