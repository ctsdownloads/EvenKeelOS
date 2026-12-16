"""The build's kernel pick: the installed kernel; an old folder left behind goes only if no package owns it."""
import pytest
from shell_stand_ins import BUILD_FILES

NEW, OLD = "7.3.9-300.fc45.x86_64", "7.3.8-300.fc45.x86_64"
RPM = """if [ "$1" = -q ]; then [ -n "$KERNELS" ] || exit 1; printf '%s\\n' $KERNELS; exit 0; fi
case " $OWNED " in *" $2 "*) exit 0 ;; esac
exit 1"""


@pytest.fixture
def kernels(box):
    box.modules = box.root / "modules"
    for version in (NEW, OLD):
        (box.modules / version).mkdir(parents=True)
    (box.modules / NEW / "vmlinuz").write_text("kernel")
    (box.modules / OLD / "initramfs.img").write_text("left behind")
    box.stand_in("rpm", RPM)
    box.script = box.program(BUILD_FILES / "one-kernel.sh", {"/usr/lib/modules": box.modules})
    return box


def test_the_installed_kernel_is_kept_and_a_folder_no_package_owns_is_removed(kernels):
    done = kernels.execute(kernels.script, KERNELS=NEW, OWNED=str(kernels.modules / NEW / "vmlinuz"))
    assert (done.returncode, done.stdout) == (0, f"{NEW}\n")
    assert f"Removing {kernels.modules / OLD}: a kernel update during the build left it behind" in done.stderr
    assert sorted(path.name for path in kernels.modules.iterdir()) == [NEW]


def test_a_left_folder_with_a_file_a_package_owns_stops_the_build_and_is_kept(kernels):
    owned = kernels.modules / OLD / "initramfs.img"
    done = kernels.execute(kernels.script, KERNELS=NEW, OWNED=str(owned))
    assert done.returncode == 1 and done.stdout == ""
    assert f"an installed package owns {owned}" in done.stderr
    assert owned.exists()


@pytest.mark.parametrize(("installed", "error"), [
    ("", "ERROR: no kernel is installed"),
    (f"{NEW} {OLD}", f"ERROR: expected exactly one installed kernel, found: {NEW} {OLD}"),
    ("7.4.0-100.fc45.x86_64", "ERROR: the installed kernel 7.4.0-100.fc45.x86_64 has no folder in"),
])
def test_no_kernel_two_kernels_or_a_kernel_without_its_folder_stops_the_build(kernels, installed, error):
    done = kernels.execute(kernels.script, KERNELS=installed, OWNED="")
    assert done.returncode == 1 and done.stdout == ""
    assert done.stderr.startswith(error)
    assert sorted(path.name for path in kernels.modules.iterdir()) == sorted([NEW, OLD])
