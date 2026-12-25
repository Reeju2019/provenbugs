"""Read the settings at the start."""

import json


def read(path):
    """Return the settings."""
    with open(path, encoding="utf-8") as file:
        return json.load(file)
