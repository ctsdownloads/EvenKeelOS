"""build.sh runs every step in build-steps/, once each and in order, and nothing else is a step."""
import re

from shell_stand_ins import BUILD_FILES


def test_build_sh_runs_every_step_once_in_order_with_shellchecks_path_for_each():
    build = (BUILD_FILES / "build.sh").read_text(encoding="utf-8")
    steps = sorted(p.name for p in (BUILD_FILES / "build-steps").glob("*.sh"))
    assert re.findall(r"^\. /ctx/build-steps/(\S+)$", build, re.M) == steps
    assert re.findall(r"^# shellcheck source=build_files/build-steps/(\S+)$", build, re.M) == steps
    assert len(steps) > 1
