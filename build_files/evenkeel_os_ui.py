"""Windows, notices, buttons, program answers and disk sizes shared by every EvenKeelOS tool."""

import gettext
import html
import importlib.machinery
import importlib.util
import json
import locale
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

GUI = bool(shutil.which("zenity")) and bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY"))
# Started from Wheelhouse: windows show inside it, through the same options and answers as zenity's.
IN_PANEL = bool(os.environ.get("EVENKEEL_OS_PANEL"))
DIALOGS = "/usr/libexec/evenkeel-os-dialog" if IN_PANEL else "zenity"
# For apps and file windows a tool opens: what they start later opens its own windows, not Wheelhouse's.
LAUNCH_ENV = {k: v for k, v in os.environ.items() if k != "EVENKEEL_OS_PANEL"}
PACKAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,127}")      # what the root helpers take as a package name
MB_PER_GB = 1000
SECONDS_PER_DAY = 86400
FIRST_PRINTABLE = 32
DELETE = 127
DIALOG_WIDTH = 520
LIST_HEIGHT = 420
TEXT_SIZE = ["org.gnome.desktop.interface", "text-scaling-factor"]
# A window grown with the text takes at most this share of the smallest screen; with none to measure, this size.
SCREEN_SHARE = 0.9
NO_SCREEN_ROOM = (1200, 640)

_translation = gettext.translation("evenkeel-os", fallback=True)
_ = _translation.gettext
ngettext = _translation.ngettext
pgettext = _translation.pgettext


try:
    TIME_LOCALE = locale.setlocale(locale.LC_TIME, "")
    locale.setlocale(locale.LC_NUMERIC, "")
except locale.Error:
    TIME_LOCALE = locale.setlocale(locale.LC_TIME, "C")     # a region the system has no data for: English
# Date patterns follow the Formats region in Settings, like the month and day names they hold.
_dates = gettext.translation("evenkeel-os", languages=[TIME_LOCALE], fallback=True).gettext
HAS_AM_PM = bool(time.strftime("%p", time.struct_time((2000, 1, 1, 13, 0, 0, 5, 1, -1))))


def answer(cmd, timeout=20, **kw):
    """A program's result (subprocess.CompletedProcess), or None when it is missing or hangs."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False, **kw)
    except (OSError, subprocess.TimeoutExpired):
        return None


def clock_24h():
    """Whether the clock in Settings is set to 24-hour (as the top bar shows it)."""
    r = answer(["gsettings", "get", "org.gnome.desktop.interface", "clock-format"])
    return not r or r.stdout.strip() != "'12h'"


def date_text(t, with_time=False):
    """A date (a time.struct_time) in the person's language and order, with the time if asked."""
    if not with_time:
        # Translators: a date: month and day ("November 26"). Uses strftime codes.
        fmt = _dates("%B %-d")
    elif clock_24h() or not HAS_AM_PM:     # a region with no AM/PM words writes times as 24-hour
        # Translators: a date and a 24-hour time ("November 26, 19:02"). Uses strftime codes.
        fmt = _dates("%B %-d, %H:%M")
    else:
        # Translators: a date and a 12-hour time ("November 26, 7:02 PM"). Uses strftime codes.
        fmt = _dates("%B %-d, %-I:%M %p")
    return time.strftime(fmt, t)


def time_format():
    """How a time of day is written: 24-hour, as the clock in Settings is set, or with AM/PM (a strftime format)."""
    return "%H:%M" if clock_24h() or not HAS_AM_PM else "%-I:%M %p"


def has_control_characters(text):
    return any(ord(c) < FIRST_PRINTABLE or ord(c) == DELETE for c in text)


def day_text(seconds):
    """A day (seconds since 1970) with its weekday, in the person's language and order."""
    # Translators: a weekday and date ("Thursday, November 26"). Uses strftime codes.
    return time.strftime(_dates("%A, %B %-d"), time.localtime(seconds))


class ProgramLoader(importlib.machinery.SourceFileLoader):
    """Loads a program file with no .py ending as a module, and never writes a cache next to it."""

    def set_data(self, path, data, *, _mode=0o666):
        return None


def load_program(path, name):
    """A program file (like /usr/bin/evenkeel-os-tools), loaded as a module."""
    loader = ProgramLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def N_(text):
    """Marks text to translate where it is written down; _() translates it where it is shown."""
    return text


def NC_(_context, text):
    """N_() for a word that needs a context to be translated right; pgettext(context, text) translates it."""
    return text


TITLE = ""      # set by each program
ICON = ""


def text_scale():
    """How many times the normal size text is set to, in Settings or Wheelhouse; 1.0 for normal or smaller."""
    r = answer(["gsettings", "get", *TEXT_SIZE])
    try:
        return max(float(r.stdout), 1.0) if r and r.returncode == 0 else 1.0
    except ValueError:
        return 1.0


def screen_room(gdk=None):
    """The most a window may take, (width, height): a share of the smallest screen GTK (gdk) has."""
    display = gdk.Display.get_default() if gdk else None
    monitors = display.get_monitors() if display else None
    sizes = [monitors.get_item(i).get_geometry() for i in range(monitors.get_n_items() if monitors else 0)]
    if not sizes:
        return NO_SCREEN_ROOM
    return int(min(g.width for g in sizes) * SCREEN_SHARE), int(min(g.height for g in sizes) * SCREEN_SHARE)


def grown(width, height, gdk=None):
    """A window's normal (width, height) grown with the text size, within the screen but never below normal."""
    scale = text_scale()
    if scale == 1.0:
        return width, height
    room_width, room_height = screen_room(gdk)
    return (max(width, min(round(width * scale), room_width)),
            max(height, min(round(height * scale), room_height)))


def zenity(*args, stdin=None, title=None, width=DIALOG_WIDTH):
    width = grown(width, 0)[0]
    return subprocess.run([DIALOGS, f"--title={title or TITLE}", f"--width={width}", *args], input=stdin,
                          capture_output=True, text=True, check=False)


def progress(text, pulsate=True, cancel=False, title=None):
    """A progress window to feed() and finish(); pulsate when there is no percentage to show."""
    return subprocess.Popen([DIALOGS, f"--title={title or TITLE}", f"--width={grown(DIALOG_WIDTH, 0)[0]}", "--progress",
                             "--auto-close", *(["--pulsate"] if pulsate else []), *([] if cancel else ["--no-cancel"]),
                             f"--text={html.escape(text)}"], stdin=subprocess.PIPE, text=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(text):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", f"--app-name={TITLE}", f"--icon={ICON}", TITLE, text], capture_output=True,
                       check=False)


def say(text, kind="info", title=None):
    if GUI:
        zenity(f"--{kind}", "--no-markup", f"--text={text}", title=title)
    else:
        print(text)


def ask(text, ok=None, cancel=None, extra=None, title=None):
    """'ok', 'extra' or None."""
    ok, cancel = ok or _("Yes"), cancel or _("Cancel")
    if GUI:
        args = ["--question", "--no-markup", f"--text={text}", f"--ok-label={ok}", f"--cancel-label={cancel}"]
        if extra:
            args.append(f"--extra-button={extra}")
        r = zenity(*args, title=title)
        if r.returncode == 0:
            return "ok"
        return "extra" if extra and r.stdout.strip() == extra else None
    print(text)
    print(f"  1) {ok}" + (f"\n  2) {extra}" if extra else "") + f"\n  Enter) {cancel}")
    try:
        return {"1": "ok", "2": "extra" if extra else None}.get(input("> ").strip())
    except EOFError:
        return None


def ask_default_no(text, ok, cancel, title=None):
    """'ok' or None, with Enter on the cancel button: for a choice that stays off unless it's picked."""
    if GUI:
        r = zenity("--question", "--no-markup", "--default-cancel", f"--text={text}", f"--ok-label={ok}",
                   f"--cancel-label={cancel}", title=title)
        return "ok" if r.returncode == 0 else None
    return ask(text, ok, cancel, title=title)


def feed(bar, *lines):
    """Send lines to a zenity progress window; False once the person has closed it."""
    try:
        bar.stdin.write("".join(line + "\n" for line in lines))
        bar.stdin.flush()
        return True
    except BrokenPipeError:
        return False


def finish(bar):
    """Fill a zenity progress window and wait for it to close; nothing to do for None (no desktop)."""
    if bar is None:
        return
    if bar.poll() is None and feed(bar, "100"):
        bar.stdin.close()
    bar.wait()


def pick_from_list(text, columns, rows, width=DIALOG_WIDTH, height=LIST_HEIGHT):
    """Pick one row; its index or None."""
    if not rows:
        return None
    if GUI:
        # column 1 (hidden) is the row's index, printed back when it is picked
        args = ["--list", f"--text={text}", f"--height={grown(0, height)[1]}", "--print-column=1", "--hide-column=1",
                "--column=n", *[f"--column={c}" for c in columns]]
        cells = []
        for i, row in enumerate(rows):
            cells += [str(i), *row]
        r = zenity(*args, stdin="\n".join(cells) + "\n", width=width)
        out = r.stdout.strip().split("|")[0]
        return int(out) if r.returncode == 0 and out.isdigit() else None
    print(text)
    for i, row in enumerate(rows, 1):
        print(f"  {i}) " + "   ".join(row))
    try:
        n = input("> ").strip()
    except EOFError:
        return None
    return int(n) - 1 if n.isdigit() and 0 < int(n) <= len(rows) else None


def offer_restart(text, rest=""):
    """text: what happened; rest: what comes after the restart."""
    text += "\n\n" + _("Recommended: Restart now. Or Later, if you're in the middle of something.")
    if rest:
        text += "\n\n" + rest
    if ask(text, ok=_("Restart now"), cancel=_("Later")) == "ok" and \
            subprocess.run(["systemctl", "reboot"], check=False).returncode != 0:
        say(_("The computer didn't restart. Save your work and restart it yourself."), "warning")


def human(mb):
    """'450 MB' or '1.2 GB', in the person's language and region ('1,2 Go' in French)."""
    if mb >= MB_PER_GB:
        # Translators: a size in gigabytes ("1.2 GB"); {n} is the number.
        return _("{n} GB").format(n=locale.format_string("%.1f", mb / MB_PER_GB))
    # Translators: a size in megabytes ("450 MB"); {n} is the number.
    return _("{n} MB").format(n=math.ceil(mb))


def user_folder(kind):
    """A person's own folder under the name their language gives it: "DOWNLOAD" is ~/Téléchargements in French."""
    r = answer(["xdg-user-dir", kind])
    return Path(r.stdout.strip() if r and r.stdout.strip() else Path.home())


def icon_button(icon, tooltip, label, clicked, sensitive=True):
    """A small flat button showing only an icon; label says what it does to a screen reader."""
    from gi.repository import Gtk      # noqa: PLC0415  # only Wheelhouse's window, which loaded GTK 4 already, uses it
    b = Gtk.Button(icon_name=icon, tooltip_text=tooltip, valign=Gtk.Align.CENTER, css_classes=["flat"],
                   sensitive=sensitive)
    b.update_property([Gtk.AccessibleProperty.LABEL], [label])
    b.connect("clicked", lambda *_args: clicked())
    return b


def short_home(path):
    """A path with the home folder written as ~, as people see it in Files."""
    path, home = str(path), str(Path.home())
    return "~" + path[len(home):] if path == home or path.startswith(home + "/") else path


def free_mb(where=None):
    try:
        return shutil.disk_usage(where or Path.home()).free // 1_000_000
    except OSError:
        return None


def fail(msg, code=1):
    """For a helper: say why (the window that started it shows it), then stop."""
    print(msg)
    sys.exit(code)


def require_root(code=1):
    """For a helper: stop unless it runs as root (started through polkit)."""
    if os.geteuid() != 0:
        fail("This helper runs as root, through polkit.", code)


def usage(doc):
    """For a helper: print the usage lines of its help text; the exit code for arguments it doesn't take."""
    print(doc.split("\n\n")[1])
    return 2


def write_file(path, text):
    """Replace a file in one step, so a crash or power cut never leaves half of it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part_file = path.with_name(f".{path.name}.tmp")
    part_file.write_text(text)
    part_file.chmod(0o644)
    os.replace(part_file, path)


def launch(cmd):
    """Start an app on its own, as if from Show Apps: it outlives this tool and opens its own windows."""
    subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=LAUNCH_ENV)


def first_line(path):
    """A file's first line, or "" when it can't be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.readline()
    except OSError:
        return ""


def save_json(path, data):
    write_file(path, json.dumps(data, indent=1) + "\n")
