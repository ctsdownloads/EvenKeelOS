import sys
import types

import pytest
from package_fakes import recorder
from panel_fakes import Program, Widget, window

PSR = ("i915.enable_psr=0",)
ABM = "amdgpu.abmlevel=0"


@pytest.fixture
def boot_page(panel):
    """The boot options module, as the window loaded it."""
    return sys.modules["evenkeel_os_boot_page"]


def boot_window(panel, monkeypatch, added=()):
    """Boot options made on the noting toolkit, in a window that notes its toasts and helpers, `added` added before."""
    monkeypatch.setattr(panel.bootopts, "added", lambda: list(added))
    calls = []
    shown = panel.boot_page.BootOptions(window(panel, calls=calls, toast=recorder(calls, "toast"),
                                               helper_reply=recorder(calls, "helper_reply")))
    shown.calls = calls
    return shown


def switch_for(shown, settings):
    return next(row for row, s, _about in shown.boot_switches if s == settings)


def flip(shown, settings, on):
    shown.on_boot_switch(types.SimpleNamespace(get_active=lambda: on), None, settings)


def test_the_section_starts_checking_with_every_switch_greyed_out_and_nothing_to_apply(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    assert shown.boot_status.kwargs == {"title": "Checking…"}
    assert shown.boot_pending.kwargs["visible"] is False
    assert [b.kwargs["label"] for (b,) in shown.boot_pending.told("add_suffix")] == ["Cancel", "Apply"]
    assert len(shown.boot_switches) == len(panel.bootopts.COMMON)
    assert all(row.kwargs["sensitive"] is False for row, _s, _a in shown.boot_switches)
    assert shown.boot_spinner.kwargs == {"visible": False}


def test_what_is_read_sets_the_switches_and_says_what_is_in_use_and_what_is_next(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet", *PSR], ["quiet"])
    row = switch_for(shown, PSR)
    assert row.told("set_active")[-1] == (True,)
    assert row.told("set_subtitle")[-1][0].startswith("On after you restart. Turns off Panel Self Refresh.")
    assert shown.boot_status.told("set_title")[-1] == ("Done. Your change starts when you restart.",)
    assert shown.boot_button.told("set_visible")[-1] == (True,)
    assert shown.boot_pending.told("set_visible")[-1] == (False,)
    assert shown.calls == []


def test_flipping_a_switch_only_picks_it_until_apply(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    assert shown.boot_want == list(PSR)
    assert shown.boot_pending.told("set_visible")[-1] == (True,)
    assert shown.calls == []        # nothing saved, no password asked
    shown.show_boot(["quiet"], ["quiet"])       # a refresh keeps what's picked
    assert shown.boot_want == list(PSR)
    flip(shown, PSR, False)         # back as it was: nothing to apply
    assert shown.boot_pending.told("set_visible")[-1] == (False,)


def test_cancel_puts_back_what_is_saved(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_cancel()
    assert shown.boot_want == []
    assert shown.boot_pending.told("set_visible")[-1] == (False,)


def test_apply_saves_what_is_picked_and_shows_it_saving_with_nothing_else_to_click(panel, boot_page, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    ((name, (argv, done), kwargs),) = shown.calls
    # The helper says itself how it went.
    assert (name, argv, done) == ("helper_reply", boot_page.BOOT_OPTIONS + ["set", *PSR], None)
    assert kwargs == {"after_any": shown.boot_done}
    assert shown.boot_status.told("set_title")[-1] == ("Saving your change. This takes about a minute.",)
    assert shown.boot_status.told("set_subtitle")[-1] == ("Don't restart until it says it's done.",)
    assert shown.boot_spinner.told("set_visible")[-1] == (True,)
    assert shown.boot_button.told("set_visible")[-1] == (False,)
    assert switch_for(shown, PSR).told("set_sensitive")[-1] == (False,)
    assert shown.boot_pending.told("set_visible")[-1] == (False,)
    titles = len(shown.boot_status.told("set_title"))
    shown.show_boot(["quiet"], ["quiet"])       # a refresh while saving leaves the progress up
    assert len(shown.boot_status.told("set_title")) == titles


def test_when_saving_ends_well_it_says_done_and_offers_the_restart(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    shown.window.last_reply = (0, "Done. Your change starts when you restart.")
    shown.boot_done()
    shown.show_boot(["quiet", *PSR], ["quiet"])
    assert (shown.boot_busy, shown.boot_dirty, shown.boot_failed) == (False, False, "")
    assert shown.boot_status.told("set_title")[-1] == ("Done. Your change starts when you restart.",)
    assert shown.boot_button.told("set_visible")[-1] == (True,)
    assert shown.boot_spinner.told("set_visible")[-1] == (False,)


def test_when_saving_fails_it_says_why_until_the_next_pick(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    shown.window.last_reply = (1, "The boot options didn't change: busy")
    shown.boot_done()
    shown.show_boot(["quiet"], ["quiet"])
    assert shown.boot_status.told("set_title")[-1] == ("It didn't work",)
    assert shown.boot_status.told("set_subtitle")[-1] == (
        "The boot options didn't change: busy The switches show what the next start uses.",)
    assert shown.boot_want == []
    flip(shown, PSR, True)
    assert shown.boot_failed == ""


SG, ABM_FIX = ("amdgpu.sg_display=0",), ("amdgpu.abmlevel=0",)


def test_flipping_a_switch_off_and_on_again_leaves_nothing_to_apply(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet", *SG, *ABM_FIX], ["quiet", *SG, *ABM_FIX])
    flip(shown, SG, False)
    flip(shown, SG, True)       # now listed after the other one: the order doesn't count
    assert shown.boot_pending.told("set_visible")[-1] == (False,)


def saving_window(panel, monkeypatch, program):
    """The section with its real helper_reply, a change picked and Apply clicked; program is the helper."""
    shown = boot_window(panel, monkeypatch)
    monkeypatch.setattr(panel.Gio, "Subprocess", types.SimpleNamespace(new=program.new))
    monkeypatch.setattr(panel.GLib, "timeout_add_seconds", lambda *args: None)
    del shown.window.helper_reply
    shown.window.refresh = lambda: None
    shown.show_boot(["quiet"], ["quiet"])
    flip(shown, PSR, True)
    shown.on_boot_apply()
    return shown


@pytest.mark.parametrize("said", ["Done. Your change starts when you restart.",
                                  "Saved. The computer already uses these settings, so no restart is needed."])
def test_the_helper_says_how_saving_went_and_the_row_checks_again_before_saying_more(panel, monkeypatch, said):
    program = Program(out=f"{said}\n")
    shown = saving_window(panel, monkeypatch, program)
    program.finish()
    assert shown.calls == [("toast", (said,), {})]
    assert (shown.boot_busy, shown.boot_dirty, shown.boot_failed) == (False, False, "")
    assert shown.boot_status.told("set_title")[-1] == ("Checking…",)
    assert shown.boot_spinner.told("set_visible")[-1] == (False,)


@pytest.mark.parametrize("rc", [126, 127])
def test_a_password_not_given_keeps_the_picks_to_apply_again_and_is_no_failure(panel, monkeypatch, rc):
    program = Program(rc=rc)
    shown = saving_window(panel, monkeypatch, program)
    program.finish()
    assert (shown.boot_dirty, shown.boot_failed, shown.boot_want) == (True, "", list(PSR))
    shown.show_boot(["quiet"], ["quiet"])
    assert shown.boot_pending.told("set_visible")[-1] == (True,)
    assert shown.boot_status.told("set_title")[-1] == ("No boot options added",)


def test_a_failure_shows_until_the_next_start_changes_or_cancel(panel, monkeypatch):
    program = Program(rc=1, out="The boot options didn't change: busy\n")
    shown = saving_window(panel, monkeypatch, program)
    program.finish()
    shown.show_boot(["quiet"], ["quiet"])
    assert shown.boot_status.told("set_title")[-1] == ("It didn't work",)
    shown.show_boot(["quiet", *PSR], ["quiet"])
    assert shown.boot_failed == ""
    shown.boot_failed = "still"
    shown.on_boot_cancel()
    assert shown.boot_failed == ""


def test_a_typed_setting_the_computer_already_starts_with_is_not_picked(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet", "rhgb"], ["quiet", "rhgb"])
    shown.on_boot_add(typed("rhgb"))
    assert shown.calls == [("toast", ("The computer already starts with rhgb.",), {})]
    assert shown.boot_want == []


@pytest.mark.parametrize("works", [True, False])
def test_restart_now_restarts_the_way_the_top_bar_does_or_says_it_didnt(panel, boot_page, monkeypatch, works):
    shown = boot_window(panel, monkeypatch)
    restarted = []
    monkeypatch.setattr(boot_page, "restart_now", lambda: restarted.append(True) or works)
    shown.on_boot_button(None)
    assert restarted == [True]
    assert shown.calls == ([] if works else [
        ("toast", ("The restart didn't start. Use the menu at the top right.",), {})])


def typed(text):
    entry = Widget()
    entry.get_text = lambda: text
    return entry


def test_a_typed_setting_is_picked_like_a_switch_and_its_trash_button_unpicks_it(panel, boot_page, monkeypatch):
    own = "nvidia_drm.fbdev=1"
    trash = []
    monkeypatch.setattr(boot_page, "icon_button",
                        lambda *args, **kwargs: trash.append((args, kwargs)) or Widget())
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    entry = typed(own)
    shown.on_boot_add(entry)
    assert shown.boot_want == [own]
    assert entry.told("set_text") == [("",)]
    (row,) = shown.boot_rows
    assert row.kwargs["title"] == own
    (icon, _tip, label, take_out), kwargs = trash[-1]
    assert (icon, label, kwargs) == ("user-trash-symbolic", f"Take out {own}", {"sensitive": True})
    take_out()
    assert shown.boot_want == []
    assert shown.boot_rows == []
    assert shown.calls == []


@pytest.mark.parametrize(("text", "said"), [("", "Type a setting first."),
                                            ("init=/bin/sh", "init runs a program with full control while the "
                                                             "computer starts, so it can't be added here.")])
def test_a_typed_setting_that_cannot_be_added_says_why(panel, monkeypatch, text, said):
    shown = boot_window(panel, monkeypatch)
    shown.on_boot_add(typed(text))
    assert shown.calls == [("toast", (said,), {})]


def test_typing_while_saving_does_nothing(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.boot_busy = True
    shown.on_boot_add(typed(ABM))
    assert (shown.calls, shown.boot_want) == ([], [])


@pytest.mark.parametrize(("answer", "picked"), [("add", ["nomodeset"]), ("cancel", [])])
def test_a_risky_setting_is_picked_only_after_add_anyway(panel, monkeypatch, answer, picked):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    dialogs = []
    monkeypatch.setattr(panel.Adw, "AlertDialog", lambda **kwargs: dialogs.append(Widget(**kwargs)) or dialogs[-1])
    shown.on_boot_add(typed("nomodeset"))
    (dialog,) = dialogs
    assert dialog.kwargs["heading"] == "This setting is risky"
    _signal, answered, _extra = dialog.handlers[0]
    answered(dialog, answer)
    assert shown.boot_want == picked


@pytest.mark.parametrize("works", [True, False])
def test_restart_now_asks_the_session_to_restart_and_says_if_it_could(panel, boot_page, monkeypatch, works):
    started = []

    def spawn(argv, flags):
        started.append((argv, flags))
        if not works:
            raise panel.GLib.Error
    monkeypatch.setattr(boot_page.GLib, "spawn_async", spawn)
    assert boot_page.restart_now() is works
    assert started[0][0] == ["gnome-session-quit", "--reboot"]


def test_a_switch_flipped_while_saving_or_while_showing_what_was_read_picks_nothing(panel, monkeypatch):
    shown = boot_window(panel, monkeypatch)
    shown.show_boot(["quiet"], ["quiet"])
    for name in ("boot_busy", "boot_updating"):
        setattr(shown, name, True)
        flip(shown, PSR, True)
        setattr(shown, name, False)
    assert shown.boot_want == []
