import pytest
from evenkeel_os_packages import (
    after_restart,
    app_list,
    boxes,
    common,
    hwrules,
    installed,
    launchers,
    targets,
    update_notes,
    windows,
)
from package_fakes import FAILED_EXIT, Pkg, Runs, move_files, stub, watch

RPM_BOX = common.BOXES["rpm"]["name"]
DEB_BOX = common.BOXES["deb"]["name"]
NO_UPDATES = ("Updates: none, because it came from a file. To update, install a newer file. "
              "(Some apps, like Discord, update themselves.)")


class World(Runs):
    """The box tools: each answers as told and every call is noted."""

    def __init__(self):
        super().__init__()
        self.calls, self.works, self.repair_code, self.rule_ok = [], True, 0, True
        self.repos, self.repo_calls = [["old"], ["old"]], 0
        self.exported = (["foo.desktop"], ["foo"])

    def repair_without_asking(self, kind):
        self.calls.append(("repair", kind))
        return self.repair_code

    def box_repos(self, box, kind):
        self.repo_calls += 1
        return self.repos[(self.repo_calls - 1) % len(self.repos)]


@pytest.fixture
def world(monkeypatch, tmp_path):
    move_files(monkeypatch, tmp_path)
    state = World()
    stub(monkeypatch, windows, run_steps=state.run_steps, failed=state.failed)
    stub(monkeypatch, boxes, box_works=lambda name: state.works, repair_without_asking=state.repair_without_asking,
         ensure_helpers=lambda kind, runner: state.calls.append(("helpers", kind, runner is windows.run_steps_quietly)))
    stub(monkeypatch, hwrules, box_rules={"rule-a"},
         new_box_rules=lambda box, before, info: state.calls.append(("rules", box, before)))
    stub(monkeypatch, update_notes, box_repos=state.box_repos, adds_source=False, where_to_find="WHERE",
         updates_line="UPDATES", add_rules=lambda pkg, info: (state.rule_ok, "details"))
    stub(monkeypatch, launchers, export=lambda box, info: state.exported)
    state.screen = watch(monkeypatch, targets)
    state.tmp_path = tmp_path
    return state


def staged_package(world, kind, info):
    info = {"safe_rules": {}, "notes": [], **(info or {})}
    path = world.tmp_path / "downloads" / f"foo.{kind}"
    path.parent.mkdir(exist_ok=True)
    path.write_text("package")
    return Pkg(kind, evr="1:2.0-1", path=path), info


def install(world, kind="rpm", info=None, **options):
    pkg, info = staged_package(world, kind, info)
    return targets.box_install(pkg, info, "Foo", **options)


def install_quietly(world, kind="rpm", info=None):
    pkg, info = staged_package(world, kind, info)
    return targets.box_install_quietly(pkg, info, "Foo")


def test_the_file_is_copied_into_the_cache_and_installed_from_there(world):
    assert install(world) == 0
    staged = world.tmp_path / "cache" / "foo.rpm"
    assert staged.read_text() == "package"
    _text, steps = world.runs[0]
    assert steps == [("Installing Foo", boxes.in_box(RPM_BOX, "sudo", "dnf", "-y", "install", str(staged)))]


def test_helpers_are_added_to_an_older_box_before_the_install(world):
    install_quietly(world)
    assert world.calls[0] == ("helpers", "rpm", True)
    install(world)
    assert ("helpers", "rpm", False) in world.calls


@pytest.mark.parametrize(("mode", "text", "step", "dnf"), [
    ("install", "Installing Foo in the Fedora box.", "Installing Foo", "install"),
    ("reinstall", "Reinstalling Foo in the Fedora box.", "Reinstalling Foo", "reinstall"),
    ("update", "Updating Foo in the Fedora box.", "Updating Foo", "install"),
    ("older", "Installing the older version of Foo in the Fedora box.", "Installing the older version of Foo",
     "downgrade"),
    ("anything else", "Installing Foo in the Fedora box.", "Installing Foo", "install"),
])
def test_each_mode_runs_its_own_fedora_command_and_wording(world, mode, text, step, dnf):
    install(world, mode=mode)
    run_text, steps = world.runs[0]
    staged = str(world.tmp_path / "cache" / "foo.rpm")
    assert run_text == text
    assert steps == [(step, boxes.in_box(RPM_BOX, "sudo", "dnf", "-y", dnf, staged))]


@pytest.mark.parametrize(("mode", "extra"), [
    ("install", []), ("update", []), ("reinstall", ["--reinstall"]), ("older", ["--allow-downgrades"]),
])
def test_each_mode_runs_its_own_ubuntu_command(world, mode, extra):
    install(world, "deb", mode=mode)
    _text, steps = world.runs[0]
    staged = str(world.tmp_path / "cache" / "foo.deb")
    apt = ["sudo", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", *extra, staged]
    assert [command for _label, command in steps] == [boxes.in_box(DEB_BOX, "sudo", "apt-get", "update"),
                                                       boxes.in_box(DEB_BOX, *apt)]
    assert steps[0][0] == "Getting Ubuntu's list of packages"


def test_a_quiet_install_says_nothing_and_asks_nothing(world):
    assert install_quietly(world) == 0
    assert not world.screen.said
    assert not world.screen.notified
    assert [entry["package"] for entry in app_list.load()] == ["foo"]


def test_a_quiet_install_that_fails_is_only_a_failure(world):
    world.run_results = [False]
    assert install_quietly(world) == FAILED_EXIT
    assert not world.failures
    assert not app_list.load()


def test_a_failed_install_in_a_working_box_says_what_failed(world):
    world.run_results = [False]
    assert install(world) == FAILED_EXIT
    assert world.failures == [("Installing Foo", None, "")]
    assert not app_list.load()


def test_a_failed_install_in_a_broken_box_offers_to_repair_it(world):
    world.run_results, world.works = [False], False
    assert install(world) == FAILED_EXIT
    what, button, reason = world.failures[0]
    assert (what, button) == ("Installing Foo", "Repair the box")
    assert reason.startswith("The Fedora box isn't working.\n\nRecommended: Repair the box.")
    assert reason.endswith("puts your apps back, then installs Foo. Your files aren't touched.")
    assert not [call for call in world.calls if call[0] == "repair"]


def test_repairing_the_box_then_installs_again(world):
    world.run_results, world.works, world.press_offer = [False, True], False, True
    assert install(world) == 0
    assert ("repair", "rpm") in world.calls
    assert [text for text, _steps in world.runs] == ["Installing Foo in the Fedora box."] * 2
    assert [entry["package"] for entry in app_list.load()] == ["foo"]


def test_a_repair_that_fails_stops_the_install(world):
    world.run_results, world.works, world.press_offer, world.repair_code = [False], False, True, 1
    assert install(world) == FAILED_EXIT
    assert len(world.runs) == 1
    assert not app_list.load()


def test_the_app_is_listed_with_its_launchers_programs_and_version(world):
    install(world)
    assert app_list.load() == [{"title": "Foo", "package": "foo", "where": RPM_BOX, "apps": ["foo.desktop"],
                                "bins": ["foo"], "rules": False, "file": str(world.tmp_path / "cache" / "foo.rpm"),
                                "version": "1:2.0-1", "updates": False}]


def test_hardware_rules_new_to_the_box_are_handed_on(world):
    install(world)
    assert ("rules", RPM_BOX, {"rule-a"}) in world.calls


def test_a_source_only_package_is_marked_as_one(world):
    install(world, info={"source_only": True})
    assert app_list.load()[0]["source"] is True
    install(world, info={"source_only": False})
    assert "source" not in app_list.load()[0]


@pytest.mark.parametrize("case", [
    (False, [["old"], ["old"]], {}, False, False),
    (True, [["old"], ["old"]], {}, False, True),
    (False, [["old"], ["old", "new"]], {}, False, True),
    (False, [["old"], ["old"]], {"updates": True}, False, True),
    (False, [["old"], ["old"]], {}, True, True),
])
def test_a_package_keeps_updating_when_it_added_a_source_or_did_before(world, monkeypatch, case):
    adds_source, repos, earlier, sourced, expected = case
    stub(monkeypatch, update_notes, adds_source=adds_source)
    world.repos = repos
    if sourced:
        common.SOURCED.add("foo")
    app_list.save([{"where": RPM_BOX, "package": "foo", "title": "Foo", **earlier}])
    install(world)
    assert app_list.load()[0]["updates"] is expected


def test_a_hardware_rule_kept_from_an_earlier_install_stays_listed(world):
    app_list.save([{"where": RPM_BOX, "package": "foo", "title": "Foo", "rules": True}])
    install(world)
    assert app_list.load()[0]["rules"] is True


def test_another_boxs_entry_for_the_same_package_is_not_the_earlier_one(world):
    app_list.save([{"where": DEB_BOX, "package": "foo", "title": "Foo", "rules": True, "updates": True}])
    install(world)
    entry = next(e for e in app_list.load() if e["where"] == RPM_BOX)
    assert (entry["rules"], entry["updates"]) == (False, False)


def test_the_person_is_told_where_to_find_it_and_how_it_updates(world):
    assert install(world) == 0
    assert world.screen.notified == ["Foo is installed."]
    text = world.screen.said[0][1]
    assert text.startswith("Foo is installed. WHERE\n\n")
    assert text.endswith(NO_UPDATES)


def test_a_package_that_keeps_updating_says_so(world):
    app_list.save([{"where": RPM_BOX, "package": "foo", "title": "Foo", "updates": True}])
    install(world)
    assert world.screen.said[0][1] == "Foo is installed. WHERE\n\nUPDATES"


@pytest.mark.parametrize(("mode", "done"), [
    ("reinstall", "Foo is reinstalled."),
    ("update", "Foo is updated to version 2.0-1."),
    ("older", "Foo is now version 2.0-1."),
    ("install", "Foo is installed."),
])
def test_the_done_message_follows_the_mode_and_hides_the_epoch(world, mode, done):
    install(world, mode=mode)
    assert world.screen.notified == [done]
    assert world.screen.said[0][1].startswith(done + " WHERE")


def test_a_device_rule_that_goes_on_is_noted_and_listed(world):
    assert install(world, info={"safe_rules": {"/r.rules": "text"}}) == 0
    assert world.screen.said[0][1] == ("Foo is installed. WHERE\n\nUnplug the device and plug it back in so it works."
                                       f"\n\n{NO_UPDATES}")
    assert app_list.load()[0]["rules"] is True


def test_a_device_rule_that_fails_says_why_and_is_not_listed(world):
    world.rule_ok = False
    install(world, info={"safe_rules": {"/r.rules": "text"}})
    assert "The device rule wasn't added, so the device may not work.\ndetails" in world.screen.said[0][1]
    assert app_list.load()[0]["rules"] is False


def test_parts_that_will_not_work_in_the_box_are_listed(world):
    install(world, info={"notes": ["system settings (these will not apply)"]})
    assert "In the box, these won't work:\n  - system settings (these will not apply)" in world.screen.said[0][1]


def test_rule_and_notes_come_before_the_update_line_in_that_order(world):
    notes = ["parts that need administrator rights (these may not work)"]
    install(world, info={"safe_rules": {"/r.rules": "t"}, "notes": notes})
    text = world.screen.said[0][1]
    assert text.index("Unplug") < text.index("In the box, these won't work:") < text.index(NO_UPDATES)


@pytest.fixture
def system(world, monkeypatch):
    """Adding to the system: Fedora has no copy of the package unless told; what waits for the restart is noted."""
    world.fedora = ""
    world.pending, world.offers = [], []
    stub(monkeypatch, targets, fedora_package_version=lambda name: world.fedora)
    stub(monkeypatch, after_restart, add_pending=world.pending.append,
         offer=lambda title, note: world.offers.append((title, note)))
    return world


def add_to_system(world, kind="rpm", **options):
    pkg, _info = staged_package(world, kind, None)
    return targets.install_system(pkg, "Foo", **options)


def test_a_file_is_layered_on_the_system_and_listed(system):
    assert add_to_system(system) == 0
    text, steps = system.runs[0]
    assert text == "Adding Foo to the system. This can take a few minutes."
    assert steps == [["rpm-ostree", "install", "--idempotent", str(system.tmp_path / "cache" / "foo.rpm")]]
    assert system.screen.notified == ["Adding Foo to the system. A progress window shows it."]
    assert app_list.load() == [{"title": "Foo", "package": "foo", "nevra": "foo-1:2.0-1.x86_64", "where": "system",
                                "version": "1:2.0-1"}]


def test_what_is_to_happen_after_the_restart_is_queued_with_the_printer_and_services(system):
    add_to_system(system, printer=True, services=True)
    assert system.pending == [{"title": "Foo", "package": "foo", "printer": True, "version": "1:2.0-1",
                               "services": True}]
    assert system.offers[0][0] == "Foo"


def test_a_file_that_cannot_be_layered_says_so_and_is_not_listed(system):
    system.run_results = [False]
    assert add_to_system(system) == FAILED_EXIT
    assert system.failed_names() == ["Adding Foo to the system"]
    assert not app_list.load()
    assert not system.pending


def test_a_deb_goes_straight_to_the_system_without_asking_fedora(system, monkeypatch):
    stub(monkeypatch, targets, fedora_package_version=lambda name: pytest.fail("Fedora was asked"))
    assert add_to_system(system, "deb") == 0
    assert not system.screen.asked


def test_when_fedora_has_the_package_the_person_can_install_it_from_there(system, monkeypatch):
    system.fedora = "3.0-1"
    system.screen.answers = ["ok"]
    stub(monkeypatch, installed, compare=0)
    stub(monkeypatch, targets, install_from_fedora=lambda *args: ("fedora", args))
    pkg, _info = staged_package(system, "rpm", None)
    assert targets.install_system(pkg, "Foo", True, True) == ("fedora", (pkg, "Foo", True, "3.0-1", True))
    assert not system.runs


def test_the_files_own_version_is_used_when_the_person_prefers_it(system, monkeypatch):
    system.fedora = "3.0-1"
    system.screen.answers = ["extra"]
    stub(monkeypatch, installed, compare=1)
    assert add_to_system(system) == 0
    assert "Your file is newer than Fedora's." in system.screen.asked[0][0]
    assert system.runs[0][1][0][:2] == ["rpm-ostree", "install"]


def test_cancelling_the_question_about_fedora_installs_nothing(system, monkeypatch):
    system.fedora = "3.0-1"
    system.screen.answers = [None]
    stub(monkeypatch, installed, compare=-1)
    assert add_to_system(system) == FAILED_EXIT
    assert not system.runs


def update_on_system(world):
    pkg, _info = staged_package(world, "rpm", None)
    return targets.update_system(pkg, "Foo")


def test_a_newer_file_swaps_out_the_layered_one_in_one_step(system):
    app_list.save([{"where": "system", "package": "foo", "title": "Foo", "nevra": "foo-1.0-1.x86_64"}])
    assert update_on_system(system) == 0
    text, steps = system.runs[0]
    staged = str(system.tmp_path / "cache" / "foo.rpm")
    assert text == "Updating Foo on the system. This can take a few minutes."
    assert steps == [["rpm-ostree", "uninstall", "foo-1.0-1.x86_64", "--install", staged]]
    assert system.screen.notified == ["Updating Foo on the system. A progress window shows it.",
                                      "Foo is updated. Restart to use the new version."]
    assert system.screen.restarts == [("Foo is updated. Restart to use the new version.", "")]
    assert app_list.load()[0]["version"] == "1:2.0-1"


def test_an_update_nothing_is_queued_for_a_printer_or_services(system):
    update_on_system(system)
    assert system.pending == [{"title": "Foo", "package": "foo", "printer": False, "version": "1:2.0-1",
                               "services": False}]
    assert not system.offers


def test_an_update_of_a_package_not_listed_names_the_package(system):
    update_on_system(system)
    assert system.runs[0][1][0][:3] == ["rpm-ostree", "uninstall", "foo"]


def test_an_update_that_fails_says_so_and_changes_nothing(system):
    system.run_results = [False]
    assert update_on_system(system) == FAILED_EXIT
    assert system.failed_names() == ["Updating Foo on the system"]
    assert not app_list.load()
    assert not system.pending
