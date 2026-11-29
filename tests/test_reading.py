import gzip
import io
import tarfile

import pytest
from evenkeel_os_packages import common, reading

NEEDS = reading.NEEDS
OBJ_M_MAKEFILE = "obj-m += hello.o\n"
APP = "[Desktop Entry]\nName=Foo\nExec=foo\n"
SAFE_RULE = 'SUBSYSTEM=="usb", ATTRS{idVendor}=="1234", TAG+="uaccess"\n'
PROGRAM_RULE = 'ACTION=="add", RUN+="/usr/bin/tool"\n'
FIRST_TEN_BINS = 10


def make_tar(members, compress=False):
    """members: (name, text), or (name, None) for a folder, or (name, ("link", target)) for a symbolic link."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, content in members:
            info = tarfile.TarInfo(name)
            if content is None:
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            elif isinstance(content, tuple):
                info.type, info.linkname = tarfile.SYMTYPE, content[1]
                tar.addfile(info)
            else:
                data = content.encode()
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    return gzip.compress(buffer.getvalue()) if compress else buffer.getvalue()


def ar_member(name, body):
    head = name.encode().ljust(16) + b"0".ljust(12) + b"0".ljust(6) + b"0".ljust(6) + b"100644".ljust(8)
    return head + str(len(body)).encode().ljust(10) + b"`\n" + body + (b"\n" if len(body) % 2 else b"")


def write_deb(path, control="Package: foo\nVersion: 1.2-3\nArchitecture: amd64\nMaintainer: Joe <j@x>\n", **parts):
    """A .deb: scripts={'postinst': text}, data=[members]; control_tar or data_tar replace those parts as bytes."""
    scripts = [(f"./{name}", text) for name, text in parts.get("scripts", {}).items()]
    control_members = [("./control", control), ("./", None), *scripts]
    members = [ar_member("debian-binary", b"2.0\n")]
    if "control_tar" not in parts or parts["control_tar"] is not None:
        members.append(ar_member("control.tar.gz", parts.get("control_tar", make_tar(control_members, compress=True))))
    if "data_tar" not in parts or parts["data_tar"] is not None:
        data = parts.get("data", [("./usr/bin/foo", "bin")])
        members.append(ar_member("data.tar", parts.get("data_tar", make_tar(data))))
    path.write_bytes(parts.get("magic", b"!<arch>\n") + b"".join(members))
    return path


def read(path):
    pkg = reading.Package(path)
    reading.read_deb(pkg)
    return pkg


def test_a_deb_is_read_for_its_name_version_maker_and_files(tmp_path):
    pkg = read(write_deb(tmp_path / "foo.deb", data=[("./usr/", None), ("./usr/bin/foo", "bin"), ("./lib/x.so", "so")]))
    fields = (pkg.kind, pkg.name, pkg.version, pkg.evr, pkg.arch, pkg.vendor)
    assert fields == ("deb", "foo", "1.2-3", "1.2-3", "amd64", "Joe <j@x>")
    assert pkg.files == ["/usr/bin/foo", "/usr/lib/x.so"]


def test_a_deb_depends_and_scripts_are_joined_in_lower_case(tmp_path):
    control = "Package: foo\nDepends: LibC6 (>= 2),\n LibFoo\nPre-Depends: DPKG\nDescription: x\n y\n"
    scripts = {"postinst": "Run THIS", "prerm": "And That", "other": "ignored"}
    path = write_deb(tmp_path / "foo.deb", control, scripts=scripts)
    pkg = read(path)
    assert pkg.depends == "libc6 (>= 2),\n libfoo dpkg"
    assert sorted(pkg.scripts.split("\n")) == ["and that", "run this"]


def test_a_deb_without_scripts_or_depends_has_empty_ones(tmp_path):
    pkg = read(write_deb(tmp_path / "foo.deb", "Package: foo\n"))
    assert (pkg.depends.strip(), pkg.scripts, pkg.version, pkg.arch, pkg.vendor) == ("", "", "", "", "")


def test_a_deb_field_name_in_any_case_is_read(tmp_path):
    assert read(write_deb(tmp_path / "foo.deb", "PACKAGE: Foo\n")).name == "Foo"


def test_a_deb_part_of_odd_size_does_not_hide_the_next_one(tmp_path):
    odd = make_tar([("./usr/bin/odd", "x" * 1)]) + b"\0" * 3
    assert len(odd) % 2 == 1
    pkg = read(write_deb(tmp_path / "foo.deb", data_tar=odd))
    assert pkg.files == ["/usr/bin/odd"]


def test_a_deb_launcher_text_is_kept_and_a_linked_one_shares_it(tmp_path):
    launcher, link = "./usr/share/applications/foo.desktop", "./usr/share/applications/link.desktop"
    data = [(launcher, APP), (link, ("link", "foo.desktop"))]
    pkg = read(write_deb(tmp_path / "foo.deb", data=data))
    assert pkg.texts == {"/usr/share/applications/foo.desktop": APP, "/usr/share/applications/link.desktop": APP}


@pytest.mark.parametrize(("parts", "words"), [
    ({"magic": b"garbage!"}, "it is not a .deb package"),
    ({"control_tar": None}, "the .deb is incomplete"),
    ({"data_tar": None}, "the .deb is incomplete"),
    ({"control": "Version: 1\n"}, "the .deb has no package name"),
])
def test_a_deb_that_is_wrong_says_what_is_wrong(tmp_path, parts, words):
    with pytest.raises(ValueError, match=words):
        read(write_deb(tmp_path / "bad.deb", **parts))


def test_a_deb_cut_short_stops_at_the_last_whole_part(tmp_path):
    path = write_deb(tmp_path / "foo.deb")
    path.write_bytes(path.read_bytes()[:20])
    with pytest.raises(ValueError, match="incomplete"):
        read(path)


def package(files=(), texts=None, depends="", scripts="", name="foo"):
    pkg = reading.Package("/x/foo.rpm")
    pkg.kind, pkg.name, pkg.files, pkg.texts = "rpm", name, list(files), texts or {}
    pkg.depends, pkg.scripts = depends, scripts
    return pkg


def app_files(name="foo"):
    path = f"/usr/share/applications/{name}.desktop"
    return [path], {path: APP}


def sort_of(files=(), texts=None, **fields):
    info = reading.classify(package(files, texts, **fields))
    return info["blocking"], info["notes"]


@pytest.mark.parametrize(("files", "texts", "fields"), [
    (["/usr/lib/modules/6.1/extra/x.ko"], {}, {}),
    (["/usr/src/akmods/x"], {}, {}),
    (["/etc/modprobe.d/x.conf"], {}, {}),
    (["/etc/dkms/x"], {}, {}),
    (["/opt/x/mod.ko.zst"], {}, {}),
    (["/usr/src/foo-1/dkms.conf"], {}, {}),
    ([], {}, {"depends": "bash, dkms"}),
    ([], {}, {"depends": "linux-headers-generic"}),
    (["/opt/x/Makefile"], {"/opt/x/Makefile": OBJ_M_MAKEFILE}, {}),
    ([], {}, {"scripts": "modprobe vboxdrv\n"}),
    ([], {}, {"scripts": "echo done; dkms add x\n"}),
])
def test_a_driver_is_found_in_files_dependencies_makefiles_and_scripts(files, texts, fields):
    assert sort_of(files, texts, **fields) == ([NEEDS["driver"]], [])


@pytest.mark.parametrize(("files", "texts", "fields"), [
    (["/usr/src/foo-1/other"], {}, {}),
    (["/opt/x/Makefile"], {"/opt/x/Makefile": "all:\n\techo hi\n"}, {}),
    ([], {}, {"depends": "dkms-foo"}),
    ([], {}, {"scripts": "echo hi\n"}),
])
def test_things_that_only_look_like_a_driver_are_not_one(files, texts, fields):
    assert sort_of(files, texts, **fields) == ([], [])


@pytest.mark.parametrize(("files", "key"), [
    (["/usr/lib/firmware/x.bin"], "firmware"),
    (["/usr/lib/cups/filter/rastertox"], "printer"),
    (["/usr/share/cups/model/x.ppd"], "printer"),
    (["/opt/epson/driver.ppd.gz"], "printer"),
    (["/opt/foo/cupswrapper/wrapper"], "printer"),
    (["/etc/sane.d/x.conf"], "scanner"),
    (["/usr/lib64/sane/libsane-x.so"], "scanner"),
    (["/usr/lib/x86_64-linux-gnu/sane/libsane-x.so"], "scanner"),
    (["/etc/pam.d/x"], "login"),
    (["/etc/sudoers.d/x"], "login"),
    (["/usr/share/selinux/x"], "login"),
    (["/usr/lib64/security/pam_x.so"], "login"),
    (["/usr/lib/NetworkManager/conf.d/x.conf"], "network"),
    (["/etc/firewalld/x.xml"], "network"),
])
def test_parts_a_box_cannot_give_are_found_by_where_their_files_go(files, key):
    assert sort_of(files) == ([NEEDS[key]], [])


def test_a_printer_example_file_in_the_docs_is_not_a_driver():
    assert sort_of(["/usr/share/doc/x/example.ppd"]) == ([], [])


def test_a_script_that_adds_a_printer_is_a_printer_driver():
    assert sort_of(scripts="lpadmin -p Office -E\n") == ([NEEDS["printer"]], [])
    assert sort_of(scripts="# lpadmin -p Office\n") == ([], [])


def test_blocking_parts_come_in_a_fixed_order_whatever_the_files():
    files = ["/etc/firewalld/x", "/usr/lib/firmware/x", "/etc/pam.d/x", "/usr/lib/modules/6/x.ko", "/etc/sane.d/x"]
    expected = [NEEDS[key] for key in ("driver", "firmware", "scanner", "login", "network")]
    assert sort_of(files) == (expected, [])


@pytest.mark.parametrize(("files", "text"), [
    (["/usr/lib/sysctl.d/x.conf"], "system settings (these will not apply)"),
    (["/etc/udev/hwdb.d/x.hwdb"], "system settings (these will not apply)"),
    (["/usr/share/polkit-1/rules.d/x"], "parts that need administrator rights (these may not work)"),
    (["/etc/polkit-1/x"], "parts that need administrator rights (these may not work)"),
])
def test_settings_and_administrator_parts_are_only_notes(files, text):
    assert sort_of(files) == ([], [text])


def test_notes_keep_their_order_when_there_are_several():
    apps, texts = app_files()
    files = ["/usr/share/polkit-1/x", "/usr/lib/sysctl.d/x", "/usr/lib/systemd/user/u.service",
             "/usr/lib/systemd/system/x.service", *apps]
    assert sort_of(files, texts) == ([], [NEEDS["service"], NEEDS["user_service"],
                                           "system settings (these will not apply)",
                                           "parts that need administrator rights (these may not work)"])


@pytest.mark.parametrize("path", [
    "/usr/lib/systemd/system/x.service", "/etc/systemd/system/x.socket", "/usr/lib/systemd/system/x.timer",
    "/usr/lib/systemd/system/x.path", "/etc/init.d/x", "/usr/share/dbus-1/system-services/x.service",
    "/usr/share/dbus-1/system.d/x.conf", "/etc/dbus-1/system.d/x.conf",
])
def test_a_service_blocks_a_package_with_no_app_and_is_a_note_for_one_with_an_app(path):
    assert sort_of([path]) == ([NEEDS["service"]], [])
    apps, texts = app_files()
    assert sort_of([path, *apps], texts) == ([], [NEEDS["service"]])


def test_a_unit_that_is_not_a_service_kind_is_not_a_service():
    assert sort_of(["/usr/lib/systemd/system/x.target"]) == ([], [])


def classify_with_script(script, files=("/usr/lib/systemd/system/x.service",), texts=None):
    return reading.classify(package(files, texts, scripts=script))


@pytest.mark.parametrize(("script", "turns_on"), [
    ("systemctl enable x.service\n", True),
    ("systemctl reenable x.service\n", True),
    ("systemctl start x.service\n", False),
    ("systemctl restart x.service\n", False),
])
def test_a_script_that_turns_on_a_system_service_makes_it_needed(script, turns_on):
    info = classify_with_script(script)
    assert info["blocking"] == [NEEDS["needed_service"]]
    assert info["turns_on"] is turns_on


def test_a_script_line_that_is_only_a_comment_turns_nothing_on():
    info = classify_with_script("# systemctl enable x.service\n   # systemctl start x\n")
    assert info["blocking"] == [NEEDS["service"]]
    assert info["turns_on"] is False


def test_the_script_is_read_line_by_line_and_blanks_do_nothing():
    info = classify_with_script("echo hi\n\n  systemctl enable x.service  \n")
    assert (info["blocking"], info["turns_on"]) == ([NEEDS["needed_service"]], True)


def test_a_script_cannot_turn_on_a_service_the_package_does_not_have():
    info = classify_with_script("systemctl enable other.service\n", files=["/usr/bin/x"])
    assert (info["blocking"], info["turns_on"]) == ([], False)


@pytest.mark.parametrize("script", ["systemctl --user enable u.service\n", "systemctl --global start u.service\n"])
def test_a_script_that_turns_on_a_user_service_makes_it_needed(script):
    info = classify_with_script(script, files=["/usr/lib/systemd/user/u.service"])
    assert info["blocking"] == [NEEDS["needed_service"]]


def test_a_user_service_reload_lets_its_own_service_start():
    info = classify_with_script("systemctl --user daemon-reload\n", files=["/usr/lib/systemd/user/u.service"])
    assert (info["blocking"], info["turns_on"]) == ([NEEDS["needed_service"]], False)


def test_a_reload_without_a_user_service_turns_nothing_on():
    assert classify_with_script("systemctl --user daemon-reload\n", files=["/usr/bin/x"])["blocking"] == []
    unit = ["/usr/lib/systemd/user/u.service"]
    assert classify_with_script("systemctl daemon-reload\n", files=unit)["blocking"] == []


def test_a_user_service_alone_is_a_note():
    assert sort_of(["/usr/lib/systemd/user/u.service"]) == ([], [NEEDS["user_service"]])


def test_a_user_unit_that_is_not_a_service_is_ignored():
    assert sort_of(["/usr/lib/systemd/user/u.socket"]) == ([], [])


def test_a_preset_that_enables_a_service_makes_it_needed_but_not_enabled_by_the_script():
    files = ["/usr/lib/systemd/system/x.service", "/usr/lib/systemd/system-preset/90-x.preset"]
    info = reading.classify(package(files, {files[1]: "enable x.service\n"}))
    assert (info["blocking"], info["turns_on"]) == ([NEEDS["needed_service"]], False)


def test_a_preset_that_disables_leaves_the_service_optional():
    files = ["/usr/lib/systemd/system/x.service", "/usr/lib/systemd/system-preset/90-x.preset"]
    assert reading.classify(package(files, {files[1]: "disable x.service\n"}))["blocking"] == [NEEDS["service"]]


def test_a_rule_that_runs_a_program_blocks_unless_there_is_an_app():
    path = "/usr/lib/udev/rules.d/70-x.rules"
    assert sort_of([path], {path: PROGRAM_RULE}) == ([NEEDS["programrules"]], [])
    apps, texts = app_files()
    assert sort_of([path, *apps], {path: PROGRAM_RULE, **texts}) == ([], [NEEDS["programrules"]])


def test_safe_rules_are_listed_and_an_empty_rule_file_is_not_safe():
    safe, empty = "/usr/lib/udev/rules.d/70-x.rules", "/etc/udev/rules.d/71-y.rules"
    info = reading.classify(package([safe, empty], {safe: SAFE_RULE, empty: ""}))
    assert info["safe_rules"] == {safe: SAFE_RULE}
    assert info["blocking"] == [NEEDS["programrules"]]


def test_a_package_of_only_safe_rules_and_docs_is_rules_only():
    rule = "/usr/lib/udev/rules.d/70-x.rules"
    docs = ["/usr/share/doc/x/README", "/usr/share/licenses/x/LICENSE", "/usr/share/man/man1/x.1"]
    info = reading.classify(package([rule, *docs], {rule: SAFE_RULE}))
    assert info["rules_only"] is True
    assert info["source_only"] is False


@pytest.mark.parametrize("more", [["/usr/bin/x"], ["/usr/lib/firmware/x.bin"]])
def test_a_rule_with_anything_else_in_the_package_is_not_rules_only(more):
    rule = "/usr/lib/udev/rules.d/70-x.rules"
    assert reading.classify(package([rule, *more], {rule: SAFE_RULE}))["rules_only"] is False


def test_a_package_with_no_rules_is_not_rules_only():
    assert reading.classify(package(["/usr/share/doc/x/README"]))["rules_only"] is False


def repo_package(repo_text, path="/etc/yum.repos.d/x.repo", more=(), kind="rpm"):
    pkg = package([path, *more], {path: repo_text})
    pkg.kind = kind
    return pkg


def test_a_package_of_only_a_repository_and_its_key_is_source_only(monkeypatch):
    monkeypatch.setattr(common, "fedora_version", lambda: "44")
    monkeypatch.setattr(reading.platform, "machine", lambda: "x86_64")
    text = ("[repo-a]\nname=Repo A $releasever $basearch\nenabled=1\n[repo-b]\nname=B\nenabled=0\n"
            "[repo-c]\nbaseurl=http://x\n")
    info = reading.classify(repo_package(text, more=["/etc/pki/rpm-gpg/RPM-GPG-KEY-x", "/usr/share/doc/x/README"]))
    assert info["source_only"] is True
    assert info["sources"] == [("repo-a", "Repo A 44 x86_64", True), ("repo-b", "B", False), ("repo-c", "repo-c", True)]
    assert info["rules_only"] is False


@pytest.mark.parametrize("value", ["0", "false", "no"])
def test_a_repository_switched_off_is_listed_as_off(value):
    info = reading.classify(repo_package(f"[r]\nname=R\nenabled={value}\n"))
    assert info["sources"] == [("r", "R", False)]


def test_a_deb_source_file_gives_its_address(monkeypatch):
    text = "deb [arch=amd64] https://example.com/apt stable main\ndeb http://other.org/x y z\n"
    info = reading.classify(repo_package(text, "/etc/apt/sources.list.d/x.list", ["/usr/share/keyrings/x.gpg"], "deb"))
    assert info["sources"] == [("https://example.com/apt", "example.com", True),
                               ("http://other.org/x", "other.org", True)]
    assert info["source_only"] is True


def test_a_deb_822_source_file_gives_its_address():
    text = "Types: deb\nURIs: https://ex.org/deb\nSuites: stable\n"
    info = reading.classify(repo_package(text, "/etc/apt/sources.list.d/x.sources", kind="deb"))
    assert info["sources"] == [("https://ex.org/deb", "ex.org", True)]


@pytest.mark.parametrize("more", [["/usr/bin/x"], ["/usr/lib/firmware/x.bin"]])
def test_a_repository_with_anything_else_is_not_source_only(more):
    info = reading.classify(repo_package("[r]\nname=R\n", more=more))
    assert info["source_only"] is False


def test_a_package_without_a_repository_has_no_sources():
    info = reading.classify(package(["/etc/pki/rpm-gpg/x"]))
    assert (info["source_only"], info["sources"]) == (False, [])


def test_one_app_gives_its_own_name_as_the_title():
    apps, texts = app_files()
    info = reading.classify(package(apps, texts, name="foo-package"))
    assert (info["title"], info["apps"]) == ("Foo", {apps[0]: "Foo"})


def test_several_apps_give_the_capitalized_package_name():
    one, texts_one = app_files("a")
    two, texts_two = app_files("b")
    assert reading.classify(package(one + two, {**texts_one, **texts_two}, name="foo-suite"))["title"] == "Foo-suite"


def test_no_apps_give_the_package_name():
    assert reading.classify(package(["/usr/bin/x"], name="foo-tool"))["title"] == "foo-tool"


def test_a_launcher_without_a_name_uses_its_file_name_and_hidden_ones_are_left_out():
    shown, hidden = "/usr/share/applications/shown.desktop", "/usr/share/applications/h.desktop"
    plain = "/usr/share/other/x.desktop"
    texts = {shown: "[Desktop Entry]\nExec=x\n", hidden: "[Desktop Entry]\nName=H\nNoDisplay=true\n", plain: APP}
    files = [shown, hidden, plain, "/usr/share/applications/nofile.desktop"]
    assert reading.classify(package(files, texts))["apps"] == {shown: "shown"}


def test_the_first_ten_programs_in_usr_bin_are_listed_in_order():
    files = [f"/usr/bin/p{n:02d}" for n in range(FIRST_TEN_BINS + 3)][::-1] + ["/usr/bin/sub/x", "/usr/sbin/s"]
    assert reading.classify(package(files))["bins"] == [f"/usr/bin/p{n:02d}" for n in range(FIRST_TEN_BINS)]


@pytest.mark.parametrize("launcher", ["pkexec foo", "sudo foo", "/usr/bin/gksu foo", "kdesu foo", "su-to-root foo"])
def test_an_app_that_starts_as_root_needs_root(launcher):
    apps, _texts = app_files()
    texts = {apps[0]: f"[Desktop Entry]\nName=Foo\nExec={launcher}\n"}
    assert reading.classify(package(apps, texts))["needs_root"] is True


def test_an_app_that_starts_normally_does_not_need_root():
    apps, texts = app_files()
    assert reading.classify(package(apps, texts))["needs_root"] is False


POLICY = '<annotate key="org.freedesktop.policykit.exec.path">{path}</annotate>'


def test_a_polkit_policy_for_a_program_in_the_package_needs_root():
    apps, texts = app_files()
    policy = "/usr/share/polkit-1/actions/x.policy"
    files = [*apps, policy, "/usr/bin/helper"]
    info = reading.classify(package(files, {**texts, policy: POLICY.format(path="/usr/bin/helper")}))
    assert info["needs_root"] is True
    assert reading.classify(package(files, {**texts, policy: POLICY.format(path="/opt/none")}))["needs_root"] is False


def test_root_programs_need_an_app_to_matter():
    policy = "/usr/share/polkit-1/actions/x.policy"
    files = [policy, "/usr/bin/helper"]
    assert reading.classify(package(files, {policy: POLICY.format(path="/usr/bin/helper")}))["needs_root"] is False
