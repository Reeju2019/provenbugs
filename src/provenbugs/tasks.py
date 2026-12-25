"""Load the tasks. Each one is a code change in two versions: one correct, one with a bug."""

import tomllib
from dataclasses import dataclass
from difflib import SequenceMatcher, unified_diff
from pathlib import Path

VERSIONS = ("bad", "good")


@dataclass(frozen=True)
class Change:
    """A change to one file. This is all that a reviewer gets to see."""

    title: str
    description: str
    file: str
    before: str
    after: str
    # Every file that a test may import, by its path. It includes the changed one.
    files: dict[str, str]

    @property
    def module(self) -> str:
        """Return the name for `import`, such as shop.price for src/shop/price.py."""
        path = self.file.removeprefix("src/").removesuffix(".py").removesuffix("/__init__")
        return path.replace("/", ".")

    @property
    def diff(self) -> str:
        old, new = self.before.splitlines(), self.after.splitlines()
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

    def change(self, version: str) -> Change:
        after = {"good": self.good, "bad": self.bad}[version]
        files = {self.file: after}
        return Change(self.title, self.description, self.file, self.before, after, files)

    def bug_lines(self) -> set[int]:
        """Return the lines of the bad version that differ from the correct one."""
        return _new_lines(self.good, self.bad)


def _new_lines(old: str, new: str) -> set[int]:
    lines = set()
    for tag, _, _, start, end in SequenceMatcher(
        None, old.splitlines(), new.splitlines(), autojunk=False
    ).get_opcodes():
        if tag != "equal":
            # A pure deletion has no line of its own, so the line after it stands for it.
            lines.update(range(start + 1, max(end, start + 1) + 1))
    return lines


def load(folder: Path) -> list[Task]:
    """Read every task folder in order of its name."""
    tasks = []
    for path in sorted(folder.iterdir()):
        if not (path / "task.toml").is_file():
            continue
        facts = tomllib.loads(_read(path / "task.toml"))
        versions = {v: _read(path / v / facts["file"]) for v in ("before", "good", "bad")}
        hidden_test = _read(path / "hidden_test.py")
        tasks.append(Task(id=path.name, hidden_test=hidden_test, **facts, **versions))
    if not tasks:
        raise FileNotFoundError(f"no tasks in {folder}")
    return tasks


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")
