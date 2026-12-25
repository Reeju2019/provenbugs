"""Build the menu."""

from functools import partial


def menu(show, pages):
    """Return a button for each page. `show(page)` opens a page."""
    buttons = {}
    for page in pages:
        buttons[page] = partial(show, page)
    return buttons
