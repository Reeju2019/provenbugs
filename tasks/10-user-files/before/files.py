"""Find the files that a user may download."""

import os


def locate(folder, name):
    """Return the full path of a file in the folder."""
    return os.path.join(folder, name)
