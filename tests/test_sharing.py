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
