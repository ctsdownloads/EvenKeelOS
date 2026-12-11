import runpy
import sys

import evenkeel_os_appearance as appearance
import pytest

ARCTIC = 70        # latitudes north of this have a polar night in December


def test_the_look_and_feel_build_check_passes_on_this_code(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["check-appearance.py", "build_files"])
    runpy.run_path("build_files/check-appearance.py", run_name="__main__")
    assert capsys.readouterr().out.startswith("Look and feel: sunset and sunrise right in 4 places")


def test_a_look_and_feel_that_breaks_fails_the_build(monkeypatch):
    real = appearance.sun_times
    # Svalbard in December gets a sunrise.
    monkeypatch.setattr(appearance, "sun_times",
                        lambda lat, lon, day: "sunrise" if lat > ARCTIC else real(lat, lon, day))
    monkeypatch.setattr(sys, "argv", ["check-appearance.py", "build_files"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path("build_files/check-appearance.py", run_name="__main__")
    assert stopped.value.code == "ERROR: Look and feel, light and dark and slideshow:\n  the polar night has a sunrise"


def test_a_damaged_settings_file_that_is_not_put_right_fails_the_build(monkeypatch):
    real = appearance.load

    def load():
        settings = real()
        settings["every"] = "week"
        return settings

    monkeypatch.setattr(appearance, "load", load)
    monkeypatch.setattr(sys, "argv", ["check-appearance.py", "build_files"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path("build_files/check-appearance.py", run_name="__main__")
    assert stopped.value.code.startswith(
        "ERROR: Look and feel, light and dark and slideshow:\n  settings file 'null' gives")
