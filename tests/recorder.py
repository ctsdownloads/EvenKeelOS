"""Stand-in toolkit classes that keep what the tests look at."""


def recording(toolkit_class, made):
    """The toolkit class, keeping every widget made from it in made."""
    class Kept(toolkit_class):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            made.append(self)
    return Kept
