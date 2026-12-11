import sys
import types

from panel_fakes import Widget, page_of, state_read, window


def reader_module():
    """The state reader's module, as the window loaded it."""
    return sys.modules["evenkeel_os_window_state"]


def reader(panel, **attributes):
    made = window(panel, **attributes)
    return page_of(reader_module().StateReader, made, t=attributes.get("t"))


def idle(monkeypatch):
    later = []
    monkeypatch.setattr(reader_module().GLib, "idle_add", lambda *args: later.append(args))
    return later


def test_the_reader_reads_the_tools_program_the_window_was_given(panel):
    tools_module = types.SimpleNamespace()
    made = reader_module().StateReader(window(panel, t=tools_module))
    assert made.t is tools_module
    assert made.readers() == [made.read_state, made.read_webcam, made.read_network, made.read_boot]


def test_reading_the_network_happens_off_screen_and_both_pages_are_shown_after(panel, monkeypatch):
    shown = reader(panel, network=types.SimpleNamespace(show="network show", switches={"ssh": 1, "ipp": 2}),
                   sharing=types.SimpleNamespace(show="sharing show"))
    later = idle(monkeypatch)
    module = reader_module()
    monkeypatch.setattr(module.net, "let_in", lambda _zone: {"ssh", "ipp"})
    monkeypatch.setattr(module.net, "running", lambda service: service == "ssh")
    monkeypatch.setattr(module.net, "networks", lambda: ["the networks"])
    monkeypatch.setattr(module.net, "default_zone", lambda: "public")
    monkeypatch.setattr(module.letin, "load", lambda: "let in")
    for name, value in (("load", "shared"), ("set_up", True), ("running", False)):
        monkeypatch.setattr(module.sharing, name, lambda v=value: v)
    shown.read_network()
    assert later == [("network show", ["the networks"], "public", {"ssh"}, "let in"),
                     ("sharing show", "shared", ["the networks"], True, False)]


def test_a_firewall_that_does_not_answer_leaves_the_switches_unknown(panel, monkeypatch):
    shown = reader(panel, network=types.SimpleNamespace(show="network show", switches={"ssh": 1}),
                   sharing=types.SimpleNamespace(show="sharing show"))
    later = idle(monkeypatch)
    module = reader_module()
    monkeypatch.setattr(module.net, "let_in", lambda _zone: None)
    monkeypatch.setattr(module.net, "networks", list)
    monkeypatch.setattr(module.net, "default_zone", lambda: None)
    monkeypatch.setattr(module.letin, "load", dict)
    for name in ("load", "set_up", "running"):
        monkeypatch.setattr(module.sharing, name, lambda: None)
    shown.read_network()
    assert later[0][3] is None


def test_reading_the_webcam_and_the_boot_options_happens_off_screen_and_is_shown_after(panel, monkeypatch):
    shown = reader(panel, webcam=types.SimpleNamespace(show="the webcam section's show"), show_boot="boot show")
    later = idle(monkeypatch)
    module = reader_module()
    monkeypatch.setattr(module.webcam, "state", lambda: "mixed")
    monkeypatch.setattr(module.webcam, "browsers_installed", lambda: ["com.google.Chrome"])
    monkeypatch.setattr(module.bootopts, "next_start", lambda: ["quiet"])
    monkeypatch.setattr(module.bootopts, "running", lambda: ["quiet", "splash"])
    shown.read_webcam()
    shown.read_boot()
    assert later == [("the webcam section's show", "mixed", ["com.google.Chrome"]),
                     ("boot show", ["quiet"], ["quiet", "splash"])]


def read_with(panel, monkeypatch, tmp_path, deployments, on=True):
    later = idle(monkeypatch)
    module = reader_module()
    monkeypatch.setattr(module.bootspace, "boot_low", lambda: (1, 2, 3))
    monkeypatch.setattr(module.zoom, "chrome_command", lambda: "")
    monkeypatch.setattr(module.zoom, "uses_usual_browser", lambda: True)
    monkeypatch.setattr(module.jobs, "SETUP_DONE", tmp_path / "setup-done")
    tools_module = types.SimpleNamespace(updates_on=lambda: on, paused_until=lambda: "Friday",
                                         when=lambda d: f"since {d['id']}", DISK_UNLOCK_ON=tmp_path / "unlock")
    monkeypatch.setattr(module.health, "deployments", lambda: deployments)
    shown = reader(panel, t=tools_module)
    shown.read_state()
    ((show, state),) = later
    assert show == shown.show_state
    return state


def test_the_state_is_read_off_screen_with_updates_disk_zoom_setup_and_the_startup_partition(panel, monkeypatch,
                                                                                            tmp_path):
    state = read_with(panel, monkeypatch, tmp_path, [{"id": "new", "staged": True}, {"id": "now", "booted": True}])
    assert (state["on"], state["paused"], state["unlock"], state["chrome"], state["usual"]) == (
        True, "Friday", False, False, True)
    assert (state["staged"], state["since"], state["boot_low"], state["setup_done"]) == (
        {"id": "new", "staged": True}, "since now", True, False)
    assert state["disk"].total > 0


def test_updates_off_are_not_paused_and_no_deployments_read_is_nothing_staged_or_booted(panel, monkeypatch, tmp_path):
    state = read_with(panel, monkeypatch, tmp_path, None, on=False)
    assert (state["paused"], state["staged"], state["since"]) == (False, None, "")


def overview(panel):
    """A window with only what showing the state needs, each part noting what it is told."""
    cards = sys.modules["evenkeel_os_window_cards"].ToolCards(window(panel))
    cards.setup_row = Widget()
    for key in ("updates", "disk-unlock", "zoom"):
        cards.subtitles[key] = [Widget()]
    return reader(panel, home=Widget(), updates=Widget(), cards=cards, apps=types.SimpleNamespace(usual=False))


def said(shown, key):
    return shown.window.cards.subtitles[key][0].told("set_subtitle")[-1][0]


def test_the_state_read_goes_to_home_the_updates_tab_and_the_rows_with_a_state(panel):
    shown = overview(panel)
    state = state_read()
    assert shown.show_state(state) is False
    assert shown.window.home.told("show") == [(state,)]
    assert shown.window.updates.told("show") == [(state,)]
    assert shown.window.cards.setup_row.told("set_visible") == [(False,)]
    assert (said(shown, "updates"), said(shown, "disk-unlock")) == (
        "On. Turn them on or off.", "Off. Skip the disk password at startup.")
    assert said(shown, "zoom") == "The first meeting asks whether to install Chrome or use your usual browser."
    assert shown.window.apps.usual is False


def test_paused_or_off_updates_unlock_chrome_and_the_usual_browser_each_say_so(panel):
    shown = overview(panel)
    shown.show_state(state_read(paused="Friday", unlock=True, chrome=True, setup_done=True))
    assert (said(shown, "updates"), said(shown, "disk-unlock"), said(shown, "zoom")) == (
        "Paused. Turn them on or off.", "On. Skip the disk password at startup.", "They open in Chrome.")
    assert shown.window.cards.setup_row.told("set_visible") == [(True,)]
    shown.show_state(state_read(on=False, usual=True))
    assert (said(shown, "updates"), said(shown, "zoom")) == (
        "Off. Turn them on or off.", "They open in your usual browser. Choose to be asked about Chrome again.")
    assert shown.window.apps.usual is True
