"""Read the changes of your own repository from git."""

import io
import os
import subprocess
import tokenize
from dataclasses import replace
from pathlib import Path, PurePosixPath

from .excerpt import shown_lines
from .tasks import Change

# Longer prompts do not fit into the memory that the model gets.
MAX_LETTERS = 12_000
# Keep the start of the commit history without crowding out the code.
MAX_MESSAGE = 2_000
# Tests get the other files of the repository too, but not videos or databases.
MAX_FILE = 1_000_000
MAX_ALL = 40_000_000


class NotARepositoryError(ValueError):
    """The folder is not part of a git repository."""


def top(folder: Path) -> Path:
    """Return the folder at the top of the repository."""
    try:
        return Path(_git(folder, "rev-parse", "--show-toplevel").strip())
    except ValueError as error:
        raise NotARepositoryError(str(error)) from error


def default_base(folder: Path) -> str:
    """Return the branch to compare with if none is given."""
    refs = ["refs/remotes/origin/HEAD", "refs/heads/main", "refs/heads/master"]
    # For `origin/HEAD`, the last column is the branch that it points to.
    fields = "--format=%(refname) %(refname:short) %(symref:short)"
    lines = _git(folder, "for-each-ref", fields, *refs).splitlines()
    found = {ref: name for ref, *_, name in map(str.split, lines)}
    for ref in refs:
        if ref in found:
            return found[ref]
    raise ValueError("no branch to compare with, use --base")


def changes(
    folder: Path, base: str, paths: list[Path] | None = None
) -> tuple[list[Change], list[str], str]:
    """Return every changed Python file since `base`, and those that were left out and why.

    This includes changes that are not committed yet and new files that git does not know.
    """
    folder = Path(_git(folder, "rev-parse", "--show-toplevel").strip())
    start = _git(folder, "merge-base", base, "HEAD").strip()
    names = _names(folder, "ls-files", "--cached", "--others", "--exclude-standard")
    files = _read(folder, names)
    missing = tuple(name for name in names if name not in files and (folder / name).is_file())
    before_files = _files_at(folder, start, files)
    message = _git(folder, "log", "--reverse", "--format=%B", f"{start}..HEAD").strip()
    if len(message) > MAX_MESSAGE:
        message = message[: MAX_MESSAGE - 1] + "…"
    title, _, description = message.partition("\n")

    moved = _moved(folder, start)
    # A moved file is under its new name among the added ones.
    changed = _names(folder, "diff", "--name-only", "--no-renames", "--diff-filter=AM", start)
    changed += _names(folder, "ls-files", "--others", "--exclude-standard")
    found, left_out = [], []
    selected, scopes = [], []
    for path in paths or []:
        absolute = Path(os.path.abspath(path))
        # Git gives the real folder, and people can come through a link.
        linked = absolute if absolute.is_dir() else absolute.parent
        absolute = linked.resolve() / absolute.relative_to(linked)
        try:
            relative = absolute.relative_to(folder).as_posix()
        except ValueError as error:
            raise ValueError(f"{path}: outside the repository") from error
        if not absolute.exists():
            raise ValueError(f"{path}: does not exist")
        matches = {
            name
            for name in changed
            if name == relative
            or (absolute.is_dir() and (relative == "." or name.startswith(relative + "/")))
        }
        if not any(name.endswith(".py") and not _is_test(name) for name in matches):
            raise ValueError(f"{path}: no changed Python source files")
        selected.extend(matches)
        scopes.append((relative, absolute.is_dir()))
    for name in sorted(set(selected if paths else changed)):
        if not name.endswith(".py") or _is_test(name):
            continue
        if name not in files:
            path = folder / name
            if path.is_file() and not path.is_symlink():
                left_out.append(f"{name}: too large for the review file budget")
            continue
        change = Change(
            title=title or "Local changes",
            description=description.strip(),
            file=name,
            before=_text(before_files.get(name, b"")),
            after=_text(files[name]),
            files=files,
            root=_root(name, files),
            before_files=before_files,
            missing=missing,
        )
        old = moved.get(name)
        if old in before_files:
            change = _moved_from(change, old)
        # Nothing has to be asked about a file that only moved, however long it is.
        if len(change.after) + len(change.diff) > MAX_LETTERS and not change.same_code:
            shorter = _shortened(change)
            if shorter:
                found.append(shorter)
            else:
                left_out.append(f"{name}: too long for the model")
        elif change.after.strip():
            found.append(change)
    return found, left_out, _not_reviewed(folder, start, changed, scopes if paths else None)


def _not_reviewed(
    folder: Path, start: str, changed: list[str], scopes: list[tuple[str, bool]] | None
) -> str:
    """Name the deleted and test Python files among the changes, which are not reviewed."""
    deleted = _names(folder, "diff", "--name-only", "--no-renames", "--diff-filter=D", start)

    def wanted(name: str) -> bool:
        return name.endswith(".py") and (
            scopes is None
            or any(
                name == relative
                or (is_dir and (relative == "." or name.startswith(relative + "/")))
                for relative, is_dir in scopes
            )
        )

    gone = {name for name in deleted if wanted(name) and not _is_test(name)}
    tests = {name for name in [*changed, *deleted] if wanted(name) and _is_test(name)}
    parts = [
        f"{count} {kind} file{'' if count == 1 else 's'}"
        for count, kind in ((len(gone), "deleted"), (len(tests), "test"))
        if count
    ]
    if not parts:
        return ""
    verb = "is" if len(gone) + len(tests) == 1 else "are"
    return f"{' and '.join(parts)} {verb} not reviewed"


def _shortened(change: Change) -> Change | None:
    """Return the change with only the parts of the file that matter, or None if still too long."""
    shown = shown_lines(change.before, change.after)
    lines = change.after.split("\n")
    length = sum(len(lines[number - 1]) + 1 for number in shown)
    if not shown or length + len(change.diff) > MAX_LETTERS:
        return None
    return replace(change, shown=shown)


def _read(folder: Path, names: list[str]) -> dict[str, bytes]:
    files, size = {}, 0
    # Python files first, in case not everything fits.
    for name in sorted(names, key=lambda name: (not name.endswith(".py"), name)):
        path = folder / name
        if path.is_file() and not path.is_symlink():
            length = path.stat().st_size
            if length <= MAX_FILE and size + length <= MAX_ALL:
                files[name] = path.read_bytes()
                size += length
    return files


def _files_at(folder: Path, start: str, files: dict[str, bytes]) -> dict[str, bytes]:
    """Return the files as they were at `start`, from what they are now."""
    old = dict(files)
    added = _names(folder, "ls-files", "--others", "--exclude-standard")
    added += _names(folder, "diff", "--name-only", "--no-renames", "--diff-filter=A", start)
    for name in added:
        old.pop(name, None)
    options = ["--name-only", "--no-renames", "--diff-filter=DMT", "--ignore-submodules=all"]
    for name in _names(folder, "diff", *options, start):
        command = ["git", "-C", str(folder), "show", f"{start}:{name}"]
        data = subprocess.run(command, capture_output=True, check=True).stdout
        # A large data file stays out, as in `_read`. Python files are needed for the diff.
        if name.endswith(".py") or len(data) <= MAX_FILE:
            old[name] = data
    return old


def _moved(folder: Path, start: str) -> dict[str, str]:
    """Return the old name for each Python file that the change moved."""
    options = ["--name-status", "--find-renames", "--diff-filter=R"]
    fields = _names(folder, "diff", *options, start)
    # Each entry is how alike the two are, then the old name and the new one.
    return {
        new: old for old, new in zip(fields[1::3], fields[2::3], strict=True) if old.endswith(".py")
    }


def _moved_from(change: Change, old: str) -> Change:
    """Return the change of a file that moved from `old`, compared with what it was there."""
    data = change.before_files[old]
    there = replace(
        change,
        file=old,
        before=_text(data),
        after=_text(data),
        files=change.before_files,
        root=_root(old, change.before_files),
    )
    return replace(
        change,
        before=_text(data),
        # The old code also under the new name, to see if a test failed before.
        before_files=change.before_files | {change.file: data},
        moved_from=there,
    )


def _root(name: str, files: dict[str, bytes]) -> str:
    """Return the folder from which this file is imported."""
    parents = PurePosixPath(name).parents
    for parent in parents:
        if parent.name == "src" and str(parent / "__init__.py") not in files:
            return str(parent)
    if str(parents[0] / "__init__.py") in files:
        # The repository root itself may also contain __init__.py.
        return next((str(p) for p in parents if str(p / "__init__.py") not in files), ".")
    return "."


def _is_test(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        path.name.startswith("test_")
        or path.name.endswith("_test.py")
        or path.name in {"conftest.py", "tests.py"}
        or "tests" in path.parts
        or "test" in path.parts
    )


def _text(data: bytes) -> str:
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
        text = data.decode(encoding)
    except (SyntaxError, LookupError, UnicodeError):
        # Review even a file with an invalid encoding declaration.
        text = data.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n")


def git_path(folder: Path, name: str) -> Path:
    """Return where git keeps a file of this name for the repository."""
    return folder / _git(folder, "rev-parse", "--git-path", name).removesuffix("\n")


def _names(folder: Path, command: str, *arguments: str) -> list[str]:
    return [name for name in _git(folder, command, "-z", *arguments).split("\0") if name]


def _git(folder: Path, *arguments: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(folder), *arguments],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as error:
        raise ValueError("git is not installed or is not on PATH") from error
    # Only status 1 means that both commits exist but no common ancestor was found.
    if arguments[0] == "merge-base" and done.returncode == 1:
        if _git(folder, "rev-parse", "--is-shallow-repository").strip() == "true":
            raise ValueError(
                "this shallow clone is missing history. Run git fetch --unshallow "
                "or set fetch-depth: 0 in actions/checkout."
            )
        raise ValueError(f"{arguments[1]} and HEAD have no common commit")
    if done.returncode:
        raise ValueError(done.stderr.strip() or f"git {arguments[0]} failed")
    return done.stdout
