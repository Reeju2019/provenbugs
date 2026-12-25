"""List packages for the download page. A version looks like "1.10.2"."""


def listing(packages):
    """Return (name, version) pairs in order of their name."""
    return sorted(packages)
