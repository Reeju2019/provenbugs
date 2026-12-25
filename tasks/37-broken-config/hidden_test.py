import os
import tempfile

from config import read

with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "settings.json")
    assert read(path) == {}
    with open(path, "w") as file:
        file.write("{broken")
    try:
        read(path)
    except ValueError:
        pass
    else:
        raise AssertionError("the damaged file was ignored")
