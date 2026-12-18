"""Installing a VPN from its company's download source: the windows the person sees, and what is noted."""
import pytest
from evenkeel_os_packages import after_restart, app_list, common, installed, vpn, windows
from package_fakes import FAILED_EXIT, Runs, move_files, stub, watch

TEST_VPN = {"title": "TestVPN", "maker": "Test Co", "packages": ["testvpn"], "keys": {"any": "KEY"}}


@pytest.fixture
def installs(monkeypatch, tmp_path):
    """A VPN that isn't installed yet, asked about and accepted; the progress runs are noted."""
    move_files(monkeypatch, tmp_path)
    state = Runs()
    stub(monkeypatch, windows, run_steps=state.run_steps, failed=state.failed)
    stub(monkeypatch, vpn, load={"testvpn": TEST_VPN})
    stub(monkeypatch, installed, system_requested=["other"])
    stub(monkeypatch, common, fedora_version="45")
    state.screen = watch(monkeypatch, vpn, after_restart)
    state.screen.answers = ["ok"]
    return state


def test_an_accepted_vpn_is_added_to_the_system_with_a_progress_window_and_waits_for_the_restart(installs):
    assert vpn.install("testvpn") == 0
    assert installs.screen.notified[0] == "Adding TestVPN to the system. A progress window shows it."
    assert installs.runs == [("Adding TestVPN to the system. This can take a few minutes.",
                              [["pkexec", vpn.HELPER, "install", "testvpn"]])]
    assert app_list.load() == [{"title": "TestVPN", "package": "testvpn", "where": "system", "vpn": "testvpn"}]
    assert after_restart.pending() == [{"title": "TestVPN", "package": "testvpn", "vpn": "testvpn"}]


def test_a_vpn_that_cant_be_added_says_so_and_notes_nothing(installs):
    installs.run_results = [False]
    assert vpn.install("testvpn") == FAILED_EXIT
    assert installs.failed_names() == ["Adding TestVPN to the system"]
    assert not app_list.load()
