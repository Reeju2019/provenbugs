"""The settings of review that a repository can keep in its pyproject.toml.

The file belongs to the repository, which can come from a stranger. So it cannot turn off the
sandbox, name a server or allow a cloud model, and no value of it can become an option of git
or Docker.
"""

import re
import sys
import tomllib
from pathlib import Path
from threading import TIMEOUT_MAX

WHERE = "pyproject.toml: [tool.provenbugs]"


def _text(value, pattern: str) -> bool:
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _minutes(value) -> bool:
    return type(value) in (int, float) and 0 < value * 60 <= TIMEOUT_MAX


# One model or several, such as "ollama:a,ollama:b".
_ONE = r"(ollama|openai):[^\s,-][^\s,]*"
_MODELS = f"{_ONE}(,{_ONE})*"


# No pyproject.toml is this large.
LARGEST = 1_000_000


# The name of each setting, what it must be and how to check it.
SETTINGS = {
    "model": ('a model such as "ollama:qwen3.5:4b"', lambda v: _text(v, _MODELS)),
    "image": (
        "the name of a Docker image",
        lambda v: _text(v, r"[A-Za-z0-9][A-Za-z0-9._/:@-]*"),
    ),
    "base": ("a branch or commit", lambda v: _text(v, r"[^\s-]\S*")),
    "timeout": ("a positive number of minutes", _minutes),
}


def load(folder: Path) -> dict:
    """Return the settings in the pyproject.toml of this folder, or {} if it has none."""
    path = folder / "pyproject.toml"
    # A stranger's repository may link it to a device that never ends.
    if not path.is_file():
        return {}
    with path.open("rb") as file:
        data = file.read(LARGEST + 1)
    if len(data) > LARGEST:
        print("provenbugs: pyproject.toml is too large and is not read", file=sys.stderr)
        return {}
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        # Not a reason to stop: most who have such a file never named provenbugs in it.
        print(f"provenbugs: cannot read pyproject.toml: {error}", file=sys.stderr)
        return {}
    tool = table.get("tool")
    table = tool.get("provenbugs", {}) if isinstance(tool, dict) else {}
    if not isinstance(table, dict):
        raise ValueError(f"{WHERE} must be a table")
    for name, value in table.items():
        if name not in SETTINGS:
            raise ValueError(f"{WHERE} has no setting {name!r}: use {', '.join(SETTINGS)}")
        what, fits = SETTINGS[name]
        if not fits(value):
            raise ValueError(f"{WHERE}: {name} must be {what}")
    return table
