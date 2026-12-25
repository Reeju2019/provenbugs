"""Read the changes of your own repository from git."""

import subprocess
from pathlib import Path, PurePosixPath

from .tasks import Change

# A longer file does not fit into the memory of a small model.
MAX_LINES = 400


def changes(folder: Path, base: str) -> tuple[list[Change], list[str]]:
    """Return every changed Python file since `base`, and the files that were left out."""
    start = _git(folder, "merge-base", base, "HEAD").strip()
    files = {}
    for name in _git(folder, "ls-files", "-z", "--", "*.py").split("\0"):
        path = folder / name
        if name and path.is_file():
            files[name] = path.read_text(encoding="utf-8")
    names = _git(folder, "diff", "-z", "--name-only", "--diff-filter=AM", start, "--", "*.py")
    message = _git(folder, "log", "--reverse", "--format=%B", f"{start}..HEAD").strip()
    title, _, description = message.partition("\n")

    found, left_out = [], []
    for name in filter(None, names.split("\0")):
        if name not in files or _is_test(name):
            continue
        if files[name].count("\n") > MAX_LINES:
            left_out.append(name)
            continue
        old = subprocess.run(
            ["git", "-C", str(folder), "show", f"{start}:{name}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        before = "" if old.returncode else old.stdout
        found.append(
            Change(title or "Local changes", description.strip(), name, before, files[name], files)
        )
    return found, left_out


def _is_test(name: str) -> bool:
    path = PurePosixPath(name)
    return path.name.startswith("test_") or path.name == "conftest.py" or "tests" in path.parts


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(folder), "-c", "core.quotepath=off", *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if done.returncode:
        raise ValueError(done.stderr.strip() or f"git {arguments[0]} failed")
    return done.stdout
