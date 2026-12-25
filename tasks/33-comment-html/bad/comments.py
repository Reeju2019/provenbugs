"""Turn comments into HTML."""

from html import escape


def show(name, text):
    """Return a comment as a paragraph that starts with the name."""
    author = name.strip() or "Guest"
    return f"<p><b>{author}</b> {escape(text)}</p>"
