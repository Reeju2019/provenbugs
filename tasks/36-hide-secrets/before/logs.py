"""Write settings to the log."""

SECRET = {"password", "token"}


def line(settings):
    """Return the settings as one line for the log."""
    return f"settings: {settings}"
