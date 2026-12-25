"""Turn comments into HTML."""

from html import escape


def show(text):
    """Return a comment as a paragraph."""
    return f"<p>{escape(text)}</p>"
