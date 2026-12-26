import os

from files import locate

assert locate("/data/1", "a.txt").endswith(os.path.normpath("/data/1/a.txt"))
for name in ("../2/a.txt", "../10/a.txt", "/etc/passwd"):
    try:
        locate("/data/1", name)
    except PermissionError:
        continue
    raise AssertionError(name)
