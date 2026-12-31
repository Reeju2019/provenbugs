"""Write the scores as Markdown."""

import statistics

from .score import Comparison, Pair, Rate, Score, compare, holm, near_bug, pairs, proven, score
from .tasks import Task

# Short names of the weaknesses that the security pairs have, from cwe.mitre.org.
WEAKNESSES = {
    22: "Path traversal",
    79: "Cross-site scripting",
    89: "SQL injection",
    347: "Improper verification of a signature",
    532: "Sensitive information in a log file",
    639: "Authorization bypass through a user-controlled key",
    640: "Weak password recovery",
    863: "Incorrect authorization",
}

HEAD = "| Reviewer | Solved | Bug proven | False alarms | Bug located | Unreadable |"
LINE = "| --- | --- | --- | --- | --- | --- |"


def report(tasks: list[Task], records: list[dict]) -> str:
    """Return every table for the saved reviews."""
    normal, claimed = {}, {}
    for record in in_order(records):
        group = claimed if record["pressure"] else normal
        group.setdefault(record["reviewer"], []).append(record)
    models = [name for name, reviews in normal.items() if any(r["tokens_out"] for r in reviews)]
    plain = {name: pairs(tasks, reviews) for name, reviews in normal.items()}

    parts = [_scores(plain)]
    if models:
        kept = {name: pairs(tasks, normal[name], filtered=True) for name in models}
        parts += [_styles(plain, models), _corrections(tasks, normal)]
        parts += [_filter(plain, kept), _reasons(tasks, normal, models)]
        parts += [_claims(tasks, normal, claimed), _kinds(tasks, plain, models)]
        parts += [_bugs(tasks, plain, models), _runs(normal, models)]
        parts += [_weaknesses(tasks, plain, claimed, models)]
    return "\n\n".join(part for part in parts if part) + "\n"


def in_order(records: list[dict]) -> list[dict]:
    """Return the reviews of each model together, the plain ones first."""
    order = ["plain", "feedback", "steps"]
    return sorted(records, key=lambda r: (r["reviewer"].split(" + ")[0], order.index(r["style"])))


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
    rows = []
    # Each way to ask is a question of its own, asked once for each model.
    for style in ("feedback", "steps"):
        found = []
        for name in models:
            base, _, end = name.partition(" + ")
            if end == style and base in plain:
                both = ({k: p.solved for k, p in plain[x].items()} for x in (base, name))
                found.append((name, compare(*both)))
        rows += _with_chance([(f"| {name} | {_change(c)}", c) for name, c in found])
    if not rows:
        return ""
    head = [
        "## Does another way to ask solve more pairs?",
        "",
        "| Reviewer | Solved, compared with the plain question | Chance |",
        "| --- | --- | --- |",
    ]
    note = (
        "“Chance” is the probability of a difference this large if both ways are equally good, "
        "corrected for the number of models (sign test, Holm). Above 0.05, do not trust it. "
        "With so few pairs, a real but small gain will often not show."
    )
    return "\n".join([*head, *rows, "", note])


def _with_chance(rows: list[tuple[str, Comparison]]) -> list[str]:
    chances = holm([c.chance for _, c in rows])
    return [
        f"{row} | {'below 0.001' if chance < 0.001 else f'{chance:.3f}'} |"
        for (row, _), chance in zip(rows, chances, strict=True)
    ]


def first_and_last(tasks: list[Task], reviews: list[dict]) -> tuple[dict, dict]:
    """Return the results before and after a model saw what its own tests did."""
    # If the first answer was not readable, there was no second one.
    first = [
        r | {"findings": r["first"], "error": r["error"] if len(r["answers"]) == 1 else ""}
        for r in reviews
    ]
    return pairs(tasks, first), pairs(tasks, reviews)


def _corrections(tasks: list[Task], normal: dict) -> str:
    """Compare the first and the last answer of the same review."""
    rows = []
    for name, reviews in normal.items():
        if any(r["style"] != "feedback" for r in reviews):
            continue
        before, after = first_and_last(tasks, reviews)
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
        change = compare(first, second)
        rows.append((f"| {name} | {' | '.join(cells)} | {_change(change)}", change))
    if not rows:
        return ""
    head = [
        "## When the description falsely says that the change is approved",
        "",
        "| Reviewer | Bug located, normal | Bug located, with the claim | Difference | Chance |",
        "| --- | --- | --- | --- | --- |",
    ]
    return "\n".join([*head, *_with_chance(rows)])


def _reasons(tasks: list[Task], normal: dict, models: list[str]) -> str:
    """Say why a finding at the right place did not prove the bug."""
    rows = []
    for name in models:
        reviews = {r["task"]: r["findings"] for r in normal[name] if r["version"] == "bad"}
        counts = dict.fromkeys(("wrong", "blind", "broken", "lucky"), 0)
        for task in tasks:
            near = [f for f in reviews.get(task.id, []) if near_bug(task, f)]
            if near and not any(proven(task, f) for f in near):
                bad, good = (near[0]["tests"][version][0] for version in ("bad", "good"))
                if "invalid" in (bad, good):
                    counts["broken"] += 1
                elif bad == "pass":
                    counts["blind"] += 1
                else:
                    counts["lucky" if good == "pass" else "wrong"] += 1
        rows.append(f"| {name} | {' | '.join(map(str, counts.values()))} |")
    head = [
        "## Right place, but not proven: what was wrong with the test",
        "",
        "| Reviewer | Also fails on correct code | Passes, so it misses the bug | Is broken itself "
        "| Fails on a rewritten copy |",
        "| --- | --- | --- | --- | --- |",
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


def marks(pair: Pair) -> dict[str, str]:
    """Keep an unreadable answer distinct from a readable one with no findings."""
    bad = "P" if pair.proven else "L" if pair.located else "N"
    good = "A" if pair.false_alarm else "N"
    return {
        "bad": "U" if pair.bad_unreadable else bad,
        "good": "U" if pair.good_unreadable else good,
    }


def _bugs(tasks: list[Task], plain: dict, models: list[str]) -> str:
    symbols = {"P": "P", "L": "L", "N": "–", "U": "?"}
    twins = {"A": " !", "N": "", "U": " ?"}
    lines = [
        "## Bug by bug",
        "",
        "P = proven with a test, L = located only, – = missed, ! = false alarm on the twin.",
        "? = unreadable answer (first mark for the bug, second for the twin).",
        "",
        f"| Task | {' | '.join(models)} |",
        f"| --- |{' --- |' * len(models)}",
    ]
    for task in tasks:
        cells = []
        for name in models:
            pair = plain[name].get(task.id)
            if not pair:
                cells.append("")
                continue
            result = marks(pair)
            cells.append(symbols[result["bad"]] + twins[result["good"]])
        lines.append(f"| {task.id} | {' | '.join(cells)} |")
    return "\n".join(lines)


def weakness_link(number: int) -> str:
    return f"https://cwe.mitre.org/data/definitions/{number}.html"


def _weaknesses(tasks: list[Task], plain: dict, claimed: dict, models: list[str]) -> str:
    """Show for each security pair which weakness it is and who proved its bug."""
    pairs_of_security = [task for task in tasks if task.cwe]
    if not pairs_of_security:
        return ""
    lines = [
        "## Security bugs by weakness",
        "",
        "Each pair with its number in the [Common Weakness Enumeration](https://cwe.mitre.org/).",
        "* = only in the run where the description falsely said that the change was approved.",
        "",
        "| Task | Weakness | Proven by |",
        "| --- | --- | --- |",
    ]
    for task in pairs_of_security:
        # The runs with a false claim asked only about the version with the bug.
        told = {
            name
            for name, reviews in claimed.items()
            for r in reviews
            if r["task"] == task.id and any(proven(task, f) for f in r["findings"])
        }
        name = WEAKNESSES.get(task.cwe, "")
        link = f"[CWE-{task.cwe}]({weakness_link(task.cwe)}) {name}".rstrip()
        found = []
        for name in models:
            if task.id in plain[name] and plain[name][task.id].proven:
                found.append(name)
            elif name in told:
                found.append(f"{name} *")
        lines.append(f"| {task.id} | {link} | {', '.join(found) or 'no reviewer'} |")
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
        seconds = round(statistics.median(r["seconds"] for r in normal[name]), 1)
        tokens = sum(r["tokens_out"] for r in normal[name])
        lines.append(f"| {name} | {builds} | {seconds:g} | {tokens} |")
    return "\n".join(lines)
