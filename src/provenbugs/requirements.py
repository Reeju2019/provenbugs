"""A sandbox image with the packages of a project, built once for each requirements file.

Installing needs the network and can run code of the packages. So it happens only for a file
that the person names, and tests still run without network, as in the plain sandbox.
"""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from importlib.resources import files as package_files
from pathlib import Path

from .sandbox import SandboxError

RECIPE = "provenbugs.Dockerfile"
# Where the files are in the image while pip installs them.
PLACE = "/requirements"
# Lines of the log of Docker that are shown if it cannot build the image.
SHOWN = 20
# A line that names another file of requirements or constraints.
INCLUDES = re.compile(r"(?:-r|-c|--requirement|--constraint)(?:\s+|=|(?<=-r)|(?<=-c))(\S+)")


class RequirementsError(SandboxError):
    """The image could not be built. `log` holds the last lines of what Docker said."""

    def __init__(self, message: str, log: list[str]):
        super().__init__(message)
        self.log = log


def image(path: Path) -> str:
    """Return the name of a sandbox image with these requirements, and build it if needed."""
    found = collect(path)
    base = package_files("provenbugs").joinpath("Dockerfile").read_text(encoding="utf-8")
    name = path.name
    install = ["pip", "install", "--no-cache-dir", "--root-user-action=ignore"]
    recipe = (
        f"{base}\nCOPY . {PLACE}/\nWORKDIR {PLACE}\n"
        f"RUN {json.dumps([*install, '-r', name])}\nWORKDIR /\n"
    ).encode()
    digest = hashlib.sha256(recipe)
    for file, data in sorted(found.items()):
        digest.update(f"\0{file}\0{len(data)}\0".encode() + data)
    tag = f"provenbugs-sandbox:with-{digest.hexdigest()[:16]}"
    if _docker(["image", "inspect", tag]).returncode:
        print(f"provenbugs: installing the packages of {name} ...", file=sys.stderr, flush=True)
        done = _docker(["build", "-f", RECIPE, "-t", tag, "-"], _tar({**found, RECIPE: recipe}))
        if done.returncode:
            raise RequirementsError(
                "Docker could not install the requirements.", _log(done.stdout + done.stderr)
            )
    return tag


def _log(output: bytes) -> list[str]:
    """Return the last lines that say what went wrong."""
    text = output.decode(errors="replace").strip()
    # Docker ends by showing the recipe, which would push out what pip said.
    return text.partition(f"\n{RECIPE}:")[0].splitlines()[-SHOWN:]


def collect(path: Path) -> dict[str, bytes]:
    """Return the requirements file and every local file that it names.

    Their names are relative to the folder of the file, and none may lie outside of it: a link
    in a repository must not put other files of this computer into the image.
    """
    if not path.is_file():
        raise ValueError(f"{path}: there is no such requirements file")
    folder = path.parent.resolve()
    found: dict[str, bytes] = {}
    waiting = [(path.name, True)]
    while waiting:
        name, has_lines = waiting.pop()
        file = folder / name
        # A path from the root means another place in the image than here.
        if os.path.isabs(name) or not file.resolve().is_relative_to(folder):
            raise ValueError(f"{name}: is not in the folder of {path.name}")
        # Without ".." in it, as the build of Docker wants it.
        name = Path(os.path.normpath(name)).as_posix()
        if name in found:
            continue
        if file.is_dir():
            raise ValueError(
                f"{name}: a folder cannot be installed. Name the packages that it needs, "
                "or build your own image and use --image."
            )
        if not file.is_file():
            raise ValueError(f"{name}: there is no such file, but {path.name} needs it")
        found[name] = file.read_bytes()
        if has_lines:
            waiting += _named(found[name].decode("utf-8", errors="replace"), name, folder)
    return found


def _named(text: str, name: str, folder: Path) -> list[tuple[str, bool]]:
    """Return the local files that a requirements file names, and whether to read each too."""
    named = []
    here = Path(name).parent
    for line in re.sub(r"\\\r?\n", "", text).splitlines():
        line = re.sub(r"(^|\s)#.*", "", line).strip()
        if line.startswith(("-e", "--editable")):
            raise ValueError(
                f"{name}: provenbugs cannot install '{line}'. Name the packages that it needs, "
                "or build your own image and use --image."
            )
        include = INCLUDES.match(line)
        if include:
            # pip reads an included file relative to the file that names it.
            if "://" not in include[1]:
                named.append(((here / include[1]).as_posix(), True))
            continue
        word = re.split(r"\s+--|\s*;\s|\s+@\s", line)[0].strip()
        if line.startswith("-") or "://" in word:
            continue
        # pip takes a word for a path if it looks like one, and reads it from where it runs.
        word = re.sub(r"\[[^]]*\]$", "", word)
        if word.startswith(".") or "/" in word or word.endswith((".whl", ".tar.gz", ".zip")):
            named.append((Path(word).as_posix(), False))
    return named


def _tar(found: dict[str, bytes]) -> bytes:
    """Return the files as the context of a build: nothing else of this computer goes along."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, content in found.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            entry.mode = 0o644
            tar.addfile(entry, io.BytesIO(content))
    return data.getvalue()


def _docker(command: list[str], data: bytes = b"") -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["docker", *command], input=data, capture_output=True)
    except FileNotFoundError as error:
        raise SandboxError("Docker is not installed. Install and start Docker.") from error
