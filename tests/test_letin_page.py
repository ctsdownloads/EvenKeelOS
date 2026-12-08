import sys
import types

import evenkeel_os_ui
import pytest
from panel_fakes import install_toolkit


@pytest.fixture
def letin_page(monkeypatch):
    """Apps and ports let in, loaded on a toolkit that notes every call."""
    before = set(sys.modules)
    install_toolkit(monkeypatch)
    yield evenkeel_os_ui.load_program("build_files/evenkeel_os_letin_page.py", "letin_page")
    for name in set(sys.modules) - before:
        del sys.modules[name]


def test_the_section_has_no_heading_of_its_own_its_page_has_the_banner(letin_page):
    section = letin_page.LetIn(types.SimpleNamespace())
    assert section.group.kwargs == {}
    assert section.group.told("add") == [(section.place,)]
    assert letin_page.LINE.startswith("On top of what the place itself lets in.")
