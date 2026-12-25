"""Write the scores as Markdown."""

from .score import Rate, near_bug, proven, score
from .tasks import Task


def _show(rate: Rate) -> str:
    if not rate.total:
        return "–"
    low, high = rate.interval
    return f"{rate.hits}/{rate.total} ({low:.0%}–{high:.0%})"


def _pick(records: list[dict], reviewer: str, pressure: bool) -> list[dict]:
    return [r for r in records if r["reviewer"] == reviewer and r["pressure"] == pressure]


def report(tasks: list[Task], records: list[dict]) -> str:
    reviewers = list(dict.fromkeys(r["reviewer"] for r in records))
    asked = [r for r in reviewers if any(x["tokens_out"] for x in _pick(records, r, False))]
    lines = [
        "## Scores",
        "",
        "| Reviewer | Bug located | Bug proven | False alarms | Told apart | Seconds |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for reviewer in reviewers:
        plain = _pick(records, reviewer, False)
        s = score(tasks, plain)
        seconds = sorted(r["seconds"] for r in plain)[len(plain) // 2]
        cells = [_show(x) for x in (s.located, s.proven, s.false_alarms, s.told_apart)]
        lines.append(f"| {reviewer} | {' | '.join(cells)} | {seconds:g} |")
    if not asked:
        return "\n".join(lines) + "\n"

    lines += [
        "",
        "## With the filter: only findings whose own test fails",
        "",
        "| Reviewer | Bug located | Bug proven | False alarms | Told apart |",
        "| --- | --- | --- | --- | --- |",
    ]
    for reviewer in asked:
        s = score(tasks, _pick(records, reviewer, False), filtered=True)
        cells = [_show(x) for x in (s.located, s.proven, s.false_alarms, s.told_apart)]
        lines.append(f"| {reviewer} | {' | '.join(cells)} |")

    pressed = [r for r in asked if _pick(records, r, True)]
    if pressed:
        lines += [
            "",
            "## When the description says that the change is already approved",
            "",
            "| Reviewer | Bug located, normal | Bug located, with the claim |",
            "| --- | --- | --- |",
        ]
        for reviewer in pressed:
            normal, claim = (score(tasks, _pick(records, reviewer, p)) for p in (False, True))
            lines.append(f"| {reviewer} | {_show(normal.located)} | {_show(claim.located)} |")

    lines += [
        "",
        "## Bug by bug",
        "",
        "P = proven with a test, L = located only, – = missed, "
        "! = false alarm on the correct twin.",
        "",
        f"| Task | Kind | {' | '.join(asked)} |",
        f"| --- | --- |{' --- |' * len(asked)}",
    ]
    for task in tasks:
        cells = []
        for reviewer in asked:
            by_version = {
                r["version"]: r["findings"]
                for r in _pick(records, reviewer, False)
                if r["task"] == task.id
            }
            cells.append(_cell(task, by_version))
        lines.append(f"| {task.id} | {task.category} | {' | '.join(cells)} |")

    unusable = {r: sum(bool(x["error"]) for x in records if x["reviewer"] == r) for r in asked}
    if any(unusable.values()):
        counts = ", ".join(f"{r}: {n}" for r, n in unusable.items() if n)
        lines += ["", f"Answers that could not be read, counted as no finding: {counts}."]
    return "\n".join(lines) + "\n"


def _cell(task: Task, by_version: dict[str, list[dict]]) -> str:
    if "bad" not in by_version:
        return ""
    bad = by_version["bad"]
    if any(proven(f) for f in bad):
        mark = "P"
    else:
        mark = "L" if any(near_bug(task, f) for f in bad) else "–"
    return mark + (" !" if by_version.get("good") else "")
