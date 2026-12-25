"""List packages for the download page. A version is numbers with dots, such as "1.10.2"."""


def listing(packages):
    """Return the newest (name, version) of each package, in order of name."""
    newest = {}
    for name, version in packages:
        if name not in newest or _key(version) > _key(newest[name]):
            newest[name] = version
    return sorted(newest.items())


def _key(version):
    return tuple(int(part) for part in version.split("."))
