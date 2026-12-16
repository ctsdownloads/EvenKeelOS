"""The live welcome's sound and sleep test dialog: Wi-Fi, the parts to test, the test, then the touchpad steps."""
import threading

from gi.repository import Adw, Gdk, GLib, Gtk

import fitcheck
import fitcheck_power
import fitcheck_test
import touchpad_check
import wifi_panel
from i18n import N_, _

DIALOG_WIDTH = 640
MINUTES = {fitcheck_test.ROUNDS: 3, fitcheck_test.LONG_ROUNDS: 8}     # estimates, from the sleeps and the waits
# A whole sentence for each test, rather than a number put in, so each language can write its own plural.
SLEEPS = {fitcheck_test.ROUNDS: N_("The screen turns off 3 times for about 20 seconds and turns back on by itself. "
                                   "Don't close the lid or press any keys. If the screen stays black more than 30 "
                                   "seconds, press the power button: this computer doesn't wake up properly by "
                                   "itself."),
          fitcheck_test.LONG_ROUNDS: N_("The screen turns off 10 times for about 20 seconds and turns back on by "
                                        "itself. Don't close the lid or press any keys. If the screen stays black more "
                                        "than 30 seconds, press the power button: this computer doesn't wake up "
                                        "properly by itself.")}
# The quick check's parts each switch needs: one of them must have been found.
NEEDS = {fitcheck_test.SOUND: ("Sound",), fitcheck_test.CAMERA: ("Camera",),
         fitcheck_test.RADIOS: ("Wi-Fi", "Bluetooth"), "touchpad": ("Touchpad",)}
TOUCHPAD = "touchpad"           # asked for at the end, after the sound and sleep test
# The parts the person can switch off before the test: what each one does, said before it happens.
CHOICES = [(fitcheck_test.SOUND, N_("Speakers and microphone"),
            N_("A tone plays a few times. The microphone records a few seconds each time to hear it. The recordings "
               "are deleted right away and never saved or sent.")),
           (fitcheck_test.CAMERA, N_("Camera"),
            N_("The camera takes a few pictures to check they aren't black. Its light may turn on. The pictures are "
               "deleted right away and never shown, saved or sent.")),
           (fitcheck_test.RADIOS, N_("Wi-Fi and Bluetooth"),
            N_("Wi-Fi downloads a small test file from fedoraproject.org. Bluetooth looks for devices nearby but "
               "connects to none.")),
           (fitcheck_test.SLEEP, N_("Sleep"), None),             # SLEEPS, for the test's number of sleeps
           (TOUCHPAD, N_("Touchpad"),
            N_("At the end, a moving picture shows how to left-click, right-click and scroll with the touchpad, one at "
               "a time. Each step ends when the touchpad senses it."))]


class TestDialog:
    """Asks before the sound and sleep test and runs only what the person switched on."""

    def has(self, kind):
        """Whether this switch's part may be here: not when the quick check found none (a touchpad must be found)."""
        lines = [str(getattr(r[2], "english", r[2])) for r in self.quick
                 if getattr(r[1], "english", r[1]) in NEEDS.get(kind, ())]
        if kind == TOUCHPAD:
            return any(r[0] == fitcheck.GOOD and getattr(r[1], "english", r[1]) in NEEDS[TOUCHPAD]
                       for r in self.quick)
        return kind not in NEEDS or not lines or any(not found.startswith("No ") for found in lines)


    def __init__(self, window, quick, rounds, finished):
        """Opens on window; quick is the quick check's results; finished(results) gets the test's results."""
        self.window, self.quick, self.finished, self.touch, self.started = window, quick, finished, None, False
        self.wifi = None
        self.dialog = dialog = Adw.Dialog(title=_("Sound and sleep test"), content_width=DIALOG_WIDTH)
        dialog.connect("close-attempt", lambda _d: self.touch and self.touch.skip())    # Esc while it can't close
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=12, margin_bottom=24,
                      margin_start=24, margin_end=24)
        self.answer = Gtk.Box(spacing=12, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.waiting = Gtk.Label(xalign=0, wrap=True, hexpand=True, css_classes=["dim-label"])
        later = Gtk.Button(label=_("Not now"), valign=Gtk.Align.CENTER)
        later.connect("clicked", lambda _b: dialog.close())
        self.start = Gtk.Button(label=_("Start the test"), css_classes=["suggested-action"], sensitive=False,
                                valign=Gtk.Align.CENTER)
        self.start.connect("clicked", lambda _b: self.start_test(rounds))
        for widget in (self.waiting, later, self.start):
            self.answer.append(widget)
        self.cant = fitcheck_power.untestable()
        self.switches, self.rounds = {}, rounds
        choices = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        for kind, title, about in CHOICES:
            if (kind == fitcheck_test.SLEEP and self.cant) or not self.has(kind):
                continue
            row = Adw.SwitchRow(title=_(title), subtitle=_(about or SLEEPS[rounds]), active=True, use_markup=False)
            row.connect("notify::active", lambda *_a: self.update_start())
            choices.append(row)
            self.switches[kind] = row
        self.time = Gtk.Label(xalign=0, wrap=True, css_classes=["heading"])
        self.wifi = wifi_panel.WifiPanel(self.update_start)
        self.steps = [Gtk.Label(label=_("Run the sound and sleep test?"), xalign=0, wrap=True,
                                css_classes=["title-2"]),
                      Gtk.Label(label=_("Step 1: Connect to Wi-Fi (you can skip this)"), xalign=0, wrap=True,
                                css_classes=["heading"]), self.wifi,
                      Gtk.Label(label=_("Step 2: Choose what to test"), xalign=0, wrap=True, css_classes=["heading"]),
                      choices]
        if self.cant:
            self.steps.append(Gtk.Label(label=self.cant[2], xalign=0, wrap=True))
        self.steps.append(self.time)
        self.status = Gtk.Label(xalign=0, wrap=True, css_classes=["title-4"], visible=False)
        self.touch_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, visible=False)
        for widget in (*self.steps, self.status, self.touch_box):
            box.append(widget)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        dialog.add_controller(keys)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=box, propagate_natural_height=True,
                                                          hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.header = Adw.HeaderBar()
        view.add_top_bar(self.header)
        view.add_bottom_bar(self.answer)     # always in sight, however long the Wi-Fi list is
        dialog.set_child(view)
        self.update_start()
        dialog.present(window)

    def chosen(self):
        """The parts switched on, plus parts not found and sleep that can't be tested: their lines say why."""
        on = {kind for kind, row in self.switches.items() if row.get_active()}
        missing = {kind for kind in NEEDS if kind != TOUCHPAD and not self.has(kind)}
        return on | missing | ({fitcheck_test.SLEEP} if self.cant else set())

    def update_start(self):
        """Start the test waits for a part to test, and for the Wi-Fi step when Wi-Fi is to be tested."""
        if self.wifi is None or self.started:
            return              # the Wi-Fi list may still change once the test has started
        chosen = {kind for kind, row in self.switches.items() if row.get_active()}
        wifi_wait = fitcheck_test.RADIOS in chosen and not self.wifi.decided()
        sleeping = fitcheck_test.SLEEP in chosen
        minutes = (MINUTES[self.rounds] if sleeping else 1) + (1 if TOUCHPAD in chosen else 0)
        self.time.set_label(_("This takes about {minutes} min.").format(minutes=minutes))
        self.time.set_visible(bool(chosen))
        self.waiting.set_label(_("Switch on at least one part to test.") if not chosen else
                               _("Connect to Wi-Fi or click Skip Wi-Fi first.") if wifi_wait else "")
        self.start.set_sensitive(bool(chosen) and not wifi_wait and not self.wifi.joining)

    def start_test(self, rounds):
        self.started = True
        chosen = self.chosen()
        for widget in (*self.steps, self.answer):
            widget.set_visible(False)
        self.header.set_show_end_title_buttons(False)     # it can't close while testing, so no close button
        self.status.set_label(_("Starting the test."))
        self.status.set_visible(True)
        self.dialog.set_can_close(False)
        self.window.set_testing(True)
        threading.Thread(target=self.run_test, args=(rounds, chosen, self.wifi.skipped), daemon=True).start()

    def run_test(self, rounds, chosen, wifi_skipped):
        woke = []

        def test():
            return fitcheck_test.sound_and_sleep(rounds, lambda text: GLib.idle_add(self.status.set_label, text),
                                                 chosen - {TOUCHPAD}, wifi_skipped, woke)
        results = self.window.results_of(test, N_("Sound and sleep test"), N_("The test couldn't finish."))
        GLib.idle_add(self.show_test, results, chosen, bool(woke))

    def show_test(self, results, chosen, woke):
        """The touchpad steps if chosen, sensed in this window, then the results."""
        if TOUCHPAD not in chosen:
            off = [fitcheck_test.switched_off(part) for part in touchpad_check.PARTS] if self.has(TOUCHPAD) else []
            self.finish_test(results + off)
            return False
        self.status.set_visible(False)
        self.touch_box.set_visible(True)
        self.window.maximize()      # taps and scrolls also act where the pointer is: this window, not the top bar
        check = touchpad_check.TouchpadCheck(self.touch_box, woke, lambda found: self.finish_test(results + found))
        self.touch = None if check.finished else check     # it may end at once (the touchpad switched off)
        return False

    def key(self, _keys, keyval, _code, _state):
        """The space bar during the touchpad steps: this step isn't working (Esc is close-attempt)."""
        if self.touch and keyval == Gdk.KEY_space:
            self.touch.not_working()
            return True
        return False

    def finish_test(self, results):
        self.touch = None
        self.window.set_testing(False)
        self.dialog.set_can_close(True)
        self.dialog.close()
        self.finished(results)
