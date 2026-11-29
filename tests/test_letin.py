import evenkeel_os_letin as letin


def test_port_tidies_good_ones():
    assert letin.port("8096/tcp") == "8096/tcp"
    assert letin.port("2456-2458/udp") == "2456-2458/udp"
    assert letin.port("53-53/udp") == "53/udp"


def test_port_refuses_bad_ones():
    for bad in ("", "8096", "0/tcp", "70000/tcp", "2458-2456/udp", "80/icmp", "80/tcp; rm"):
        assert letin.port(bad) == ""


def test_ports_needs_every_one_good_and_no_repeats():
    assert letin.ports(["80/tcp", "443/tcp"]) == ["80/tcp", "443/tcp"]
    assert letin.ports(["80/tcp", "80/tcp"]) is None
    assert letin.ports(["80/tcp", "nope"]) is None
    assert letin.ports([]) is None
    assert letin.ports([f"{p}/tcp" for p in range(1000, 1000 + letin.MAX_PORTS + 1)]) is None


def test_label():
    assert letin.label("  My   game  server ") == "My game server"
    assert letin.label("") == ""
    assert letin.label("bad\x07name") == ""
    assert letin.label("x" * (letin.MAX_LABEL + 1)) == ""
