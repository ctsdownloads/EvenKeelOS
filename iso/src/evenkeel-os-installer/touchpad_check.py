"""The touchpad steps after the test: left click, right click and scrolling, sensed by libinput as GNOME sets it up."""
import json

from gi.repository import Gio, GLib, Gtk

import fitcheck
import touchpad_picture
from i18n import N_, _

HELPER = ["pkexec", "/usr/libexec/evenkeel-os-touchpad-test"]       # as root: only root can read the touchpad
TOUCHPAD_SETTINGS, MOUSE_SETTINGS = "org.gnome.desktop.peripherals.touchpad", "org.gnome.desktop.peripherals.mouse"
TWO_FINGERS, THREE_FINGERS = 2, 3   # fingers a tap needs: a touchpad that senses fewer at once can't do it
PAUSE = 1500                    # milliseconds "Sensed. It works." shows before the next step
LEFT, RIGHT, SCROLLING = N_("Left click"), N_("Right click"), N_("Scrolling")
PARTS = (LEFT, RIGHT, SCROLLING)
WAITING = N_("Waiting. Nothing sensed from the touchpad yet.")
FEELS = N_("The touchpad feels your finger.")
WORKS = N_("Sensed. It works.")
OTHER = {"left": N_("That was a left click, not what this step asks for."),
         "right": N_("That was a right click, not what this step asks for."),
         "middle": N_("That was a middle click, not what this step asks for."),
         "scroll": N_("That was scrolling, not what this step asks for.")}
MOUSE_OFF = N_("The touchpad is switched off while a mouse is connected (Disable While a Mouse Is Connected, in "
               "Settings). Unplug the mouse to test the touchpad.")
KEYS = N_("Press the space bar if this isn't working. Press Esc to skip the touchpad test.")
POINTER = N_("Keep the pointer inside this window: a tap or a scroll also does what it would do where the pointer is.")


def arguments(touchpad, mouse):
    """GNOME's touchpad settings, as the helper's key=value arguments."""
    def on(key):
        return "on" if touchpad.get_boolean(key) else "off"
    hand = touchpad.get_string("left-handed")       # "mouse": the touchpad follows the mouse's primary button
    left_handed = mouse.get_boolean("left-handed") if hand == "mouse" else hand == "left"
    return [f"tap={on('tap-to-click')}", f"tap-map={touchpad.get_string('tap-button-map')}",
            f"drag={on('tap-and-drag')}", f"click={touchpad.get_string('click-method')}",
            f"two-finger={on('two-finger-scrolling-enabled')}", f"edge={on('edge-scrolling-enabled')}",
            f"left-handed={'on' if left_handed else 'off'}", f"middle={on('middle-click-emulation')}",
            f"send-events={touchpad.get_string('send-events')}"]


def left_step(pad):
    """How to left-click this touchpad: (picture, sentences)."""
    button = "right" if pad["left-handed"] else "left"      # left-handed swaps the buttons below the touchpad
    if pad["tap"]:
        below = N_("Or press the right button below it.") if button == "right" else N_(
            "Or press the left button below it.")
        other = N_("Or press the middle of it down with one finger until it clicks.") if pad["clickpad"] else below
        return "tap1", [N_("Tap the touchpad once with one finger."), other]
    if pad["clickpad"]:
        return "press1", [N_("Press the middle of the touchpad down with one finger until it clicks.")]
    return f"button-{button}", [N_("Press the right button below the touchpad.") if button == "right" else
                                N_("Press the left button below the touchpad.")]


def right_step(pad):
    """How to right-click this touchpad: (picture, sentences), or None when its settings give it no right click."""
    corner = "left" if pad["left-handed"] else "right"      # left-handed swaps the corners, not taps or fingers
    if not pad["clickpad"]:
        press = (f"button-{corner}", N_("Press the right button below the touchpad.") if corner == "right" else
                 N_("Press the left button below the touchpad."),
                 N_("Or press the right button below it.") if corner == "right" else
                 N_("Or press the left button below it."))
    elif pad["click"] == "fingers":
        press = ("press2", N_("Press the touchpad down with two fingers until it clicks."),
                 N_("Or press it down with two fingers until it clicks."))
    elif pad["click"] == "areas":
        press = (f"corner-{corner}", N_("Press down the bottom-right corner of the touchpad until it clicks.")
                 if corner == "right" else N_("Press down the bottom-left corner of the touchpad until it clicks."),
                 N_("Or press down its bottom-right corner until it clicks.") if corner == "right" else
                 N_("Or press down its bottom-left corner until it clicks."))
    else:
        press = None            # no click method: a press is always a left click
    if pad["tap"] and pad["tap-map"] == "lrm" and pad.get("tap-fingers", 0) >= TWO_FINGERS:
        return "tap2", [N_("Tap the touchpad with two fingers at the same time."), *([press[2]] if press else [])]
    return (press[0], [press[1]]) if press else None


def no_right_click(pad):
    """Why there's no right-click step: a three-finger tap (a setting GNOME Settings doesn't show), or none at all."""
    if pad["tap"] and pad["tap-map"] == "lmr" and pad.get("tap-fingers", 0) >= THREE_FINGERS:
        return N_("Not tested: right click is set to a three-finger tap, which this test doesn't ask for.")
    return N_("Not tested: this touchpad's settings give it no right click.")


def no_scrolling(arguments):
    """Why there's no scrolling step: two-finger scrolling on in Settings but this touchpad can't, or both off."""
    if "two-finger=on" in arguments:
        return N_("Not tested: this touchpad can't scroll with two fingers, and edge scrolling is off in Settings.")
    return N_("Not tested: scrolling is switched off in Settings.")


def scroll_step(pad):
    """How to scroll on this touchpad: (picture, sentences), or None when scrolling is switched off."""
    if pad["scroll"] == "two-finger":
        return "slide2", [N_("Put two fingers on the touchpad and slide them up and down.")]
    if pad["scroll"] == "edge":
        return "edge", [N_("Slide one finger up and down along the right edge of the touchpad.")]
    return None


def plan(pad, arguments=()):
    """The steps for this touchpad: (part, what's sensed, picture, sentences), or (part, None, None, reason)."""
    steps = []
    for part, wanted, how, off in (
            (LEFT, "left", left_step(pad), None),
            (RIGHT, "right", right_step(pad), no_right_click(pad)),
            (SCROLLING, "scroll", scroll_step(pad), no_scrolling(arguments))):
        steps.append((part, wanted, *how) if how else (part, None, None, off))
    return steps


def parsed(line):
    """One of the helper's JSON lines, or {} for anything else."""
    try:
        message = json.loads(line)
    except ValueError:
        message = {}
    return message if isinstance(message, dict) else {}


class TouchpadCheck:
    """Asks for each step in box, senses it through the helper, and gives done() the three result lines."""

    def __init__(self, box, after_sleep, done, settings=None):
        self.after_sleep, self.done, self.results = after_sleep, done, []
        self.steps, self.step, self.proc, self.pausing, self.finished, self.mouse = [], 0, None, False, False, False
        self.waiting = False
        self.title = Gtk.Label(xalign=0, wrap=True, css_classes=["title-4"])
        self.picture = touchpad_picture.TouchpadPicture()
        self.how = Gtk.Label(xalign=0, wrap=True, css_classes=["title-3"])
        self.status = Gtk.Label(xalign=0, wrap=True, css_classes=["heading"])
        self.keys = Gtk.Label(label=_(KEYS), xalign=0, wrap=True, css_classes=["dim-label"])
        self.pointer = Gtk.Label(label=_(POINTER), xalign=0, wrap=True, css_classes=["dim-label"])
        for widget in (self.title, self.picture, self.how, self.status, self.pointer, self.keys):
            box.append(widget)
        self.title.set_label(_("Starting the touchpad test."))
        touchpad, mouse = settings or (Gio.Settings(schema_id=TOUCHPAD_SETTINGS),
                                       Gio.Settings(schema_id=MOUSE_SETTINGS))
        self.arguments = arguments(touchpad, mouse)
        if "send-events=disabled" in self.arguments:
            self.stop_all(fitcheck.SKIPPED, N_("Not tested: the touchpad is switched off in Settings."))
            return
        self.start()

    def start(self):
        """Runs the helper as root (pkexec, no password on the live USB) and reads its lines as they come."""
        try:
            self.proc = Gio.Subprocess.new([*HELPER, *self.arguments],
                                           Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE
                                           | Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as error:
            self.stop_all(fitcheck.LIMITED, N_("Not tested: the touchpad test couldn't start."), error.message)
            return
        self.lines = Gio.DataInputStream(base_stream=self.proc.get_stdout_pipe())
        self.lines.read_line_async(GLib.PRIORITY_DEFAULT, None, self.got_line)

    def got_line(self, stream, result):
        try:
            line, _length = stream.read_line_finish_utf8(result)
        except GLib.Error:
            line = None
        if line is None:
            self.ended()
            return
        self.heard(parsed(line))
        if not self.finished:
            stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.got_line)

    def ended(self):
        """The helper stopped before the steps were done: why, from what it said."""
        if self.finished:
            return
        why = ""
        if self.proc:
            data = self.proc.get_stderr_pipe().read_bytes(4096, None).get_data() or b""
            why = data.decode("utf-8", "replace").strip()
        started = bool(self.steps)
        self.stop_all(fitcheck.LIMITED, N_("Not tested: the touchpad test stopped.") if started else
                      N_("Not tested: the touchpad test couldn't start."), why)

    def heard(self, message):
        """A line from the helper: it's ready (with how the touchpad is set up), or it sensed something."""
        if message.get("ready"):
            pads = message.get("touchpads") or []
            if not pads:
                self.stop_all(fitcheck.LIMITED, N_("Not tested: no touchpad was found to test."))
                return
            self.steps = plan(pads[0], self.arguments)
            self.mouse = message.get("mice", 0) > 0 and pads[0].get("off-with-mouse", False)
            self.ask()
        elif "sensed" in message:
            self.mouse = False          # the touchpad senses again: the mouse was unplugged
            self.react(message["sensed"])

    def testable(self):
        return [step for step in self.steps if step[1]]

    def ask(self):
        """The next step that can be tested; steps the settings leave out get their reason as the result."""
        self.pausing = False
        if self.finished:
            return False
        while self.step < len(self.steps) and not self.steps[self.step][1]:
            part, _none, _picture, reason = self.steps[self.step]
            self.results.append((fitcheck.SKIPPED, fitcheck.words(part), fitcheck.words(reason), ""))
            self.step += 1
        if self.step >= len(self.steps):
            self.finish()
            return False
        part, _wanted, picture, sentences = self.steps[self.step]
        number = self.testable().index(self.steps[self.step]) + 1
        self.title.set_label(_("Touchpad, step {n} of {count}: {part}.").format(
            n=number, count=len(self.testable()), part=_(part)))
        self.picture.set_kind(picture)
        self.how.set_label(" ".join(_(sentence) for sentence in sentences))
        self.tell(_(MOUSE_OFF) if self.mouse else _(WAITING), "warning" if self.mouse else None)
        self.waiting = True             # nothing sensed yet for this step
        return False

    def react(self, what):
        """What the touchpad sensed: the step's own action passes it; anything else is said so the person knows."""
        if self.pausing or self.finished or self.step >= len(self.steps):
            return
        wanted = self.steps[self.step][1]
        if what == wanted:
            self.tell(_(WORKS), "success")
            self.answer(True)
            self.pausing = True             # "Sensed. It works." stays a moment, then the next step
            GLib.timeout_add(PAUSE, self.ask)
        elif what in OTHER:
            self.tell(_(OTHER[what]), "warning")
        elif what == "touch" and self.waiting:
            self.tell(_(FEELS))
        self.waiting = False

    def tell(self, text, colour=None):
        """The status line: green when the step worked, yellow when it sensed something else."""
        self.status.set_label(text)
        self.status.set_css_classes(["heading", colour] if colour else ["heading"])

    def answer(self, ok):
        """The current step's result; the step after it is next."""
        part = fitcheck.words(self.steps[self.step][0])
        if self.after_sleep:
            found = N_("Works after waking up.") if ok else N_("Didn't work after waking up.")
        else:
            found = N_("Works.") if ok else N_("Didn't work.")
        self.results.append((fitcheck.GOOD if ok else fitcheck.BAD, part, fitcheck.words(found), ""))
        self.step += 1

    def not_working(self):
        """The space bar: the person says this step isn't working."""
        if not (self.pausing or self.finished) and self.step < len(self.steps):
            self.answer(False)
            self.ask()

    def skip(self):
        """Esc: the steps not done yet are marked as skipped."""
        self.stop_all(fitcheck.SKIPPED, N_("Not tested: you skipped it."))

    def stop_all(self, level, reason, why=""):
        """Every step not done yet gets this result, then the check ends."""
        if self.finished:
            return
        parts = [step[0] for step in self.steps[self.step:]] if self.steps else list(PARTS)
        self.results += [(level, fitcheck.words(part), fitcheck.words(reason), why) for part in parts]
        self.step = len(self.steps)
        self.finish()

    def finish(self):
        if self.finished:
            return
        self.finished = True
        if self.proc:
            self.proc.get_stdin_pipe().close(None)      # the helper stops when its input closes
        self.done(self.results)
