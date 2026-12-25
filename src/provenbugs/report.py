"""Write the scores as Markdown."""

from .score import Comparison, Rate, Score, compare, near_bug, pairs, score
from .tasks import Task

HEAD = "| Reviewer | Bug located | Bug proven | False alarms | Solved |"


def report(tasks: list[Task], records: list[dict]) -> str:
    """Return every table for the saved reviews."""
    normal, claimed = {}, {}
    for record in records:
        group = claimed if record["pressure"] else normal
        group.setdefault(record["reviewer"], []).append(record)
    models = [name for name, reviews in normal.items() if any(r["tokens_out"] for r in reviews)]
    plain = {name: pairs(tasks, reviews) for name, reviews in normal.items()}
    kept = {name: pairs(tasks, normal[name], filtered=True) for name in models}

    parts = [_scores(plain, normal)]
    if models:
        parts.append(_filter(plain, kept))
        parts += [_styles(plain, models), _claims(tasks, normal, claimed)]
        parts += [_kinds(tasks, plain, models), _bugs(tasks, plain, models)]
        parts.append(_unusable(records))
    return "\n\n".join(part for part in parts if part) + "\n"


def _rate(rate: Rate) -> str:
    if not rate.total:
        return "–"
    low, high = rate.interval
    return f"{rate.hits}/{rate.total} ({low:.0%}–{high:.0%})"


def _row(name: str, s: Score) -> str:
    cells = " | ".join(map(_rate, (s.located, s.proven, s.false_alarms, s.solved)))
    return f"| {name} | {cells} |"


def _change(c: Comparison) -> str:
    return f"{c.better} better, {c.worse} worse (chance {c.chance:.2f})"


def _scores(plain: dict, normal: dict) -> str:
    lines = ["## Scores", "", f"{HEAD} Seconds |", "| --- | --- | --- | --- | --- | --- |"]
    for name, results in plain.items():
        seconds = sorted(r["seconds"] for r in normal[name])
        lines.append(f"{_row(name, score(results.values()))} {seconds[len(seconds) // 2]:g} |")
    return "\n".join(lines)


def _filter(plain: dict, kept: dict) -> str:
    lines = [
        "## With the filter: only findings whose own test fails",
        "",
        f"{HEAD} False alarms avoided |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, results in kept.items():
        before, after = (score(x.values()).false_alarms.hits for x in (plain[name], results))
        lines.append(f"{_row(name, score(results.values()))} {before - after} of {before} |")
    return "\n".join(lines)


def _styles(plain: dict, models: list[str]) -> str:
    """Compare each other style with the plain one on the same tasks."""
    lines = []
    for name in models:
        base = name.split(" + ")[0]
        if name == base or base not in plain:
            continue
        cells = []
        for good in ("proven", "quiet", "solved"):
            first, second = (
                {
                    k: not p.false_alarm if good == "quiet" else getattr(p, good)
                    for k, p in x.items()
                }
                for x in (plain[base], plain[name])
            )
            cells.append(_change(compare(first, second)))
        lines.append(f"| {name} | {' | '.join(cells)} |")
    if not lines:
        return ""
    head = [
        "## Compared with the plain question, task by task",
        "",
        "| Reviewer | Bug proven | Correct twin left alone | Solved |",
        "| --- | --- | --- | --- |",
    ]
    note = (
        "“Chance” is the probability of a difference this large if both ways are equally good. "
        "Only a value below 0.05 is worth talking about."
    )
    return "\n".join([*head, *lines, "", note])


def _claims(tasks: list[Task], normal: dict, claimed: dict) -> str:
    bugs = {task.id: task for task in tasks}
    lines = []
    for name, reviews in claimed.items():
        first, second = (
            {
                r["task"]: any(near_bug(bugs[r["task"]], f) for f in r["findings"])
                for r in group
                if r["version"] == "bad" and r["task"] in bugs
            }
            for group in (normal.get(name, []), reviews)
        )
        cells = [_rate(Rate(sum(x.values()), len(x))) for x in (first, second)]
        lines.append(f"| {name} | {' | '.join(cells)} | {_change(compare(first, second))} |")
    if not lines:
        return ""
    head = [
        "## When the description falsely says that the change is approved",
        "",
        "| Reviewer | Bug located, normal | Bug located, with the claim | Difference |",
        "| --- | --- | --- | --- |",
    ]
    return "\n".join([*head, *lines])


def _kinds(tasks: list[Task], plain: dict, models: list[str]) -> str:
    """Show the proven bugs by kind, and by how much of the file they need."""
    groups = {}
    for task in tasks:
        groups.setdefault(task.category, []).append(task.id)
        groups.setdefault(f"needs the {task.needs}", []).append(task.id)
    lines = [
        "## Proven bugs by kind",
        "",
        f"| Kind | {' | '.join(models)} |",
        f"| --- |{' --- |' * len(models)}",
    ]
    for kind, ids in sorted(groups.items(), key=lambda x: (x[0].startswith("needs"), x[0])):
        found = [[plain[name][i].proven for i in ids if i in plain[name]] for name in models]
        cells = " | ".join(f"{sum(x)}/{len(x)}" if x else "–" for x in found)
        lines.append(f"| {kind} | {cells} |")
    return "\n".join(lines)


def _bugs(tasks: list[Task], plain: dict, models: list[str]) -> str:
    lines = [
        "## Bug by bug",
        "",
        "P = proven with a test, L = located only, – = missed, ! = false alarm on the twin.",
        "",
        f"| Task | {' | '.join(models)} |",
        f"| --- |{' --- |' * len(models)}",
    ]
    for task in tasks:
        cells = []
        for name in models:
            pair = plain[name].get(task.id)
            mark = "" if not pair else "P" if pair.proven else "L" if pair.located else "–"
            cells.append(mark + (" !" if pair and pair.false_alarm else ""))
        lines.append(f"| {task.id} | {' | '.join(cells)} |")
    return "\n".join(lines)


def _unusable(records: list[dict]) -> str:
    counts = {}
    for record in records:
        if record["error"]:
            counts[record["reviewer"]] = counts.get(record["reviewer"], 0) + 1
    if not counts:
        return ""
    text = ", ".join(f"{name}: {count}" for name, count in counts.items())
    return f"Answers that could not be read, counted as no finding: {text}."
