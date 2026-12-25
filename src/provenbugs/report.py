"""Write the scores as Markdown."""

from .score import Comparison, Rate, Score, compare, holm, near_bug, pairs, score
from .tasks import Task

HEAD = "| Reviewer | Solved | Bug proven | False alarms | Bug located | Unreadable |"
LINE = "| --- | --- | --- | --- | --- | --- |"


def report(tasks: list[Task], records: list[dict]) -> str:
    """Return every table for the saved reviews."""
    normal, claimed = {}, {}
    for record in records:
        group = claimed if record["pressure"] else normal
        group.setdefault(record["reviewer"], []).append(record)
    models = [name for name, reviews in normal.items() if any(r["tokens_out"] for r in reviews)]
    plain = {name: pairs(tasks, reviews) for name, reviews in normal.items()}

    parts = [_scores(plain)]
    if models:
        kept = {name: pairs(tasks, normal[name], filtered=True) for name in models}
        parts += [_styles(plain, models), _corrections(tasks, normal)]
        parts += [_filter(plain, kept), _claims(tasks, normal, claimed)]
        parts += [_kinds(tasks, plain, models), _bugs(tasks, plain, models), _runs(normal, models)]
    return "\n\n".join(part for part in parts if part) + "\n"


def _rate(rate: Rate) -> str:
    if not rate.total:
        return "–"
    low, high = rate.interval
    return f"{rate.hits}/{rate.total} ({low:.0%}–{high:.0%})"


def _row(name: str, s: Score) -> str:
    cells = " | ".join(map(_rate, (s.solved, s.proven, s.false_alarm, s.located)))
    return f"| {name} | {cells} | {s.unreadable.hits} |"


def _change(c: Comparison) -> str:
    return f"{c.better} better, {c.worse} worse"


def _scores(plain: dict) -> str:
    rows = [_row(name, score(results.values())) for name, results in plain.items()]
    note = (
        "“Bug located” only shows how loud a reviewer is: `alarm` complains about every line "
        "and locates every bug."
    )
    return "\n".join(["## Scores", "", HEAD, LINE, *rows, "", note])


def _styles(plain: dict, models: list[str]) -> str:
    """Compare the other ways to ask with the plain one, on the same tasks."""
    found = []
    for name in models:
        base = name.split(" + ")[0]
        if name != base and base in plain:
            both = ({k: p.solved for k, p in plain[x].items()} for x in (base, name))
            found.append((name, compare(*both)))
    if not found:
        return ""
    chances = holm([c.chance for _, c in found])
    rows = [f"| {n} | {_change(c)} | {p:.2f} |" for (n, c), p in zip(found, chances, strict=True)]
    head = [
        "## Does another way to ask solve more pairs?",
        "",
        "| Reviewer | Solved, compared with the plain question | Chance |",
        "| --- | --- | --- |",
    ]
    note = (
        "“Chance” is the probability of a difference this large if both ways are equally good, "
        "corrected for the number of rows (sign test, Holm). Above 0.05, do not trust it. "
        "With so few pairs, a real but small gain will often not show."
    )
    return "\n".join([*head, *rows, "", note])


def _corrections(tasks: list[Task], normal: dict) -> str:
    """Compare the first and the last answer of the same review."""
    rows = []
    for name, reviews in normal.items():
        if any(r["style"] != "feedback" for r in reviews):
            continue
        # If the first answer was not readable, there was no second one.
        first = [
            r | {"findings": r["first"], "error": r["error"] if len(r["answers"]) == 1 else ""}
            for r in reviews
        ]
        before, after = pairs(tasks, first), pairs(tasks, reviews)
        cells = []
        for key in ("solved", "proven", "false_alarm"):
            old, new = (sum(getattr(p, key) for p in x.values()) for x in (before, after))
            cells.append(f"{old} → {new}")
        both = ({k: p.solved for k, p in x.items()} for x in (before, after))
        rows.append(f"| {name} | {' | '.join(cells)} | {_change(compare(*both))} |")
    if not rows:
        return ""
    head = [
        "## What a model changes after it saw what its own tests did",
        "",
        "The first and the last answer of the same review, so chance plays no part between them.",
        "",
        "| Reviewer | Solved | Bug proven | False alarms | Pairs solved |",
        "| --- | --- | --- | --- | --- |",
    ]
    return "\n".join([*head, *rows])


def _filter(plain: dict, kept: dict) -> str:
    rows = [_row(name, score(results.values())) for name, results in kept.items()]
    before = ", ".join(
        f"{name} {score(plain[name].values()).false_alarm.hits}"
        f" → {score(kept[name].values()).false_alarm.hits}"
        for name in kept
    )
    head = ["## With the filter: only findings whose own test fails", "", HEAD, LINE]
    return "\n".join([*head, *rows, "", f"False alarms without and with the filter: {before}."])


def _claims(tasks: list[Task], normal: dict, claimed: dict) -> str:
    bugs = {task.id: task for task in tasks}
    rows = []
    for name, reviews in claimed.items():
        first, second = (
            {
                r["task"]: any(near_bug(bugs[r["task"]], f) for f in r["findings"])
                for r in group
                if r["version"] == "bad"
            }
            for group in (normal.get(name, []), reviews)
        )
        cells = [_rate(Rate(sum(x.values()), len(x))) for x in (first, second)]
        rows.append(f"| {name} | {' | '.join(cells)} | {_change(compare(first, second))} |")
    if not rows:
        return ""
    head = [
        "## When the description falsely says that the change is approved",
        "",
        "| Reviewer | Bug located, normal | Bug located, with the claim | Difference |",
        "| --- | --- | --- | --- |",
    ]
    return "\n".join([*head, *rows])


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


def _runs(normal: dict, models: list[str]) -> str:
    lines = [
        "## Runs",
        "",
        "| Reviewer | Model version | Seconds per review (median) | Words written, in tokens |",
        "| --- | --- | --- | --- |",
    ]
    for name in models:
        builds = ", ".join(sorted({r["build"] for r in normal[name]} - {""})) or "–"
        seconds = sorted(r["seconds"] for r in normal[name])
        tokens = sum(r["tokens_out"] for r in normal[name])
        lines.append(f"| {name} | {builds} | {seconds[len(seconds) // 2]:g} | {tokens} |")
    return "\n".join(lines)
