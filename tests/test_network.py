import evenkeel_os_network as network


def test_fields_splits_on_colons():
    assert network.fields("Home:wifi:yes") == ["Home", "wifi", "yes"]


def test_fields_keeps_escaped_colons_and_backslashes():
    assert network.fields(r"Cafe\: Free:a\\b:") == ["Cafe: Free", "a\\b", ""]


def test_kinds_are_stable_names_with_separate_screen_text():
    assert network.KIND_NAMES == {network.WIFI: "Wi-Fi", network.WIRED: "Wired"}
