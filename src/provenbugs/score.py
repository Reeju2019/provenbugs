"""Turn saved reviews into scores. Nothing here runs a model or asks one for its opinion."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import comb, sqrt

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


def proven(task: Task, finding: dict) -> bool:
    """Return True if the finding is at the bug and its test tells the two versions apart.

    The test must also do so on copies of both versions that are written differently.
    """
    outcomes = {name: outcome for name, (outcome, _) in finding["tests"].items()}
    return near_bug(task, finding) and all(
        outcomes.get(f"bad{copy}") in FAILED and outcomes.get(f"good{copy}") == "pass"
        for copy in ("", " copy")
    )


def backed(finding: dict, version: str) -> bool:
    """Return True if the reviewer's test fails on the code that was reviewed.

    This needs no knowledge of the right answer, so a real project can use it as a filter.
    """
    return finding["tests"][version][0] in FAILED


@dataclass(frozen=True)
class Pair:
    """What a reviewer said about both versions of one task."""

    located: bool
    proven: bool
    false_alarm: bool
    # One of the two answers could not be read, so silence means nothing.
    unreadable: bool

    @property
    def solved(self) -> bool:
        return self.proven and not self.false_alarm and not self.unreadable


@dataclass(frozen=True)
class Score:
    solved: Rate  # pairs with the bug proven and the correct twin left alone
    proven: Rate  # bugs with a test that shows this bug
    false_alarm: Rate  # correct changes with at least one finding
    located: Rate  # bugs with a finding at the right place
    unreadable: Rate


def pairs(tasks: list[Task], records: Iterable[dict], filtered: bool = False) -> dict[str, Pair]:
    """Return the result of each task that was reviewed in both versions.

    With `filtered`, only findings count whose own test fails on the reviewed code.
    """
    reviews = {(r["task"], r["version"]): r for r in records}
    result = {}
    for task in tasks:
        both = [reviews.get((task.id, version)) for version in ("bad", "good")]
        if None in both:
            continue
        bad, good = (
            [f for f in r["findings"] if not filtered or backed(f, r["version"])] for r in both
        )
        result[task.id] = Pair(
            located=any(near_bug(task, f) for f in bad),
            proven=any(proven(task, f) for f in bad),
            false_alarm=bool(good),
            unreadable=any(r["error"] for r in both),
        )
    return result


def score(results: Iterable[Pair]) -> Score:
    results = list(results)
    names = Score.__dataclass_fields__
    return Score(*(Rate(sum(getattr(p, name) for p in results), len(results)) for name in names))


@dataclass(frozen=True)
class Comparison:
    """Two ways to review the same tasks."""

    better: int  # tasks that only the second one gets right
    worse: int  # tasks that only the first one gets right

    @property
    def chance(self) -> float:
        """Return how likely a difference this large is if both are equally good (sign test)."""
        n = self.better + self.worse
        tail = sum(comb(n, k) for k in range(min(self.better, self.worse) + 1)) / 2**n
        return min(1.0, 2 * tail)


def compare(first: dict[str, bool], second: dict[str, bool]) -> Comparison:
    both = first.keys() & second.keys()
    return Comparison(
        better=sum(second[key] and not first[key] for key in both),
        worse=sum(first[key] and not second[key] for key in both),
    )


def holm(chances: list[float]) -> list[float]:
    """Correct for asking several questions at once: one of many is easily "significant"."""
    result = [0.0] * len(chances)
    highest = 0.0
    for rank, i in enumerate(sorted(range(len(chances)), key=chances.__getitem__)):
        highest = max(highest, min(1.0, chances[i] * (len(chances) - rank)))
        result[i] = highest
    return result
