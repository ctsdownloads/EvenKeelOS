"""Packages that only add a download source."""
import os
import platform
import re
import shlex
import shutil
import subprocess

from evenkeel_os_ui import _, ask, pick_from_list, say
from evenkeel_os_packages import app_list, boxes, common, targets, windows


FROM_SOURCE = common.CACHE / "from-source"


def source_packages(kind, box, sources):
    """[(package, summary)] offered by the download sources the box just got."""
    if kind == "rpm":
        ids = [i for i, _name, on in sources if on]
        r = subprocess.run(boxes.in_box(box, "dnf", "-q", "repoquery", "--repo=" + ",".join(ids), "--latest-limit=1",
                                        f"--arch={platform.machine()},noarch", "--queryformat=%{name}\t%{summary}\n"),
                           capture_output=True, text=True, check=False)
        rows = [line.split("\t", 1) for line in r.stdout.splitlines() if "\t" in line]
    else:
        # Ubuntu keeps each source's package list compressed, named after its address, one per processor type.
        marks = [re.sub(r"^\w+://", "", url).rstrip("/").replace("/", "_") + "_" for url, _name, on in sources if on]
        arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
        new = [f for f in apt_lists(box) if any(os.path.basename(f).startswith(m) for m in marks) and
               re.search(rf"_binary-({arch}|all)_Packages(\.\w+)?$", f)]
        rows = []
        if new:
            r = subprocess.run(boxes.in_box(box, "sh", "-c", "for f in " + " ".join(shlex.quote(f) for f in new) +
                                            "; do /usr/lib/apt/apt-helper cat-file \"$f\"; done | "
                                            "grep -E '^(Package|Description):'"), capture_output=True, text=True,
                               check=False)
            for line in r.stdout.splitlines():
                if line.startswith("Package:"):
                    rows.append([line.split(":", 1)[1].strip(), ""])
                elif line.startswith("Description:") and rows and not rows[-1][1]:
                    rows[-1][1] = line.split(":", 1)[1].strip()
    seen, out = set(), []
    for raw, summary in sorted(rows, key=lambda r: r[0].lower()):
        n = raw.strip()
        if n and n not in seen and not re.search(r"-(devel|dev|debuginfo|debugsource|dbg|doc|docs)$", n):
            seen.add(n)
            out.append((n, summary.strip()))
    return out


def apt_lists(box):
    r = subprocess.run(boxes.in_box(box, "sh", "-c", "ls -d /var/lib/apt/lists/*_Packages* 2>/dev/null"),
                       capture_output=True, text=True, check=False)
    return r.stdout.split()


def confirm_source(pkg, info):
    """Ask to add the download source, and make the box first if it is new; False when it stops there."""
    box = common.BOXES[pkg.kind]
    names = [n for sid, n, on in info["sources"] if on] or [pkg.name]
    shown = "\n".join("  - " + n for n in names[:6])
    new_box = not boxes.box_exists(box["name"])
    text = _("{filename} has no app in it. It adds a place to download apps from:\n{sources}\n\n"
             "Add it: adds it to the {label}, then you pick an app from it. Apps from it update "
             "automatically.").format(filename=pkg.path.name, sources=shown, label=_(box["label"]))
    size = None
    if new_box:
        intro, size = boxes.first_time(pkg.kind)
        text += "\n\n" + intro
    if ask(text, ok=_("Set up and add it") if new_box else _("Add it")) != "ok":
        return False
    return not new_box or (boxes.room_for(boxes.setup_need(size)) and boxes.setup_box(pkg.kind, size))


def add_source(pkg, info, title):
    """Put the package that adds the source in its box; None when it worked, else the exit code."""
    box = common.BOXES[pkg.kind]
    have = next((r for r in app_list.load() if r["where"] == box["name"] and r["package"] == pkg.name), None)
    if not have and targets.box_install(pkg, info, title, quiet=True) != 0:
        return windows.failed(_("Adding the download source {name}").format(name=pkg.name))
    if pkg.kind == "deb" and not windows.run_steps(_("Getting the list of apps from the new download source."),
                                                   [boxes.in_box(box["name"], "sudo", "apt-get", "update")]):
        return windows.failed(_("Reading the download source {name}").format(name=pkg.name))
    return None


def pick_source_app(pkg, info):
    """The name of the app the person picks from the new source; None when there is none to pick."""
    windows.BUSY.write_text(_("Reading the list of apps from the new download source"))
    apps = source_packages(pkg.kind, common.BOXES[pkg.kind]["name"], info["sources"])
    if not apps:
        say(_("The download source was added, but it has no apps to show right now. Check your internet "
              "connection, then open {filename} again.").format(filename=pkg.path.name), "warning")
        return None
    i = pick_from_list(_("Which app do you want? Start typing its name."), [_("App"), _("About it")],
                       [list(a) for a in apps])
    if i is None:
        say(_("The download source stays. Open {filename} again to pick an app, or remove it in Wheelhouse, "
              "Apps, Remove apps.").format(filename=pkg.path.name))
        return None
    return apps[i][0]


def download_and_install(pkg, name, install):
    """Download the app from the source into the cache and install() it; says why when the download fails."""
    folder = FROM_SOURCE / pkg.kind
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    cmd = ["dnf", "-q", "download", f"--destdir={folder}", name] if pkg.kind == "rpm" else \
        ["sh", "-c", f"cd {shlex.quote(str(folder))} && apt-get download {shlex.quote(name)}"]
    if not windows.run_steps(_("Downloading {name}.").format(name=name),
                             [boxes.in_box(common.BOXES[pkg.kind]["name"], *cmd)]):
        return windows.failed(_("Downloading {name}").format(name=name))
    files = sorted(folder.glob("*.rpm" if pkg.kind == "rpm" else "*.deb"))
    if not files:
        return windows.failed(_("Downloading {name}").format(name=name),
                              reason=_("{name} could not be downloaded from the source.").format(name=name))
    # keep the file where Repair can find it again, like any installed file
    keep = common.CACHE / files[0].name
    shutil.move(str(files[0]), keep)
    common.SOURCED.add(name)
    return install(str(keep))


def install_source(pkg, info, install):
    """A package that only adds a download source: add it to the box, then pick an app from it and install() it."""
    title = _("{name} (download source)").format(name=pkg.name)
    if not confirm_source(pkg, info):
        return 1
    failure = add_source(pkg, info, title)
    if failure is not None:
        return failure
    name = pick_source_app(pkg, info)
    if name is None:
        return 0
    return download_and_install(pkg, name, install)
