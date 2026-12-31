"""Let a reviewer look at every change and keep its answers in a file."""

import ast
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

from . import reviewers
from .reviewers import prompt
from .sandbox import Result
from .tasks import VERSIONS, Change, Task

NO_TEST = Result("invalid", "The reviewer gave no test.")
# Every line that `run` writes starts like this.
START = b'{"reviewer": '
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
    known = set()
    if output.exists():
        _repair(output)
        known = {_key(r) for r in read([output])}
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


# Code that calls one of these can see its own local names.
SEES_NAMES = {"dir", "eval", "exec", "locals", "vars"}
SCOPES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def rewritten(change: Change) -> Change:
    """Return code that behaves the same and is written differently.

    It has no comments and another layout, its local variables have other names, and it has
    statements that do nothing. So neither the text nor the structure is what it was.
    """
    tree = ast.parse(change.after)
    _disguise(tree)
    text = ast.unparse(ast.fix_missing_locations(tree)) + "\n"
    return replace(change, files=change.files | {change.file: text.encode()})


def _disguise(tree: ast.Module) -> None:
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    if used & SEES_NAMES:
        return
    unused = _new_name("_unused", used)
    for function in ast.walk(tree):
        if isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
            names = {name: _new_name(f"{name}_", used) for name in _locals(function)}
            for node in ast.walk(function):
                if isinstance(node, ast.Name) and node.id in names:
                    node.id = names[node.id]
            start = 0 if ast.get_docstring(function) is None else 1
            function.body.insert(start, ast.parse(f"{unused} = None").body[0])
    tree.body.append(ast.parse(f"{unused} = None").body[0])


def _new_name(name: str, used: set[str]) -> str:
    while name in used:
        name += "_"
    return name


def _locals(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Return the variables that only the function itself knows, so they can be renamed."""
    stored, other = set(), set()
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            stored.add(node.id)
        elif isinstance(node, ast.arg):
            other.add(node.arg)
        elif isinstance(node, ast.Global | ast.Nonlocal):
            other.update(node.names)
        elif isinstance(node, ast.alias):
            other.add(node.asname or node.name.partition(".")[0])
        elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar) and node.name:
            other.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            other.add(node.rest)
        # A scope inside can have a name of its own that is the same, so leave all of its names.
        if isinstance(node, SCOPES) and node is not function:
            other.update(n.id for n in ast.walk(node) if isinstance(n, ast.Name))
            other.add(getattr(node, "name", ""))
    return stored - other


def stamp(task: Task, version: str, pressure: bool, style: str) -> str:
    """Return a short code for everything that was asked and how it is judged.

    If a task or a prompt changes, answers from before no longer count.
    """
    asked = prompt(task.change(version), pressure, style)
    schema = reviewers.STEPS_SCHEMA if style == "steps" else reviewers.SCHEMA
    parts = [asked, schema, task.good, task.bad]
    if style == "feedback":
        parts += [reviewers.FEEDBACK, reviewers.RESULTS, reviewers.ROUNDS]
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


def _repair(output: Path) -> None:
    """Make the last line whole, so that the next answer starts on a line of its own.

    Only a last line without a line break can be left over from an interrupted write.
    """
    data = output.read_bytes()
    end = data.rfind(b"\n") + 1
    if end == len(data):
        return
    # Zero bytes can follow after a power cut. Any other text is not from us and must stay.
    last = data[end:].rstrip(b"\0")
    if last[: len(START)] != START[: len(last)]:
        raise ValueError(f"{output}: the last line is not a saved answer, nothing was changed")
    # A broken earlier line is an error, and then the file must stay as it is.
    for line in data[:end].decode("utf-8").replace("\r\n", "\n").split("\n"):
        if line:
            json.loads(line)
    try:
        # A write can also stop inside a character, which fails here too.
        json.loads(data[end:].decode("utf-8"))
    except ValueError:
        with output.open("r+b") as file:
            file.truncate(end)
        print(f"{output}: removed the incomplete last line", flush=True)
    else:
        with output.open("ab") as file:
            file.write(b"\n")
        print(f"{output}: added the missing line break at the end", flush=True)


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
