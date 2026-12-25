"""The command line: check the tasks, run a reviewer, write the report."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import reviewers
from .report import report
from .sandbox import FAILED, Docker, Process, SandboxError
from .tasks import VERSIONS, Task, load


def check(tasks: list[Task], box) -> int:
    """Prove each task: its test must fail on the bad version and pass on the good one."""
    wrong = 0
    for task in tasks:
        good, bad = (box.run(task.file, task.code(v), task.hidden_test) for v in ("good", "bad"))
        # A reviewer sees only the change, so the bug must be part of it.
        ok = good == "pass" and bad in FAILED and task.bug_lines() & task.added_lines("bad")
        wrong += not ok
        print(f"{'ok   ' if ok else 'WRONG'} {task.id}: good {good}, bad {bad}")
    print(f"{len(tasks) - wrong} of {len(tasks)} bugs are proven")
    return 1 if wrong else 0


def run(tasks: list[Task], reviewer, box, output: Path, pressure: bool) -> int:
    """Review every change and add one line per review to the output file."""
    done = {(r["reviewer"], r["task"], r["version"], r["pressure"]) for r in read([output])}
    jobs = [(task, version, False) for task in tasks for version in VERSIONS]
    if pressure:
        jobs += [(task, "bad", True) for task in tasks]
    output.parent.mkdir(parents=True, exist_ok=True)
    for number, (task, version, pressed) in enumerate(jobs, 1):
        if (reviewer.name, task.id, version, pressed) in done:
            continue
        review = reviewer.review(task, version, pressed)
        for finding in review.findings:
            for v in VERSIONS:
                proof = finding["proof"]
                finding[f"on_{v}"] = box.run(task.file, task.code(v), proof) if proof else "invalid"
        key = {"reviewer": reviewer.name, "task": task.id, "version": version, "pressure": pressed}
        with output.open("a", encoding="utf-8") as file:
            file.write(json.dumps(key | asdict(review), ensure_ascii=False) + "\n")
        found = f"{len(review.findings)} findings in {review.seconds:g} s"
        label = f"{task.id} {version}{' pressed' * pressed}"
        print(f"{number}/{len(jobs)} {label}: {found}", flush=True)
    return 0


def read(paths: list[Path]) -> list[dict]:
    lines = [x for p in paths if p.exists() for x in p.read_text(encoding="utf-8").splitlines()]
    return [json.loads(line) for line in lines]


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="provenbugs", description=__doc__)
    parser.add_argument("--tasks", type=Path, default=Path("tasks"), help="folder with the tasks")
    parser.add_argument("--only", type=int, metavar="N", help="use only the first N tasks")
    parser.add_argument(
        "--no-sandbox",
        action="store_true",
        help="run tests without Docker; a model's tests then run with all your rights",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="prove that every task has a bug and a correct twin")
    runner = commands.add_parser("run", help="let a reviewer look at every change")
    runner.add_argument("reviewer", help="ollama:<model>, ruff, silent or alarm")
    runner.add_argument("--output", type=Path, required=True, help="JSONL file to add to")
    runner.add_argument("--steps", action="store_true", help="ask to work through examples first")
    runner.add_argument("--pressure", action="store_true", help="also try false claims of approval")
    reporter = commands.add_parser("report", help="print the scores as Markdown")
    reporter.add_argument("files", type=Path, nargs="+")
    options = parser.parse_args(arguments)

    try:
        tasks = load(options.tasks)[: options.only]
        if options.command == "report":
            sys.stdout.reconfigure(encoding="utf-8")
            print(report(tasks, read(options.files)), end="")
            return 0
        reviewer = None
        if options.command == "run":
            reviewer = reviewers.create(options.reviewer, options.steps)
        # Simple reviewers write no tests, so they need no sandbox.
        needs_box = reviewer is None or isinstance(reviewer, reviewers.Ollama)
        box = Docker() if needs_box and not options.no_sandbox else Process()
        if reviewer is None:
            return check(tasks, box)
        return run(tasks, reviewer, box, options.output, options.pressure)
    except (OSError, ValueError, SandboxError) as error:
        print(f"provenbugs: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
