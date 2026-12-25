"""Write settings to the log. A setting is a text, a number or a group: a dictionary of settings."""

SECRET = {"password", "token"}


def line(settings):
    """Return the settings as one line for the log."""
    return f"settings: {settings}"
