"""Read the settings at the start."""

import json


def read(path):
    """Return the settings, or none if there is no file yet."""
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}
