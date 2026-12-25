"""Keep the settings of the app."""

import json


def load(path):
    """Read the settings. A missing file means no settings yet."""
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}
