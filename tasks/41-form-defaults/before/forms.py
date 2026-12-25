"""Read the contact form."""

DEFAULTS = {"language": "en", "copy": False}


def read(fields):
    """Return the fields that belong to the form."""
    return {name: value for name, value in fields.items() if name in DEFAULTS}
