"""Load the tasks. Each one is a code change in two versions: one correct, one with a bug."""

import ast
import sys
import tomllib
from dataclasses import dataclass, field
from difflib import SequenceMatcher, unified_diff
from keyword import iskeyword
from pathlib import Path, PurePosixPath

VERSIONS = ("bad", "good")


@dataclass(frozen=True)
class Change:
    """A change to one file. This is all that a reviewer gets to see."""

    title: str
    description: str
    file: str
    before: str
    after: str
    # Every file that a test may need, by its path. It includes the changed one.
    files: dict[str, bytes]
    # The folder from which Python imports, such as "src".
    root: str = "."
    # The same files as they were before the whole change. Only a change from git has them.
    before_files: dict[str, bytes] = field(default_factory=dict)
    # Files of the repository that the tests cannot have: links, and what is too large.
    missing: tuple[str, ...] = ()
    # The file as it was, under its old name, if the change moved it.
    moved_from: "Change | None" = None
    # For a file that is too long: the lines that the model sees. Empty means all.
    shown: tuple[int, ...] = ()

    @property
    def same_code(self) -> bool:
        """Return True if Python reads the same code before and after the change."""
        if not self.before:
            return False
        try:
            old, new = (ast.dump(ast.parse(text)) for text in (self.before, self.after))
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return False
        return old == new

    @property
    def module(self) -> str:
        """Return the name for `import`, such as shop.price for src/shop/price.py."""
        return ".".join(name for name, _ in self._parts())

    @property
    def aliases(self) -> dict[str, str]:
        """Return the file or folder for each name in `module` that Python does not know it by."""
        found, names = {}, []
        for name, path in self._parts():
            names.append(name)
            if name != path.stem:
                found[".".join(names)] = str(path)
        return found

    def _parts(self) -> list[tuple[str, PurePosixPath]]:
        """Return each part of the name for `import`, with its file or folder."""
        inside = PurePosixPath(self.file).relative_to(self.root).with_suffix("")
        parts = inside.parts[:-1] if inside.name == "__init__" else inside.parts
        taken = {part.removesuffix(".py") for file in self.files for part in file.split("/")}
        found, path = [], PurePosixPath(self.root)
        for part in parts:
            path /= part
            reserved = frozenset() if found else sys.stdlib_module_names
            found.append((_python_name(part, taken, reserved), path))
        # The last part is the file itself, unless it stands for its folder.
        if found and inside.name != "__init__":
            found[-1] = (found[-1][0], PurePosixPath(self.file))
        return found

    @property
    def diff(self) -> str:
        old, new = _lines(self.before), _lines(self.after)
        return "\n".join(unified_diff(old, new, f"a/{self.file}", f"b/{self.file}", lineterm=""))

    @property
    def added_lines(self) -> set[int]:
        """Return the line numbers that the change adds."""
        return _new_lines(self.before, self.after)


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    description: str
    file: str
    category: str
    # "file" if the bug only shows when the change is read together with the rest of the file.
    needs: str
    bug: str
    before: str
    good: str
    bad: str
    hidden_test: str
    # For security pairs: the number of the weakness at cwe.mitre.org. The model never sees it.
    cwe: int = 0

    def change(self, version: str) -> Change:
        after = {"good": self.good, "bad": self.bad}[version]
        files = {self.file: after.encode()}
        return Change(self.title, self.description, self.file, self.before, after, files)

    def bug_lines(self) -> set[int]:
        """Return the lines of the bad version that differ from the correct one."""
        lines = _new_lines(self.good, self.bad)
        code = _lines(self.bad)
        # An empty line, or an import that is missing or different, is never the bug itself.
        return {n for n in lines if code[n - 1] and not code[n - 1].startswith(("import", "from"))}


def _python_name(part: str, taken: set[str], reserved: frozenset[str]) -> str:
    """Return a name that `import` accepts, such as _0001_initial for 0001_initial."""
    if part.isidentifier() and not iskeyword(part) and part not in reserved:
        return part
    name = "".join(c if f"_{c}".isidentifier() else "_" for c in part)
    if not name[:1].isidentifier():
        name = f"_{name}"
    while iskeyword(name) or name in taken or name in reserved:
        name += "_"
    return name


def _lines(text: str) -> list[str]:
    # str.splitlines also splits at form feeds, which editors and git do not count as lines.
    return text.removesuffix("\n").split("\n")


def _new_lines(old: str, new: str) -> set[int]:
    old, new = _lines(old), _lines(new)
    found = set()
    for tag, _, _, start, end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "delete":
            # A deletion has no line of its own, so the line after it, or the last one, stands in.
            found.add(min(start + 1, len(new)))
        elif tag != "equal":
            found.update(range(start + 1, end + 1))
    return found


def _facts(path: Path) -> dict:
    """Check task.toml before using its file name or passing its fields to Task."""
    try:
        facts = tomllib.loads(_read(path / "task.toml"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"{path.name}: invalid task.toml: {error}") from error

    fields = {"title", "description", "file", "category", "needs", "bug"}
    if facts.get("category") == "security":
        fields.add("cwe")
    problems = [f"missing {key}" for key in sorted(fields - facts.keys())]
    for key in sorted(facts.keys() - fields):
        reason = "cwe is only for security pairs" if key == "cwe" else f"unknown {key}"
        problems.append(reason)
    for key, value in facts.items():
        if key == "cwe":
            if type(value) is not int or value < 1:
                problems.append("cwe must be a positive whole number")
        elif not isinstance(value, str):
            problems.append(f"{key} must be a string")
    if problems:
        raise ValueError(f"{path.name}: {', '.join(problems)}")

    for key, allowed in (
        ("category", ("boundary", "errors", "logic", "security", "state", "time")),
        ("needs", ("change", "file")),
    ):
        if facts[key] not in allowed:
            raise ValueError(
                f"{path.name}: {key} {facts[key]!r} is not one of {', '.join(allowed)}"
            )
    return facts


def load(folder: Path) -> list[Task]:
    """Read every task folder in order of its name."""
    tasks = []
    for path in sorted(folder.iterdir()):
        if not (path / "task.toml").is_file():
            continue
        facts = _facts(path)
        versions = {v: _read(path / v / facts["file"]) for v in ("before", "good", "bad")}
        hidden_test = _read(path / "hidden_test.py")
        tasks.append(Task(id=path.name, hidden_test=hidden_test, **facts, **versions))
    if not tasks:
        raise FileNotFoundError(f"no tasks in {folder}")
    return tasks


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")
