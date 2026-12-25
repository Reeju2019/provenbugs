"""Keep the settings of the app."""

import json
import os


def load(path):
    """Read the settings. A missing file means no settings yet."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def save(path, settings):
    """Write the settings. If that fails, the old settings stay."""
    draft = f"{path}.new"
    with open(draft, "w", encoding="utf-8") as file:
        json.dump(settings, file, indent=2)
    os.replace(draft, path)
