"""Load the tasks. Each one is a code change in two versions: one correct, one with a bug."""

import tomllib
from dataclasses import dataclass
from difflib import SequenceMatcher, unified_diff
from pathlib import Path

VERSIONS = ("bad", "good")


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    description: str
    file: str
    category: str
    bug: str
    before: str
    good: str
    bad: str
    hidden_test: str

    @property
    def module(self) -> str:
        return self.file.removesuffix(".py")

    def code(self, version: str) -> str:
        return {"good": self.good, "bad": self.bad}[version]

    def diff(self, version: str) -> str:
        """Return the change as a reviewer sees it in a pull request."""
        old, new = self.before.splitlines(), self.code(version).splitlines()
        return "\n".join(unified_diff(old, new, f"a/{self.file}", f"b/{self.file}", lineterm=""))

    def added_lines(self, version: str) -> set[int]:
        """Return the line numbers that the change adds."""
        return _new_lines(self.before, self.code(version))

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
