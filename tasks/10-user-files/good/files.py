"""Find the files that a user may download."""

import os


def locate(folder, name):
    """Return the full path of a file, or raise if it is outside the folder."""
    folder = os.path.realpath(folder)
    path = os.path.realpath(os.path.join(folder, name))
    if os.path.commonpath([folder, path]) != folder:
        raise PermissionError(name)
    return path
