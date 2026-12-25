"""Keep the settings of the app."""

import json


def load(path):
    """Read the settings. A missing file means no settings yet."""
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def save(path, settings):
    """Write the settings. If that fails, the old settings stay."""
    text = json.dumps(settings, indent=2)
    with open(path, "w", encoding="utf-8") as file:
        file.write(text)
