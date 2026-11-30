"""What the tests of the build's own checks share."""
import pytest


def dies(function, *args):
    """The message a build check stops with."""
    with pytest.raises(SystemExit) as stopped:
        function(*args)
    return stopped.value.code
