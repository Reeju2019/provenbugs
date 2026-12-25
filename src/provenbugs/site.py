"""Write one HTML page on which every answer can be opened."""

import json
from importlib.resources import files

from .report import first_and_last, in_order
from .score import Rate, near_bug, pairs, proven, score
from .tasks import Task

WAYS = {
    "plain": "asked once",
    "feedback": "when it sees its own test results",
    "steps": "when it works step by step",
}


def site(tasks: list[Task], records: list[dict]) -> str:
    """Return the page. It holds everything it needs and loads nothing from elsewhere."""
    groups = {}
    for record in in_order(records):
        # Reviewers that write no text have no answers to show.
        if not record["pressure"] and record["tokens_out"]:
            groups.setdefault(record["reviewer"], []).append(record)
    if not groups:
        raise ValueError("no answers of a model in these files")
    reviewers = [_reviewer(tasks, name, reviews) for name, reviews in groups.items()]
    best = max(range(len(reviewers)), key=lambda i: reviewers[i]["solved"][0])
    changes = [_change(tasks, r) for r in groups.values() if r[0]["style"] == "feedback"]
    data = {
        "intro": _intro(reviewers, reviewers[best]),
        "best": best,
        "reviewers": reviewers,
        "changes": changes,
        "tasks": [_task(task) for task in tasks],
    }
    # "<" would let a model's answer end the script element.
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = files("provenbugs").joinpath("site.html").read_text(encoding="utf-8")
    return page.replace("/*DATA*/", text)


def _intro(reviewers: list[dict], best: dict) -> str:
    plain = [r for r in reviewers if r["style"] == "plain"] or reviewers

    def span(key: str) -> str:
        low, *_, high = sorted(r[key][0] for r in [*plain, *plain])
        return str(low) if low == high else f"{low} to {high}"

    models = len({r["model"] for r in reviewers})
    who = "One open model" if models == 1 else f"{models} open models"
    return (
        f"{who} looked for {best['total']} bugs in small code changes. Asked once, a model pointed"
        f" at {span('located')} of them, and proved {span('proven')} with a test of its own. The"
        f" best result is {best['solved'][0]} solved pairs, by {best['model']}"
        f" {WAYS[best['style']]}."
    )


def _change(tasks: list[Task], reviews: list[dict]) -> dict:
    """Return the scores before and after a model saw what its own tests did."""
    both = [score(results.values()) for results in first_and_last(tasks, reviews)]
    keys = {"proven": "proven", "alarm": "false_alarm", "solved": "solved"}
    return {"model": reviews[0]["reviewer"].split(" + ")[0]} | {
        key: [getattr(s, name).hits for s in both] for key, name in keys.items()
    }


def _reviewer(tasks: list[Task], name: str, records: list[dict]) -> dict:
    results = pairs(tasks, records)
    total = score(results.values())
    reviews = {(r["task"], r["version"]): r for r in records}
    shown = {}
    for task in tasks:
        if task.id not in results:
            continue
        pair = results[task.id]
        marks = {
            "bad": "P" if pair.proven else "L" if pair.located else "N",
            "good": "A" if pair.false_alarm else "N",
        }
        shown[task.id] = {
            version: {
                "mark": mark,
                "error": reviews[task.id, version]["error"],
                "answers": reviews[task.id, version]["answers"],
                "findings": [
                    f | {"near": near_bug(task, f), "proven": proven(task, f)}
                    for f in reviews[task.id, version]["findings"]
                ],
            }
            for version, mark in marks.items()
        }
    return {
        "name": name,
        "model": name.split(" + ")[0],
        "style": records[0]["style"],
        "total": len(results),
        "solved": _bar(total.solved),
        "proven": _bar(total.proven),
        "alarm": _bar(total.false_alarm),
        "located": _bar(total.located),
        "results": shown,
    }


def _bar(rate: Rate) -> list[float]:
    """Return the hits, and the range of the true share for the page to draw."""
    return [rate.hits, *(round(x, 3) for x in rate.interval)]


def _task(task: Task) -> dict:
    facts = {k: getattr(task, k) for k in ("id", "title", "description", "category", "bug")}
    return facts | {v: _lines(task, v) for v in ("bad", "good")}


def _lines(task: Task, version: str) -> list[tuple[str, str]]:
    """Return the file after the change, with a mark on each line that is new or wrong."""
    change = task.change(version)
    wrong = task.bug_lines() if version == "bad" else set()
    return [
        ("bug" if n in wrong else "add" if n in change.added_lines else "", f"{n:2}  {line}")
        for n, line in enumerate(change.after.removesuffix("\n").split("\n"), 1)
    ]
