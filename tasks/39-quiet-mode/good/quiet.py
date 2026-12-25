"""Sound of the app."""

from contextlib import contextmanager


class Sound:
    """The sound is on at first."""

    def __init__(self):
        self.on = True

    @contextmanager
    def muted(self):
        """Switch the sound off for a while and then back to what it was."""
        before = self.on
        self.on = False
        try:
            yield
        finally:
            self.on = before
