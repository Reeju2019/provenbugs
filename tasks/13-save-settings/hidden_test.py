import os
import tempfile

from settings import load, save

with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "settings.json")
    assert load(path) == {}
    save(path, {"theme": "dark"})
    try:
        save(path, {"theme": object()})
    except TypeError:
        pass
    assert load(path) == {"theme": "dark"}
