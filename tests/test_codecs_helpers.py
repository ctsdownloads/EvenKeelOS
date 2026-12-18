"""The two codecs helpers, evenkeel-os-codecs-admin and evenkeel-os-codecs-setup, run on stand-in rpm-ostree and rpm."""
import json
import os
import time
import types

import pytest
from shell_stand_ins import BUILD_FILES

ADMIN = BUILD_FILES / "evenkeel-os-codecs-admin"
SETUP = BUILD_FILES / "evenkeel-os-codecs-setup"
LIB = BUILD_FILES / "evenkeel-os-codecs-lib.sh"
LIB_PATH = "/usr/libexec/evenkeel-os-codecs-lib.sh"
REQUESTED = BUILD_FILES / "evenkeel-os-requested"
REQUESTED_PATH = "/usr/libexec/evenkeel-os-requested"
WEB_OVERRIDE = ("rpm-ostree override remove noopenh264 --install openh264 --install mozilla-openh264 "
                "--install gstreamer1-plugin-openh264")
FULL_INSTALLS = "--install ffmpeg --install ffmpeg-libs --install libavdevice --install x264-libs --install x265-libs"
DAY_MINUTES = 24 * 60
SETUP_NOT_OPEN_CODE = 3


@pytest.fixture
def codecs(box, tmp_path):
    """Both helpers on a made-up computer: .admin(*args) and .setup(*args) run them; .state and .repos are folders."""
    state, repos, shared = tmp_path / "state", tmp_path / "etc-repos", tmp_path / "share"
    for folder in (repos, shared):
        folder.mkdir()
    for name in ("rpmfusion-free.repo", "rpmfusion-free-updates.repo"):
        (shared / name).write_text(f"# EvenKeelOS copy of {name}\n")
    box.stand_in("id", 'echo "${USER_ID:-0}"')
    box.stand_in("gettext", 'printf "%s" "$1"')
    box.stand_in("logger")
    box.stand_in("rpm", '[ "$1" = -q ] && grep -qx "$2" "$FAKE/installed" 2>/dev/null')
    box.stand_in("rpm-ostree", """
if [ "$1" = status ]; then cat "$FAKE/status.json"; exit 0; fi
[ -z "$OSTREE_FAILS" ] || { echo "error: could not do it"; exit 1; }
echo "done: $*" """)
    reader = box.program(REQUESTED, {'"/usr/lib/evenkeel-os"': f'"{BUILD_FILES}"'})
    lib = box.program(LIB, {"STATE=/var/lib/evenkeel-os": f"STATE={state}", "REPO_DIR=/usr/share/evenkeel-os":
                            f"REPO_DIR={shared}", "/etc/yum.repos.d": repos, REQUESTED_PATH: reader,
                            "export PATH=/usr/sbin:/usr/bin:/sbin:/bin": f"export PATH={box.bin}:/usr/bin:/bin"})
    (tmp_path / "status.json").write_text(json.dumps({"deployments": [{}]}))

    def set_up(program):
        copy = box.program(program, {LIB_PATH: lib})

        def call_program(*args, **env):
            return box.execute(copy, *args, FAKE=str(tmp_path), **env)
        return call_program

    def request(**fields):
        (tmp_path / "status.json").write_text(json.dumps({"deployments": [fields]}))

    def have(*packages):
        (tmp_path / "installed").write_text("".join(f"{name}\n" for name in packages))

    return types.SimpleNamespace(admin=set_up(ADMIN), setup=set_up(SETUP), box=box, state=state, repos=repos,
                                 request=request, have=have)


def asked(codecs):
    """What rpm-ostree was asked to change, and what was logged."""
    return [call for call in codecs.box.calls() if call.startswith(("rpm-ostree", "logger"))
            and not call.startswith("rpm-ostree status")]


def test_a_helper_run_by_an_ordinary_user_refuses(codecs):
    for program in (codecs.admin, codecs.setup):
        done = program("web", USER_ID="1000")
        assert (done.returncode, done.stdout) == (1, "This helper must run as root, through polkit.\n")
    assert asked(codecs) == []


@pytest.mark.parametrize("args", [[], ["web", "full"], ["skip"], ["everything"], ["--open"]])
def test_the_admin_helper_wants_exactly_one_known_choice(codecs, args):
    done = codecs.admin(*args)
    assert (done.returncode, done.stdout) == (2, "usage: evenkeel-os-codecs-admin web|full|remove\n")
    assert asked(codecs) == []


def test_the_admin_web_choice_swaps_in_openh264_and_logs_who_asked(codecs):
    done = codecs.admin("web", PKEXEC_UID="1000")
    assert done.returncode == 0
    assert done.stdout == "done: override remove noopenh264 --install openh264 --install mozilla-openh264 " \
                          "--install gstreamer1-plugin-openh264\n"
    assert asked(codecs) == ["logger -t evenkeel-os-codecs -- admin choice 'web' requested by uid 1000", WEB_OVERRIDE]


def test_web_video_already_chosen_is_not_asked_for_again(codecs):
    codecs.request(**{"requested-base-removals": ["noopenh264"]})
    done = codecs.admin("web")
    assert (done.returncode, done.stdout) == (0, "Web video is already installed. Restart if you have not yet.\n")
    assert not [call for call in asked(codecs) if call.startswith("rpm-ostree")]


def test_the_full_codecs_copy_the_repositories_and_replace_the_free_ffmpeg_packages(codecs):
    codecs.have("ffmpeg-free", "libavcodec-free", "unrelated")
    done = codecs.admin("full")
    assert done.returncode == 0
    assert sorted(path.name for path in codecs.repos.iterdir()) == ["rpmfusion-free-updates.repo",
                                                                    "rpmfusion-free.repo"]
    assert asked(codecs)[-1] == f"rpm-ostree override remove ffmpeg-free libavcodec-free {FULL_INSTALLS}"


def test_the_full_codecs_when_nothing_free_is_installed_only_install(codecs):
    codecs.admin("full")
    assert asked(codecs)[-1] == f"rpm-ostree override remove {FULL_INSTALLS}"


def test_the_full_codecs_already_chosen_are_not_asked_for_again(codecs):
    codecs.request(**{"requested-base-removals": ["ffmpeg-free"]})
    done = codecs.admin("full")
    assert done.returncode == 0
    assert done.stdout == "The full codecs are already installed. Restart if you have not yet.\n"
    assert not list(codecs.repos.iterdir())


def test_a_failed_full_change_takes_the_repositories_back_and_says_nothing_was_left(codecs):
    done = codecs.admin("full", OSTREE_FAILS="yes")
    assert done.returncode == 1
    assert done.stdout.endswith("error: could not do it\nThe change was not made, and nothing was left behind.\n")
    assert not list(codecs.repos.iterdir())
    assert "logger -t evenkeel-os-codecs" in codecs.box.calls()


def test_a_failed_web_change_shows_the_error_and_exits_with_failure(codecs):
    done = codecs.admin("web", OSTREE_FAILS="yes")
    assert (done.returncode, done.stdout) == (1, "error: could not do it\n")


def test_remove_resets_the_overrides_and_uninstalls_what_was_added(codecs):
    codecs.request(**{"requested-base-removals": ["ffmpeg-free", "noopenh264", "other"],
                      "requested-packages": ["ffmpeg", "openh264", "other"]})
    (codecs.repos / "rpmfusion-free.repo").write_text("# EvenKeelOS copy\n")
    (codecs.repos / "rpmfusion-free-updates.repo").write_text("# somebody else's\n")
    done = codecs.admin("remove")
    assert (done.returncode, done.stdout.splitlines()[-1]) == (0, "Removed. Restart to finish.")
    assert asked(codecs)[-1] == ("rpm-ostree override reset ffmpeg-free noopenh264 --uninstall ffmpeg "
                                 "--uninstall openh264")
    assert [path.name for path in codecs.repos.iterdir()] == ["rpmfusion-free-updates.repo"]


def test_remove_of_only_added_packages_uninstalls_them(codecs):
    codecs.request(**{"requested-packages": ["x264-libs"]})
    assert codecs.admin("remove").returncode == 0
    assert asked(codecs)[-1] == "rpm-ostree uninstall x264-libs"


def test_remove_with_nothing_chosen_changes_nothing_and_still_says_removed(codecs):
    done = codecs.admin("remove")
    assert (done.returncode, done.stdout) == (0, "Removed. Restart to finish.\n")
    assert not [call for call in asked(codecs) if call.startswith("rpm-ostree")]


def test_a_failed_remove_exits_with_failure_and_does_not_say_removed(codecs):
    codecs.request(**{"requested-packages": ["x264-libs"]})
    done = codecs.admin("remove", OSTREE_FAILS="yes")
    assert (done.returncode, "Removed" in done.stdout) == (1, False)


@pytest.mark.parametrize("args", [[], ["web", "full"], ["remove"], ["everything"]])
def test_the_setup_helper_wants_exactly_one_of_web_full_or_skip(codecs, args):
    done = codecs.setup(*args)
    assert (done.returncode, done.stdout) == (2, "usage: evenkeel-os-codecs-setup web|full|skip|--open\n")


def test_the_first_boot_opens_the_setup_window_once(codecs):
    assert codecs.setup("--open").returncode == 0
    assert (codecs.state / "codecs-setup-open").exists()
    assert codecs.box.calls()[-1] == "logger -t evenkeel-os-codecs -- setup window opened"
    codecs.box.log.unlink()
    codecs.setup("--open")
    assert asked(codecs) == []


def test_the_setup_window_is_not_opened_again_once_answered(codecs):
    codecs.state.mkdir()
    (codecs.state / "codecs-setup-done").touch()
    assert codecs.setup("--open").returncode == 0
    assert not (codecs.state / "codecs-setup-open").exists()


def open_window(codecs, age_minutes=0):
    codecs.state.mkdir(exist_ok=True)
    window = codecs.state / "codecs-setup-open"
    window.touch()
    old = time.time() - age_minutes * 60
    os.utime(window, (old, old))


@pytest.mark.parametrize("choice", ["web", "full"])
def test_a_setup_choice_is_made_and_closes_the_window(codecs, choice):
    open_window(codecs)
    done = codecs.setup(choice, PKEXEC_UID="1000")
    assert done.returncode == 0
    assert asked(codecs)[0] == f"logger -t evenkeel-os-codecs -- setup choice '{choice}' requested by uid 1000"
    assert asked(codecs)[1].startswith("rpm-ostree override remove")
    assert (codecs.state / "codecs-setup-done").exists()
    assert not (codecs.state / "codecs-setup-open").exists()
    assert asked(codecs)[-1] == f"logger -t evenkeel-os-codecs -- setup window closed after '{choice}'"


def test_skipping_closes_the_window_without_changing_anything(codecs):
    open_window(codecs)
    assert codecs.setup("skip").returncode == 0
    assert (codecs.state / "codecs-setup-done").exists()
    assert not [call for call in asked(codecs) if call.startswith("rpm-ostree")]


@pytest.mark.parametrize("choice", ["web", "full"])
def test_a_failed_setup_choice_keeps_the_window_open_and_fails(codecs, choice):
    open_window(codecs)
    assert codecs.setup(choice, OSTREE_FAILS="yes").returncode == 1
    assert (codecs.state / "codecs-setup-open").exists()
    assert not (codecs.state / "codecs-setup-done").exists()


@pytest.mark.parametrize("age", [None, DAY_MINUTES + 1])
def test_skipping_after_the_window_is_gone_or_has_run_out_is_refused(codecs, age):
    if age:
        open_window(codecs, age)
    done = codecs.setup("skip")
    assert (done.returncode, done.stdout) == (SETUP_NOT_OPEN_CODE, "The one-time setup window is already closed.\n")
    assert not (codecs.state / "codecs-setup-done").exists()


def test_a_choice_after_the_window_closed_is_still_made_but_records_nothing(codecs):
    done = codecs.setup("web")
    assert done.returncode == 0
    assert asked(codecs)[-1] == WEB_OVERRIDE
    assert not (codecs.state / "codecs-setup-done").exists()
