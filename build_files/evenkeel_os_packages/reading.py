"""Reading an .rpm or .deb, and working out what it needs."""
import io
import os
import platform
import re
import subprocess
import tarfile
from pathlib import Path
from evenkeel_os_ui import _, N_, load_program
from evenkeel_os_packages import common, update_notes

AR_HEADER_SIZE = 60


class Package:
    def __init__(self, path):
        self.path = Path(path)
        self.kind = ""            # rpm or deb
        self.name = self.version = self.arch = self.nevra = ""
        self.files = []           # normalized paths (/usr/..., no ./)
        self.texts = {}           # path -> text, for udev rules and desktop files
        self.depends = ""         # requirements, as one lowercase string
        self.scripts = ""         # install scripts, as one lowercase string
        self.vendor = ""          # rpm Vendor or deb Maintainer, to name the maker
        self.evr = ""             # rpm epoch:version-release, or the deb version


# What a package needs that a box can't give, in words people see.
NEEDS = {
    "driver": N_("a driver (kernel module)"),
    "firmware": N_("device firmware"),
    "printer": N_("a printer driver"),
    "scanner": N_("a scanner driver"),
    "login": N_("login or security settings"),
    "network": N_("a network or VPN plugin for the system"),
    "service": N_("a background service that starts with the computer"),
    "needed_service": N_("a background service the app needs, which cannot run in a box"),
    "user_service": N_("a background service for your account (in a box it does not start)"),
    "programrules": N_("a hardware rule that runs a program"),
}


def norm(p):
    p = "/" + p.lstrip("./").lstrip("/") if p not in (".", "./") else "/"
    for old, new in (("/lib/", "/usr/lib/"), ("/lib64/", "/usr/lib64/"), ("/bin/", "/usr/bin/"),
                     ("/sbin/", "/usr/sbin/")):
        if p.startswith(old):
            p = new + p[len(old):]
    return p.rstrip("/") or "/"


def wanted_text(p):
    base = os.path.basename(p)
    return (p.endswith(".rules") and "/udev/rules.d/" in p) \
        or p.endswith((".desktop", ".metainfo.xml", ".appdata.xml")) \
        or bool(update_notes.REPO_FILE.match(p)) \
        or base in ("Makefile", "Kbuild") or \
        p.startswith(("/usr/lib/systemd/system-preset/", "/usr/lib/systemd/user-preset/")) or \
        (p.startswith("/usr/share/polkit-1/actions/") and p.endswith(".policy"))


def read_tar(pkg, fileobj, mode):
    links = {}
    with tarfile.open(fileobj=fileobj, mode=mode) as tar:
        for m in tar:
            p = norm(m.name)
            if m.isdir():
                continue
            pkg.files.append(p)
            if m.issym():
                links[p] = m.linkname
            elif m.isfile() and wanted_text(p) and m.size < 256 * 1024:
                pkg.texts[p] = tar.extractfile(m).read().decode("utf-8", "replace")
    # a launcher or rule that is a link to a file elsewhere in the package (Discord does this)
    for p, target in links.items():
        if wanted_text(p):
            real = target if target.startswith("/") else os.path.normpath(os.path.join(os.path.dirname(p), target))
            if norm(real) in pkg.texts:
                pkg.texts[p] = pkg.texts[norm(real)]


def read_rpm(pkg):
    def q(*args):
        r = subprocess.run(["rpm", "-qp", "--nosignature", "--nodigest", *args, str(pkg.path)],
                           capture_output=True, text=True, check=False)
        if r.returncode != 0:
            raise ValueError(r.stderr.strip() or _("rpm could not read it"))
        return r.stdout
    info = q("--qf", "%{NAME}\n%{VERSION}-%{RELEASE}\n%{ARCH}\n%{VENDOR}\n%{EPOCHNUM}\n").split("\n")
    pkg.kind, pkg.name, pkg.version, pkg.arch, pkg.vendor = "rpm", info[0], info[1], info[2], info[3]
    pkg.evr = f"{info[4] or 0}:{pkg.version}"
    pkg.nevra = f"{pkg.name}-{pkg.version}.{pkg.arch}"
    pkg.depends = q("--requires").lower()
    pkg.scripts = q("--scripts").lower()
    with open(pkg.path, "rb") as f:
        proc = subprocess.Popen(["rpm2archive", "-n", "-"], stdin=f, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        read_tar(pkg, proc.stdout, "r|")
        proc.stdout.read()      # the archive's end padding, so rpm2archive can finish writing
        proc.stdout.close()
        problem = proc.stderr.read().decode(errors="replace").strip()
        if proc.wait() != 0:
            raise ValueError(problem or _("rpm could not read it"))


def deb_parts(path):
    """The control archive and the data archive inside a .deb, as bytes."""
    data = control = None
    with open(path, "rb") as f:
        if f.read(8) != b"!<arch>\n":
            raise ValueError(_("it is not a .deb package"))
        while True:
            head = f.read(AR_HEADER_SIZE)
            if len(head) < AR_HEADER_SIZE:
                break
            name = head[:16].decode().strip().rstrip("/")
            size = int(head[48:58].decode().strip())
            body = f.read(size)
            if size % 2:
                f.read(1)
            if name.startswith("control.tar"):
                control = body
            elif name.startswith("data.tar"):
                data = body
    if control is None or data is None:
        raise ValueError(_("the .deb is incomplete"))
    return control, data


def deb_control(control):
    """(fields, install scripts) from a .deb's control archive; field names are lowercase."""
    fields, scripts = {}, []
    with tarfile.open(fileobj=io.BytesIO(control), mode="r:*") as tar:
        for m in tar:
            base = os.path.basename(m.name)
            if not m.isfile():
                continue
            text = tar.extractfile(m).read().decode("utf-8", "replace")
            if base == "control":
                for k, v in re.findall(r"^([A-Za-z-]+):[ \t]*(.*(?:\n[ \t].*)*)", text, re.M):
                    fields[k.lower()] = v
            elif base in ("preinst", "postinst", "prerm", "postrm"):
                scripts.append(text)
    return fields, scripts


def read_deb(pkg):
    control, data = deb_parts(pkg.path)
    fields, scripts = deb_control(control)
    pkg.kind = "deb"
    pkg.name = fields.get("package", "").strip()
    pkg.version = fields.get("version", "").strip()
    pkg.arch = fields.get("architecture", "").strip()
    pkg.vendor = fields.get("maintainer", "").strip()
    pkg.evr = pkg.version
    pkg.depends = " ".join(fields.get(k, "") for k in ("depends", "pre-depends")).lower()
    pkg.scripts = "\n".join(scripts).lower()
    read_tar(pkg, io.BytesIO(data), "r:*")
    if not pkg.name:
        raise ValueError(_("the .deb has no package name"))


def read_package(path):
    pkg = Package(path)
    with open(path, "rb") as f:
        magic = f.read(8)
    if magic.startswith(b"\xed\xab\xee\xdb"):
        read_rpm(pkg)
    elif magic == b"!<arch>\n":
        read_deb(pkg)
    else:
        raise ValueError(_("it is not an .rpm or .deb package"))
    return pkg


def desktop_entry(text):
    """(visible, name) for a .desktop file."""
    sect, fields = None, {}
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            sect = line
        elif sect == "[Desktop Entry]" and "=" in line:
            k, v = line.split("=", 1)
            fields.setdefault(k.strip(), v.strip())
    visible = fields.get("Type", "Application") == "Application" and \
        fields.get("NoDisplay", "").lower() != "true" and fields.get("Hidden", "").lower() != "true"
    return visible, fields.get("Name", "")


# The hardware-rules helper's own test, so a rule offered here is one it takes.
rule_runs_program = load_program(common.HWRULES, "hwrules").runs_program


# Printer description, filter or driver files, not docs or examples; ADDS_PRINTER matches an install script's lpadmin.
PRINTER_FILE = re.compile(r"\.ppd(\.gz|\.bz2)?$|/cups/(lib/)?(filter|backend)/[^/]+$|/lpd/[^/]*filter[^/]*$|"
                          r"/cupswrapper/[^/]+$|/[^/]*printfilter[^/]*$|/(cups|ppds?)/.*\.drv(\.gz)?$", re.I)
NOT_PRINTER = re.compile(r"/(doc|docs|examples?|samples?)/", re.I)
ADDS_PRINTER = re.compile(r"^\s*(?!#)(.*[\s;|&(/])?lpadmin\s(.*\s)?-p\s", re.M)


def starts(p, *prefixes):
    return any(p.startswith(x) for x in prefixes)


def is_driver_file(p):
    return starts(p, "/usr/lib/modules/", "/usr/src/akmods/", "/etc/modprobe.d/", "/usr/lib/modprobe.d/",
                  "/etc/modules-load.d/", "/usr/lib/modules-load.d/", "/etc/dkms/") \
        or re.search(r"\.ko(\.(xz|zst|gz))?$", p) or (p.startswith("/usr/src/") and p.endswith("/dkms.conf"))


def is_printer_file(p):
    """Printer drivers by what they hold, in any folder: makers like Epson and Lexmark use /opt or /usr/local."""
    return starts(p, "/usr/lib/cups/", "/usr/share/cups/model/", "/usr/share/cups/drv/", "/usr/share/ppd/") \
        or (PRINTER_FILE.search(p) and not NOT_PRINTER.search(p))


def is_scanner_file(p):
    return starts(p, "/etc/sane.d/") or re.match(r"/usr/lib(64)?/(x86_64-linux-gnu/)?sane/", p)


def is_login_file(p):
    return starts(p, "/etc/pam.d/", "/usr/lib/pam.d/", "/etc/security/", "/etc/sudoers.d/", "/etc/selinux/",
                  "/usr/share/selinux/") or re.match(r"/usr/lib(64)?/(x86_64-linux-gnu/)?security/", p)


def system_unit(p):
    return starts(p, "/usr/lib/systemd/system/", "/etc/systemd/system/") and re.search(
        r"\.(service|socket|timer|path)$", p)


def is_service_file(p):
    return system_unit(p) or starts(p, "/etc/init.d/", "/usr/share/dbus-1/system-services/",
                                    "/usr/share/dbus-1/system.d/", "/etc/dbus-1/system.d/")


# What a package's files can hold that a box can't give: (key in NEEDS or in the notes, test for one file).
FILE_TESTS = (
    ("driver", is_driver_file),
    ("firmware", lambda p: p.startswith("/usr/lib/firmware/")),
    ("printer", is_printer_file),
    ("scanner", is_scanner_file),
    ("login", is_login_file),
    ("network", lambda p: starts(p, "/usr/lib/NetworkManager/", "/usr/lib64/NetworkManager/",
                                 "/etc/NetworkManager/", "/usr/lib/firewalld/", "/etc/firewalld/")),
    ("service", is_service_file),
    ("settings", lambda p: starts(p, "/usr/lib/sysctl.d/", "/etc/sysctl.d/", "/usr/lib/udev/hwdb.d/",
                                  "/etc/udev/hwdb.d/")),
    ("admin", lambda p: starts(p, "/usr/share/polkit-1/", "/etc/polkit-1/")),
)
BOX_BLOCKERS = ("driver", "firmware", "printer", "scanner", "login", "network")
SOFT_NOTES = (("settings", N_("system settings (these will not apply)")),
              ("admin", N_("parts that need administrator rights (these may not work)")))
DOCS = ("/usr/share/doc/", "/usr/share/licenses/", "/usr/share/man/", "/usr/share/metainfo/",
        "/usr/share/appdata/", "/usr/lib/.build-id/", "/usr/share/lintian/")
# a download source (a repository) and its signing key
KEYS = ("/etc/pki/rpm-gpg/", "/usr/share/distribution-gpg-keys/", "/etc/apt/trusted.gpg.d/", "/etc/apt/keyrings/",
        "/usr/share/keyrings/", "/etc/debsig/", "/usr/share/debsig/")
ROOT_EXEC = re.compile(r"(?m)^Exec=\s*(\S*/)?(pkexec|sudo|gksu|gksudo|kdesu|su-to-root)\b")


def visible_apps(pkg):
    """{desktop file: app name} for the launchers the package puts in Show Apps."""
    apps = {}
    for p in pkg.files:
        if p.startswith("/usr/share/applications/") and p.endswith(".desktop") and p in pkg.texts:
            visible, name = desktop_entry(pkg.texts[p])
            if visible:
                apps[p] = name or os.path.basename(p)[:-8]
    return apps


def udev_rules(pkg):
    """(safe rules as {file: text}, the files of rules that run a program)."""
    rules = {p: pkg.texts.get(p, "") for p in pkg.files if "/udev/rules.d/" in p and p.endswith(".rules")}
    safe_rules = {p: t for p, t in rules.items() if t and not rule_runs_program(t)}
    return safe_rules, [p for p in rules if p not in safe_rules]


def user_services(files):
    return [os.path.basename(p) for p in files if p.startswith("/usr/lib/systemd/user/") and p.endswith(".service")]


def script_line_starts(line, units, user_units):
    """(starts a service, enables one itself) for one line of an install script."""
    user = bool(re.search(r"--user\b|--global\b", line))
    if re.search(r"\bsystemctl\b.*\b(enable|start|restart|reenable)\b", line):
        if (units and not user) or (user_units and user):
            return True, not user and bool(re.search(r"\b(enable|reenable)\b", line))
    elif user and user_units and re.search(r"\bsystemctl\b.*\bdaemon-reload\b", line):
        return True, False      # reload so its own service can start (Docker Desktop)
    return False, False


def services_turned_on(pkg, user_units):
    """(a service is turned on, the script itself enables one); the second is ignored by this system."""
    # Services the package's install script turns on are needed; preset ones are optional.
    units = [os.path.basename(p) for p in pkg.files if system_unit(p) or p.startswith("/etc/init.d/")]
    presets = "\n".join(t for p, t in pkg.texts.items() if "/systemd/system-preset/" in p)
    lines = [raw.strip() for raw in pkg.scripts.splitlines() if not raw.strip().startswith("#")]
    effects = [script_line_starts(line, units, user_units) for line in lines]
    turned_on = any(on for on, _itself in effects) or bool(re.search(r"^\s*enable\s", presets, re.M))
    return turned_on, any(itself for _on, itself in effects)


def driver_built_on_install(pkg):
    """Whether the dependencies, a kernel module makefile or the install script show a driver is built."""
    # driver source built when the package is installed (VirtualBox does this): a kernel module makefile
    return bool(re.search(r"(^|[\s,(])(dkms|akmods|kernel-devel|linux-headers[\w.-]*)([\s,()]|$)", pkg.depends)) \
        or any(t for p, t in pkg.texts.items() if os.path.basename(p) in ("Makefile", "Kbuild") and "obj-m" in t) \
        or bool(re.search(r"(^|[\s;|&(])(modprobe|insmod|depmod|dkms)\s", pkg.scripts))


def parts_found(pkg, turned_on, user_units, has_program_rules):
    """The kinds of parts the package has that a box can't give, as keys."""
    found = {key for key, test in FILE_TESTS if any(test(p) for p in pkg.files)}
    if driver_built_on_install(pkg):
        found.add("driver")
    if ADDS_PRINTER.search(pkg.scripts):
        found.add("printer")
    if turned_on:
        found.add("needed_service")
    elif user_units:
        found.add("user_service")
    if has_program_rules:
        found.add("programrules")
    return found


def sort_findings(found, apps):
    """(parts that stop a box install, parts of it that won't work in a box), in words people see."""
    blocking = [NEEDS[k] for k in BOX_BLOCKERS if k in found]
    notes = []
    flexible = notes if apps else blocking
    if "needed_service" in found:
        blocking.append(NEEDS["needed_service"])
    elif "service" in found:
        flexible.append(NEEDS["service"])
    if "user_service" in found:
        notes.append(NEEDS["user_service"])
    if "programrules" in found:
        flexible.append(NEEDS["programrules"])
    notes += [text for key, text in SOFT_NOTES if key in found]
    return blocking, notes


def runs_as_root(pkg, apps):
    """Whether an app runs as root (pkexec or sudo), which can't work in a box."""
    own = set(pkg.files)
    root_programs = [m for p, t in pkg.texts.items() if p.startswith("/usr/share/polkit-1/actions/")
                     for m in re.findall(r"org\.freedesktop\.policykit\.exec\.path\">\s*([^<\s]+)", t)
                     if norm(m) in own]
    root_launch = any(ROOT_EXEC.search(pkg.texts.get(p, "")) for p in apps)
    return bool(apps) and bool(root_programs or root_launch)


def app_title(pkg, apps):
    """One app: its own name; several: the package name, capitalized like an app's."""
    if len(apps) == 1:
        return next(iter(apps.values()))
    if apps:
        return pkg.name.capitalize()
    return pkg.name


def classify(pkg):
    """What the package has that a box cannot provide, in plain words."""
    files = pkg.files
    apps = visible_apps(pkg)
    safe_rules, program_rules = udev_rules(pkg)
    user_units = user_services(files)
    turned_on, script_on = services_turned_on(pkg, user_units)
    blocking, notes = sort_findings(parts_found(pkg, turned_on, user_units, bool(program_rules)), apps)
    rules_only = bool(safe_rules) and not blocking and all(p in safe_rules or starts(p, *DOCS) for p in files)
    repo_files = {p: t for p, t in pkg.texts.items() if update_notes.REPO_FILE.match(p)}
    # a package that only adds a download source (a repository) and its signing key, and no app
    source_only = bool(repo_files) and not blocking and \
        all(update_notes.REPO_FILE.match(p) or starts(p, *KEYS, *DOCS) for p in files)
    return {"apps": apps, "bins": sorted(p for p in files if re.match(r"/usr/bin/[^/]+$", p))[:10],
            "safe_rules": safe_rules, "blocking": blocking, "notes": notes,
            "rules_only": rules_only, "source_only": source_only,
            "needs_root": runs_as_root(pkg, apps), "turns_on": script_on,
            "sources": source_names(repo_files, pkg.kind),
            "title": app_title(pkg, apps)}


def source_names(repo_files, kind):
    """The download sources a package adds: [(id, name, enabled)], from its .repo, .list or .sources files."""
    out = []
    for p, text in repo_files.items():
        if kind == "rpm" and p.endswith(".repo"):
            for m in re.finditer(r"^\[([^\]]+)\]\s*\n((?:(?!\[).*\n?)*)", text, re.M):
                body = m.group(2)
                name = re.search(r"^name\s*=\s*(.*)$", body, re.M)
                on = re.search(r"^enabled\s*=\s*(\S+)", body, re.M)
                out.append((m.group(1).strip(), (name.group(1).strip() if name else m.group(1)).replace(
                    "$releasever", common.fedora_version()).replace("$basearch", platform.machine()),
                    not on or on.group(1) not in ("0", "false", "no")))
        else:
            for m in re.finditer(r"^\s*deb\s+(?:\[[^\]]*\]\s+)?(\S+)|^URIs:\s*(\S+)", text, re.M):
                url = m.group(1) or m.group(2)
                out.append((url, re.sub(r"^\w+://", "", url).split("/")[0], True))
    return out
