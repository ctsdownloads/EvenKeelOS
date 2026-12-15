"""The touchpad steps after the test: a left click, a right click and a scroll, each sensed, 15 seconds each."""
import importlib
import sys
import types

import pytest
from conftest import ISO_SRC
from panel_fakes import Widget, fresh_modules, install_toolkit

TEXT = "Use the touchpad, not a mouse. Seconds left: {seconds}. Press Esc to skip the touchpad test."


@pytest.fixture
def steps(monkeypatch):
    """A check on a fake window; gives (module, check, world) with the timers and results it made."""
    toolkit = install_toolkit(monkeypatch)
    world = types.SimpleNamespace(timers=[], removed=[], results=None)
    toolkit.GLib.timeout_add_seconds = lambda seconds, tick: world.timers.append((seconds, tick)) or len(world.timers)
    toolkit.GLib.source_remove = world.removed.append
    monkeypatch.syspath_prepend(str(ISO_SRC / "evenkeel-os-installer"))
    monkeypatch.setitem(sys.modules, "langtable", types.ModuleType("langtable"))
    with fresh_modules(["fitcheck", "i18n", "touchpad_check"]):
        module = importlib.import_module("touchpad_check")

        def make(after_sleep=True):
            world.target, world.label = Widget(), Widget()
            return module.TouchpadCheck(world.target, world.label, after_sleep,
                                        lambda found: setattr(world, "results", found))
        yield module, make, world


def shown(world):
    return world.label.told("set_label")[-1][0]


def click(world, button, touch=None):
    """A click; touch is the touch sequence a touchscreen tap has (None for a touchpad or a mouse)."""
    (_name, pressed, _args), = world.target.told("add_controller")[0][0].handlers
    gesture = Widget()
    gesture.get_current_button = lambda: button
    gesture.get_current_sequence = lambda: touch
    pressed(gesture, 1, 0, 0)


def scroll(world, module, unit):
    controller = world.target.told("add_controller")[1][0]
    controller.get_unit = lambda: unit
    (_name, scrolled, _args), = controller.handlers
    return scrolled(controller, 0, 1)


def found(world):
    return [(level, part.english, words.english) for level, part, words, _todo in world.results]


def test_each_step_says_what_to_do_and_counts_down(steps):
    _module, make, world = steps
    make()
    assert shown(world) == "\n".join(("Touchpad, step 1 of 3: Left click.",
                                      "Tap the touchpad once with one finger, or press it down until it clicks.",
                                      TEXT.format(seconds=15)))
    (seconds, tick), = world.timers
    assert seconds == 1 and tick() is True
    assert shown(world).endswith(TEXT.format(seconds=14))
    controllers = [c for (c,) in world.target.told("add_controller")]
    assert all(c.told("set_propagation_phase") for c in controllers)   # every click in the window, buttons included


def test_sensed_clicks_and_a_touchpad_scroll_pass_each_step_in_order(steps):
    module, make, world = steps
    make()
    click(world, 3)                 # a right click isn't the left click asked for
    assert world.removed == []
    click(world, 1)
    assert shown(world).startswith("Touchpad, step 2 of 3: Right click.")
    click(world, 3)
    assert shown(world).startswith("Touchpad, step 3 of 3: Scrolling.")
    assert scroll(world, module, module.Gdk.ScrollUnit.WHEEL) is False      # a mouse wheel doesn't count
    assert world.results is None
    scroll(world, module, module.Gdk.ScrollUnit.SURFACE)
    assert found(world) == [("good", part, "Works after waking up.") for part in ("Left click", "Right click",
                                                                                  "Scrolling")]
    assert world.removed == [1, 2, 3]           # each step's countdown stopped
    assert [c for (c,) in world.target.told("remove_controller")] == [c for (c,) in world.target.told("add_controller")]


def test_a_step_with_nothing_sensed_in_15_seconds_didn_t_work(steps):
    module, make, world = steps
    make(after_sleep=False)
    for _ in range(module.WAIT):
        world.timers[-1][1]()
    assert shown(world).startswith("Touchpad, step 2 of 3: Right click.")
    click(world, 3)
    scroll(world, module, module.Gdk.ScrollUnit.SURFACE)
    assert found(world) == [("bad", "Left click", "Didn't work."), ("good", "Right click", "Works."),
                            ("good", "Scrolling", "Works.")]


def test_esc_skips_the_steps_not_done_yet(steps):
    _module, make, world = steps
    check = make()
    click(world, 1)
    check.skip()
    assert found(world) == [("good", "Left click", "Works after waking up."),
                            ("skipped", "Right click", "Not tested: you skipped it."),
                            ("skipped", "Scrolling", "Not tested: you skipped it.")]
    assert world.removed == [1, 2]


def test_a_sensed_click_is_claimed_and_a_touchpad_scroll_handled_so_the_window_doesn_t_act_on_them(steps):
    module, make, world = steps
    make()
    (_name, pressed, _args), = world.target.told("add_controller")[0][0].handlers
    gesture = Widget()
    gesture.get_current_button = lambda: 3
    gesture.get_current_sequence = lambda: None
    pressed(gesture, 1, 0, 0)
    assert gesture.told("set_state") == [(module.Gtk.EventSequenceState.CLAIMED,)]
    click(world, 1)
    click(world, 3)
    assert scroll(world, module, module.Gdk.ScrollUnit.SURFACE) is True


def test_a_touchscreen_tap_doesn_t_count_as_a_touchpad_click(steps):
    _module, make, world = steps
    make()
    click(world, 1, touch=object())
    assert shown(world).startswith("Touchpad, step 1 of 3")
    assert world.removed == []


def test_the_last_step_running_out_ends_the_check_once_and_later_clicks_do_nothing(steps):
    module, make, world = steps
    make()
    click(world, 1)
    click(world, 3)
    for _ in range(module.WAIT):
        world.timers[-1][1]()
    assert found(world)[-1] == ("bad", "Scrolling", "Didn't work after waking up.")
    results = world.results
    click(world, 1)
    assert world.results is results and len(results) == len(module.STEPS)
    assert len(world.target.told("remove_controller")) == len(world.target.told("add_controller"))
