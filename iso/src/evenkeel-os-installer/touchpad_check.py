"""The touchpad steps at the end of the test: a left click, a right click and a scroll, each sensed, one at a time."""
from gi.repository import Gdk, GLib, Gtk

import fitcheck
from i18n import N_, _

WAIT = 15                       # seconds each step waits before it counts as not working
LEFT, RIGHT, SCROLL = 1, 3, "scroll"            # what each step waits for: a mouse button number, or a scroll
# GNOME's touchpad settings: a tap is a click, two fingers are a right click, two fingers slide to scroll.
STEPS = [(N_("Left click"), LEFT, N_("Tap the touchpad once with one finger, or press it down until it clicks.")),
         (N_("Right click"), RIGHT, N_("Tap the touchpad with two fingers at once, or press it down with two "
                                       "fingers.")),
         (N_("Scrolling"), SCROLL, N_("Slide two fingers up or down on the touchpad."))]


class TouchpadCheck:
    """Asks for each step on label, senses it on target, and gives done() the three result lines."""

    def __init__(self, target, label, after_sleep, done):
        self.label, self.after_sleep, self.done = label, after_sleep, done
        self.results, self.step, self.left, self.timer = [], 0, WAIT, None
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", self.clicked)
        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self.scrolled)
        for controller in (click, scroll):      # capture: every click and scroll in the window, before any button
            controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        self.controllers = (target, click, scroll)
        target.add_controller(click)
        target.add_controller(scroll)
        self.ask()

    def clicked(self, gesture, *_where):
        # A touchscreen tap comes as a touch sequence; a touchpad or mouse click has none.
        if gesture.get_current_sequence() is None:
            # Claimed: the window's own handling (its menu, a double-click maximizing) doesn't happen too.
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.sensed(gesture.get_current_button())

    def scrolled(self, controller, _dx, dy):
        # Fingers on a touchpad scroll by surface pixels; a mouse wheel scrolls in wheel steps, so it doesn't count.
        if dy and controller.get_unit() == Gdk.ScrollUnit.SURFACE:
            self.sensed(SCROLL)
            return True         # handled: nothing under the pointer scrolls too
        return False

    def ask(self):
        part, _wanted, how = STEPS[self.step]
        self.left = WAIT
        self.label.set_label(self.words(how))
        self.timer = GLib.timeout_add_seconds(1, self.tick)

    def words(self, how):
        step = _("Touchpad, step {n} of 3: {part}.").format(n=self.step + 1, part=_(STEPS[self.step][0]))
        wait = _("Use the touchpad, not a mouse. Seconds left: {seconds}. Press Esc to skip the touchpad test.")
        return "\n".join((step, _(how), wait.format(seconds=self.left)))

    def tick(self):
        self.left -= 1
        if self.left <= 0:
            self.timer = None
            self.answer(ok=False)
            return False
        self.label.set_label(self.words(STEPS[self.step][2]))
        return True

    def sensed(self, what):
        if self.timer and what == STEPS[self.step][1]:
            GLib.source_remove(self.timer)
            self.timer = None
            self.answer(ok=True)

    def answer(self, ok):
        part = fitcheck.words(STEPS[self.step][0])
        if self.after_sleep:
            found = N_("Works after waking up.") if ok else N_("Didn't work after waking up.")
        else:
            found = N_("Works.") if ok else N_("Didn't work.")
        self.results.append((fitcheck.GOOD if ok else fitcheck.BAD, part, fitcheck.words(found), ""))
        self.step += 1
        if self.step < len(STEPS):
            self.ask()
        else:
            self.finish()

    def skip(self):
        """Esc: the steps not done yet are marked as skipped."""
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        self.results += [(fitcheck.SKIPPED, fitcheck.words(part), fitcheck.words(N_("Not tested: you skipped it.")),
                          "") for part, _wanted, _how in STEPS[self.step:]]
        self.step = len(STEPS)
        self.finish()

    def finish(self):
        target, click, scroll = self.controllers
        target.remove_controller(click)
        target.remove_controller(scroll)
        self.done(self.results)
