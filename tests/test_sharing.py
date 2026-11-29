import os
import types

import pytest

import evenkeel_os_sharing as sharing



def test_clean():
    assert sharing.clean("Photos")
    assert not sharing.clean("bad\x01name")
    assert not sharing.clean("\udcff")


def test_share_name_uses_the_folder_name():
    assert sharing.share_name("/home/m/Photos", []) == "Photos"


def test_share_name_differs_from_names_in_use():
    assert sharing.share_name("/home/m/Photos", ["photos"]) == "Photos 2"
    assert sharing.share_name("/home/m/Photos", ["Photos", "Photos 2"]) == "Photos 3"


def test_share_name_avoids_reserved_names_and_characters():
    assert sharing.share_name("/home/m/print$", []) == "print$ folder"
    assert sharing.share_name("/home/m/a:b", []) == "a b"


@pytest.fixture
def home(monkeypatch, tmp_path):
    """A home folder for the person (the account's owner is whoever runs the test)."""
    folder = os.path.realpath(tmp_path) + "/mia"
    os.mkdir(folder)
    account = types.SimpleNamespace(pw_dir=folder, pw_uid=os.getuid())

    def lookup(name):
        if name != "mia":
            raise KeyError(name)
        return account

    monkeypatch.setattr(sharing.pwd, "getpwnam", lookup)
    return folder


def make_folder(home, name):
    os.makedirs(f"{home}/{name}")
    return f"{home}/{name}"


def test_folder_problem_is_empty_for_a_folder_in_the_home_folder(home):
    assert sharing.folder_problem(make_folder(home, "Photos/2026"), "mia") == ""


def test_folder_problem_needs_a_known_person_and_an_existing_folder(home):
    assert sharing.folder_problem(f"{home}/gone", "mia") == "That folder wasn't found."
    assert sharing.folder_problem(home, "nobody") == "That folder wasn't found."


@pytest.mark.parametrize("name", ["100%", "back\\slash", "trailing ", "bad\x01name"])
def test_folder_problem_refuses_names_that_cannot_be_shared(home, name):
    assert sharing.folder_problem(make_folder(home, name), "mia") == \
        "That folder's name can't be shared. Rename it or pick another."


def test_folder_problem_refuses_a_path_with_a_shortcut_in_it(home):
    os.symlink(make_folder(home, "real"), f"{home}/link")
    assert sharing.unshareable_name(f"{home}/link")
    assert sharing.folder_problem(f"{home}/link", "mia") == \
        "That folder's name can't be shared. Rename it or pick another."


def test_unshareable_name_is_false_for_a_plain_path(home):
    assert not sharing.unshareable_name(make_folder(home, "plain"))
    assert sharing.unshareable_name("relative/path")
    assert sharing.unshareable_name("/" + "x" * sharing.MAX_PATH_LENGTH)


def test_folder_problem_refuses_a_file(home):
    open(f"{home}/notes.txt", "w").close()
    assert sharing.folder_problem(f"{home}/notes.txt", "mia") == "Pick a folder, not a file."


def test_folder_problem_wants_a_folder_inside_the_home_folder(home, tmp_path):
    outside = os.path.realpath(tmp_path) + "/elsewhere"
    os.mkdir(outside)
    assert sharing.folder_problem(home, "mia") == "Pick a folder inside your home folder."
    assert sharing.folder_problem(outside, "mia") == "Pick a folder inside your home folder."


def test_folder_problem_refuses_hidden_folders(home):
    assert sharing.folder_problem(make_folder(home, ".config"), "mia") == \
        "Hidden folders hold settings and keys. They can't be shared."
    assert sharing.folder_problem(make_folder(home, "Photos/.cache"), "mia") == \
        "Hidden folders hold settings and keys. They can't be shared."


def test_folder_problem_refuses_a_folder_that_belongs_to_someone_else(home, monkeypatch):
    other_owner = types.SimpleNamespace(pw_dir=home, pw_uid=os.getuid() + 1)
    monkeypatch.setattr(sharing.pwd, "getpwnam", lambda name: other_owner)
    assert sharing.folder_problem(make_folder(home, "Photos"), "mia") == "That folder belongs to someone else."
