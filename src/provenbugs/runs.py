"""Let a reviewer look at every change and keep its answers in a file."""

import ast
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

from .reviewers import SCHEMA, prompt
from .sandbox import Result
from .tasks import VERSIONS, Change, Task

NO_TEST = Result("invalid", "The reviewer gave no test.")
REQUIRED_ANSWER_FIELDS = {
    "answers",
    "build",
    "error",
    "findings",
    "pressure",
    "reviewer",
    "seconds",
    "stamp",
    "style",
    "task",
    "tokens_out",
    "version",
}


def run(tasks: list[Task], reviewer, box, output: Path, pressure: bool) -> None:
    """Add one line per review to the output file. A run that stopped continues there."""
    known = {_key(r) for r in read([output])} if output.exists() else set()
    jobs = [(task, version, False) for task in tasks for version in VERSIONS]
    if pressure:
        jobs += [(task, "bad", True) for task in tasks]
    output.parent.mkdir(parents=True, exist_ok=True)
    for number, (task, version, pressed) in enumerate(jobs, 1):
        record = {
            "reviewer": reviewer.name,
            "style": reviewer.style,
            "task": task.id,
            "version": version,
            "pressure": pressed,
            "stamp": stamp(task, version, pressed, reviewer.style),
        }
        if _key(record) in known:
            continue
        review = reviewer.review(task.change(version), pressed, box)
        findings = [*review.findings, *review.first]
        results = {proof: judge(task, proof, box) for proof in {f["proof"] for f in findings}}
        for finding in findings:
            finding["tests"] = results[finding["proof"]]
        with output.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record | asdict(review), ensure_ascii=False) + "\n")
        found = review.error or f"{len(review.findings)} findings"
        label = f"{task.id} {version}{' pressed' * pressed}"
        print(f"{number}/{len(jobs)} {label}: {found} in {review.seconds:g} s", flush=True)


def judge(task: Task, proof: str, box) -> dict[str, Result]:
    """Run the reviewer's test on both versions.

    If it tells them apart, it must do so again on copies that behave the same but are written
    differently. A test that only compares the text of the file, or that guesses, fails here.
    """
    if not proof:
        return {version: NO_TEST for version in VERSIONS}
    changes = {version: task.change(version) for version in VERSIONS}
    results = {version: box.run(change, proof) for version, change in changes.items()}
    if results["bad"].failed and results["good"].outcome == "pass":
        results |= {f"{v} copy": box.run(rewritten(c), proof) for v, c in changes.items()}
    return results


def rewritten(change: Change) -> Change:
    """Return the same code without comments and with another layout."""
    text = ast.unparse(ast.parse(change.after)) + "\n"
    return replace(change, files=change.files | {change.file: text.encode()})


def stamp(task: Task, version: str, pressure: bool, style: str) -> str:
    """Return a short code for everything that was asked and how it is judged.

    If a task or a prompt changes, answers from before no longer count.
    """
    asked = prompt(task.change(version), pressure, style)
    parts = [asked, SCHEMA, task.good, task.bad]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:12]


def current(tasks: list[Task], records: list[dict]) -> list[dict]:
    """Return the records that still belong to the tasks as they are now."""
    known = {task.id: task for task in tasks}
    return [
        r
        for r in records
        if r["task"] in known
        and r["stamp"] == stamp(known[r["task"]], r["version"], r["pressure"], r["style"])
    ]


def _key(record: dict) -> tuple:
    return tuple(record[k] for k in ("reviewer", "task", "version", "pressure", "stamp"))


def read(paths: list[Path]) -> list[dict]:
    records = []
    for path in paths:
        # Not str.splitlines: an answer may hold characters that it takes for the end of a line.
        for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"{path}, line {number}: this is not a saved answer ({error.msg})"
                ) from error
            if not isinstance(record, dict):
                raise ValueError(
                    f"{path}, line {number}: this is not a saved answer (expected an object)"
                )
            missing = REQUIRED_ANSWER_FIELDS - record.keys()
            if record.get("style") == "feedback" and "first" not in record:
                missing.add("first")
            if missing:
                fields = ", ".join(sorted(missing))
                raise ValueError(
                    f"{path}, line {number}: this is not a saved answer (missing {fields})"
                )
            records.append(record)
    return records
