#!/usr/bin/python3 -I
"""Build check for the Wheelhouse window: every tool is on a real tab with an icon and a command."""
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/evenkeel-os")
import evenkeel_os_dialogs as dialogs  # noqa: E402
import evenkeel_os_guide as guide  # noqa: E402
import evenkeel_os_look_page as look_page  # noqa: E402
import evenkeel_os_panel as panel  # noqa: E402
import evenkeel_os_window_tools as listed  # noqa: E402
from evenkeel_os_ui import load_program  # noqa: E402

ICONS = [Path("/usr/share/icons/Adwaita"), Path("/usr/share/icons/hicolor")]
problems = []
tools = listed.tool_list()
tabs = {k for k, _, _, _ in listed.TABS}
SHOWN = {"object-select-symbolic", "emblem-important-symbolic", "go-next-symbolic", "document-send-symbolic",
         "view-refresh-symbolic", "edit-copy-symbolic", "go-previous-symbolic", "help-about-symbolic",
         "evenkeel-os-ships-wheel-symbolic"}
icons = {t.icon for t in tools} | {i for _, _, i, _ in listed.TABS} | set(dialogs.ICONS.values()) | SHOWN
problems.extend(
    f"icon {i} is not in this image" for i in sorted(icons) if not any(next(d.rglob(f"{i}.svg"), None) for d in ICONS)
)
topics = {t[0] for t in guide.TOPICS}


def is_there(show):
    kind, _, key = show.partition(":")
    panel_file = Path(f"/usr/share/applications/gnome-{key}-panel.desktop")
    pages = tabs | set(panel.panel_words.DETAIL_TAB)      # tabs, and pages inside a tab
    return (kind == "page" and key in pages) or (kind == "topic" and key in topics) or (
        kind == "settings" and panel_file.exists())


for _key, title, _icon, _about, articles in guide.TOPICS:
    for heading, steps in articles:
        problems.extend(
            f"Guide, {title}, {heading}: {text[:40]!r} shows something that isn't there: {show}"
            for text, show in steps
            if show and not is_there(show)
        )
for t in tools:
    if t.page not in listed.TAB_OF:
        problems.append(f"{t.title} is on a part of the window no tab shows: {t.page}")
    if isinstance(t.action, list) and not shutil.which(t.action[0]):
        problems.append(f"{t.title} runs {t.action[0]}, which isn't in this image")
# Every Wheelhouse job and every Install Package File job has a row in the window.
tools_module = load_program("/usr/bin/evenkeel-os-tools", "tools")
jobs = {key for key, _, _, _ in tools_module.TOOLS} - {"layout", "vpn"}     # layout: its picker; vpn: Get a VPN
runs = {" ".join(t.action[:2]) for t in tools if isinstance(t.action, list)}
problems.extend(
    f"evenkeel-os-tools {job} has no row in the window"
    for job in sorted(jobs)
    if f"/usr/bin/evenkeel-os-tools {job}" not in runs
)
problems.extend(
    f"evenkeel-os-packages {job} has no row in the window"
    for job in ("install", "remove", "login", "repair", "vpn")
    if f"/usr/bin/evenkeel-os-packages {job}" not in runs
)
# The dialog program takes the same kinds of window the Wheelhouse window can show.
if set(load_program("/usr/libexec/evenkeel-os-dialog", "dialog").KINDS) != set(dialogs.ICONS):
    problems.append("evenkeel-os-dialog's KINDS and evenkeel_os_dialogs.ICONS name different kinds of window")
# Every evenkeel-os-tools name the window code calls is still in evenkeel-os-tools.
for f in sorted(Path("/usr/lib/evenkeel-os").glob("*.py")):
    problems.extend(
        f"{f.name} calls evenkeel-os-tools {name}, which isn't there"
        for name in sorted(set(re.findall(r"\bself\.t\.(\w+)", f.read_text())))
        if not hasattr(tools_module, name)
    )
pictures = [look_page.LAYOUT_PICTURE.format(k) for k in ("current", "windows")]
problems.extend(f"{p} is not in this image" for p in pictures if not Path(p).exists())
problems.extend(
    f"the window has no {special} row" for special in ("windows", "zoom") if not any(t.action == special for t in tools)
)
if problems:
    print("ERROR: Wheelhouse window check failed:")
    for p in problems:
        print(f"  - {p}")
    sys.exit(1)
print(f"Wheelhouse window: {len(tools)} rows on {len(tabs)} tabs, every icon and command present")
