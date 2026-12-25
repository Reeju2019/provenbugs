"""Turn saved reviews into scores. Nothing here runs a model or asks one for its opinion."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import sqrt

from .sandbox import FAILED
from .tasks import Task

# People and models often point at the line next to the bug.
NEAR = 2


@dataclass(frozen=True)
class Rate:
    """A share of cases, with the range in which the true share lies 95 times out of 100."""

    hits: int
    total: int

    @property
    def value(self) -> float:
        return self.hits / self.total if self.total else 0.0

    @property
    def interval(self) -> tuple[float, float]:
        """Return the Wilson interval, which also works for few cases."""
        if not self.total:
            return 0.0, 1.0
        z, n, p = 1.96, self.total, self.value
        middle = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return max(0.0, middle - half), min(1.0, middle + half)


def near_bug(task: Task, finding: dict) -> bool:
    """Return True if the finding points at the bug or right next to it."""
    return any(abs(finding["line"] - line) <= NEAR for line in task.bug_lines())


def proven(finding: dict) -> bool:
    """Return True if the reviewer's own test fails with the bug and passes without it."""
    return finding["on_bad"] in FAILED and finding["on_good"] == "pass"


def backed(finding: dict, version: str) -> bool:
    """Return True if the reviewer's test fails on the code that was reviewed.

    This needs no knowledge of the right answer, so a real project can use it as a filter.
    """
    return finding[f"on_{version}"] in FAILED


@dataclass(frozen=True)
class Score:
    located: Rate  # bugs with a finding at the right place
    proven: Rate  # bugs with a test that shows exactly this bug
    false_alarms: Rate  # correct changes with at least one finding
    told_apart: Rate  # pairs with the bug located and the correct twin left alone


def score(tasks: list[Task], records: Iterable[dict], filtered: bool = False) -> Score:
    """Score the reviews of one reviewer under one condition.

    With `filtered`, only findings count whose own test fails on the reviewed code.
    """
    reviews = {(r["task"], r["version"]): r for r in records}
    located, shown, alarms, apart = [], [], [], []
    for task in tasks:
        found = {}
        for version in ("bad", "good"):
            record = reviews.get((task.id, version))
            if record is not None:
                found[version] = [
                    f for f in record["findings"] if not filtered or backed(f, version)
                ]
        if "bad" in found:
            located.append(any(near_bug(task, f) for f in found["bad"]))
            shown.append(any(proven(f) for f in found["bad"]))
        if "good" in found:
            alarms.append(bool(found["good"]))
        if len(found) == 2:
            apart.append(located[-1] and not alarms[-1])
    return Score(*(Rate(sum(r), len(r)) for r in (located, shown, alarms, apart)))
