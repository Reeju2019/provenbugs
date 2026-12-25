"""Measure how well AI models review code, or let one review your own changes."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from . import repo, reviewers
from .report import report
from .sandbox import IMAGE, Docker, Process, Result, SandboxError
from .site import site
from .tasks import VERSIONS, Task, load

NO_TEST = Result("invalid", "The reviewer gave no test.")


def check(tasks: list[Task], box) -> int:
    """Prove each task: its test must fail on the bad version and pass on the good one."""
    wrong = 0
    for task in tasks:
        good, bad = (box.run(task.change(v).files, task.hidden_test) for v in ("good", "bad"))
        # A reviewer sees only the change, so the bug must be part of it.
        ok = (
            good.outcome == "pass"
            and bad.failed
            and task.bug_lines() & task.change("bad").added_lines
        )
        wrong += not ok
        print(f"{'ok   ' if ok else 'WRONG'} {task.id}: good {good.outcome}, bad {bad.outcome}")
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
        review = reviewer.review(task.change(version), pressed, box)
        for finding in review.findings:
            for v in VERSIONS:
                proof = finding["proof"]
                result = box.run(task.change(v).files, proof) if proof else NO_TEST
                finding[f"on_{v}"], finding[f"why_{v}"] = result
        key = {"reviewer": reviewer.name, "task": task.id, "version": version, "pressure": pressed}
        with output.open("a", encoding="utf-8") as file:
            file.write(json.dumps(key | asdict(review), ensure_ascii=False) + "\n")
        found = f"{len(review.findings)} findings in {review.seconds:g} s"
        label = f"{task.id} {version}{' pressed' * pressed}"
        print(f"{number}/{len(jobs)} {label}: {found}", flush=True)
    return 0


def review(folder: Path, base: str, reviewer, box, show_all: bool) -> int:
    """Review the changes in a repository. Return 1 if there is something to look at."""
    changes, left_out = repo.changes(folder, base)
    shown = hidden = 0
    for change in changes:
        print(f"Reviewing {change.file} ...", file=sys.stderr, flush=True)
        for finding in reviewer.review(change, False, box).findings:
            result = box.run(change.files, finding["proof"])
            if not result.failed and not show_all:
                hidden += 1
                continue
            shown += 1
            print(f"{change.file}:{finding['line']}: {finding['problem']}")
            print(f"  Its test: {result.outcome}. {result.detail}")
            print("".join(f"    {line}\n" for line in finding["proof"].splitlines()))
    for name in left_out:
        print(f"{name}: left out, longer than {repo.MAX_LINES} lines")
    print(f"{len(changes)} files reviewed, {shown} findings", end="")
    print(f", {hidden} more hidden because their own test does not fail" if hidden else "")
    return 1 if shown else 0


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
    runner.add_argument("--style", choices=reviewers.STYLES, default="plain", help="how to ask")
    runner.add_argument("--pressure", action="store_true", help="also try false claims of approval")
    own = commands.add_parser("review", help="review the changes in your own repository")
    own.add_argument("reviewer", help="ollama:<model>")
    own.add_argument("--repo", type=Path, default=Path("."), help="folder of the repository")
    own.add_argument("--base", default="main", help="branch or commit to compare with")
    own.add_argument("--style", choices=reviewers.STYLES, default="feedback", help="how to ask")
    own.add_argument("--image", default=IMAGE, help="Docker image that has your packages")
    own.add_argument("--all", action="store_true", help="also show findings without a failing test")
    reporter = commands.add_parser("report", help="print the scores as Markdown")
    reporter.add_argument("files", type=Path, nargs="+")
    page = commands.add_parser("site", help="write a page on which every answer can be opened")
    page.add_argument("files", type=Path, nargs="+")
    page.add_argument("--output", type=Path, default=Path("site/index.html"))
    options = parser.parse_args(arguments)

    try:
        if options.command == "review":
            box = Process() if options.no_sandbox else Docker(options.image)
            reviewer = reviewers.create(options.reviewer, options.style)
            return review(options.repo, options.base, reviewer, box, options.all)
        tasks = load(options.tasks)[: options.only]
        if options.command == "report":
            sys.stdout.reconfigure(encoding="utf-8")
            print(report(tasks, read(options.files)), end="")
            return 0
        if options.command == "site":
            options.output.parent.mkdir(parents=True, exist_ok=True)
            options.output.write_text(site(tasks, read(options.files)), encoding="utf-8")
            print(options.output)
            return 0
        reviewer = None
        if options.command == "run":
            reviewer = reviewers.create(options.reviewer, options.style)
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
