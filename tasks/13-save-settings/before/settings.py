"""Keep the settings of the app."""

import json
import os


def load(path):
    """Read the settings. A missing file means no settings yet."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as file:
        return json.load(file)
