"""Read the contact form."""

DEFAULTS = {"language": "en", "copy": False}


def read(fields):
    """Return the fields that belong to the form, with defaults for the others."""
    result = dict(DEFAULTS)
    result.update((name, value) for name, value in fields.items() if name in DEFAULTS)
    return result
