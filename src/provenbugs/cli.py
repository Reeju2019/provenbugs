"""Measure how well AI models review code, or let one review your own changes."""

import argparse
import os
import re
import secrets
import sys
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path
from threading import TIMEOUT_MAX
from unicodedata import category
from urllib.error import HTTPError, URLError

from . import output, repo, requirements, reviewers, settings
from .cache import Cache
from .output import SAID, Report
from .report import report
from .runs import current, read, run
from .sandbox import IMAGE, Docker, Process, Result, SandboxError
from .site import site
from .tasks import Change, Task, load


def check(tasks: list[Task], box) -> int:
    """Prove each task: its test must fail on the bad version and pass on the good one."""

    def prove(task: Task) -> tuple:
        return tuple(box.run(task.change(v), task.hidden_test) for v in ("good", "bad"))

    wrong = 0
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(prove, tasks))
    for task, (good, bad) in zip(tasks, results, strict=True):
        # A reviewer sees only the change, so the bug must be part of it.
        seen = task.bug_lines() & task.change("bad").added_lines
        ok = good.outcome == "pass" and bad.failed and seen
        wrong += not ok
        print(f"{'ok   ' if ok else 'WRONG'} {task.id}: good {good.outcome}, bad {bad.outcome}")
    print(f"{len(tasks) - wrong} of {len(tasks)} bugs are proven")
    return 1 if wrong else 0


def one_line(text: str) -> str:
    """Return the text in one line, without the characters that a terminal takes as commands."""
    text = " ".join(text.splitlines())
    return "".join("\N{REPLACEMENT CHARACTER}" if category(c) == "Cc" else c for c in text)


def _no_commands(text: str) -> str:
    """Return the text in one line that the log of GitHub Actions takes for no command.

    It does so for "##[" anywhere in a line.
    """
    return one_line(text).replace("##[", "## [")


def review(
    folder: Path,
    base: str,
    models: list,
    box,
    show_all: bool,
    save_tests: Path | None = None,
    paths: list[Path] | None = None,
    form: str = "text",
    sarif: Path | None = None,
) -> int:
    """Review the changes in a repository with each of the models.

    Return 0 if there is nothing to say, 1 if there are findings, and 2 if a file was not reviewed.
    With the form "text", each finding is printed as soon as it is known.
    """
    changes, left_out, not_reviewed = repo.changes(folder, base, paths)
    report = Report()
    for reason in left_out:
        report.leave_out(*reason.rpartition(": ")[::2])

    def say(*words, **options) -> None:
        """Print for people, where the output is not for a program."""
        if form == "text":
            print(*words, **options)

    def note(finding: dict) -> None:
        # An annotation is printed at once, so that it is not lost if the job runs out of time.
        if form == "github":
            print(output.annotation(finding, one_line), flush=True)

    saved = []
    needs_packages = False
    if not changes and not left_out:
        if not_reviewed:
            say(f"Nothing to review since {one_line(base)}: {not_reviewed}.")
        else:
            say(f"No Python file has changed since {one_line(base)}.")
    else:
        # What is left after Ctrl+C. Standard output may be for a program, so it gets nothing
        # that is not in its format.
        stream = sys.stdout if form == "text" else sys.stderr
        options = (show_all, save_tests, report, saved, say, note, stream)
        needs_packages = _look(changes, models, box, *options)
        _say_summary(report, needs_packages, say, not_reviewed)
    for path in saved:
        say(f"Saved test: {one_line(str(path))}")
    if sarif is not None:
        sarif.parent.mkdir(parents=True, exist_ok=True)
        sarif.write_text(output.sarif(report, version("provenbugs")), encoding="utf-8")
    if form == "json":
        print(output.as_json(report), end="")
    elif form == "github":
        print(*output.closing(report, one_line), sep="\n")
    return report.status


def _look(changes, models, box, show_all, save_tests, report, saved, say, note, stream) -> bool:
    """Ask each model about each change. Return True if a package is missing in the sandbox."""
    several = len(models) > 1
    names = [getattr(model, "model", getattr(model, "name", "")) for model in models]

    def add(change: Change, finding: dict, outcome: str, detail: str, **more) -> None:
        if save_tests is not None:
            saved.append(_save_test(save_tests, change, finding))
        report.findings.append(
            {"file": change.file, **finding, "outcome": outcome, "detail": detail}
            | {"failed_before": False, "sandbox_limit": "", "sandbox_hint": ""}
            | more
        )
        note(report.findings[-1])

    # An answer takes minutes, and there is nothing to find where the code stays the same.
    # A move can break an import, so a moved file is looked at first.
    report.unchanged = [c.file for c in changes if c.same_code and not c.moved_from]
    changes = [change for change in changes if change.file not in report.unchanged]
    needs_packages = False
    # Whether a file can be asked about, and the files that at least one model answered.
    ready: dict[str, bool] = {}
    answered: set[str] = set()

    def look_first(change: Change) -> bool:
        """Say what can be said without a model. Return True if a model is needed."""
        nonlocal needs_packages
        file = one_line(change.file)
        # If the code does not even load, every test fails and none of them means anything.
        loads = box.run(change, f"import {change.module}\nassert True")
        if loads.outcome != "pass":
            needs_packages |= _from_outside(change, loads)
            finding = _breaks_import(change, loads, box)
            if finding is None:
                reason = f"cannot be imported in the sandbox ({loads.detail})"
                report.leave_out(change.file, reason)
                return False
            add(change, finding, "import", loads.detail)
            where = file if finding["line"] is None else f"{file}:{finding['line']}"
            say(f"{where}: {one_line(finding['problem'])}")
            if change.file in change.before_files:
                say("  No model was asked: the file could be imported before the change.")
            else:
                say("  No model was asked: Python cannot read the new file.")
            return False
        if change.same_code:
            report.only_moved.append(change.file)
            return False
        return True

    turn, number = 0, 0
    try:
        # All files with one model, then all with the next: loading a model takes long.
        for turn, (reviewer, name) in enumerate(zip(models, names, strict=True)):  # noqa: B007
            for number, change in enumerate(changes):  # noqa: B007
                if change.file not in ready:
                    ready[change.file] = look_first(change)
                if not ready[change.file]:
                    continue
                file = one_line(change.file)
                count = f"{number + 1} of {len(changes)}"
                if several:
                    count += f" with {one_line(name)}"
                part = ", which is long: the model sees only parts of it" if change.shown else ""
                progress = f"Reviewing {count}: {_no_commands(file)}{part} ..."
                print(progress, file=sys.stderr, flush=True)
                answer, reason = _answer(reviewer, change, box)
                if answer is None:
                    reason = f"{name}: {reason}" if several else reason
                    report.leave_out(change.file, reason)
                    continue
                if change.file not in answered:
                    answered.add(change.file)
                    report.reviewed += 1
                for finding in _once(change, answer.findings):
                    result = _review_test(change, finding["proof"], box)
                    if not result.failed and result.outcome != "inconsistent" and not show_all:
                        report.hidden += 1
                        continue
                    if result.failed and result.limit and not show_all:
                        report.hidden_for_sandbox += 1
                        continue
                    where = file if finding["line"] is None else f"{file}:{finding['line']}"
                    if several and result.failed and not result.limit:
                        same = _found_before(report.findings, change.file, finding, name)
                        if same:
                            same["models"].append(name)
                            say(f"{where}: {one_line(name)} found this too.")
                            continue
                    # The model wrote this, and can copy terminal commands from the code.
                    say(f"{where}: {one_line(finding['problem'])}")
                    if several:
                        say(f"  Found by {one_line(name)}.")
                    old = hint = ""
                    if result.failed and result.limit:
                        say(f"  This does not count: {one_line(result.limit)}.")
                    elif result.failed:
                        old = _say_if_old(change, finding["proof"], box, result, say)
                        hint = result.hint
                        if hint:
                            say(f"  The sandbox may be the reason: {one_line(hint)}.")
                    reason = one_line(result.detail.partition("\n")[0])
                    say(f"  Its test {SAID[result.outcome]}{f' ({reason})' if reason else ''}:")
                    proof = finding["proof"].expandtabs(4).splitlines()
                    say("".join(f"    {one_line(line)}\n" for line in proof))
                    add(
                        change,
                        finding,
                        result.outcome,
                        result.detail,
                        failed_before=bool(old),
                        sandbox_limit=result.limit if result.failed else "",
                        sandbox_hint=hint,
                        **({"models": [name]} if several else {}),
                    )
    except KeyboardInterrupt:
        for later in range(turn, len(models)):
            by = f" by {one_line(names[later])}" if several else ""
            for change in changes[number if later == turn else 0 :]:
                print(f"Not reviewed{by}: {one_line(change.file)}", file=stream)
        raise
    return needs_packages


def _review_test(change: Change, proof: str, box) -> Result:
    """Check a review finding twice, then a third time if the outcomes agree.

    Keep invalid tests and sandbox limits separate. A timeout ends the check immediately.
    A disagreement is a finding to inspect, not proof of a bug.
    """
    first = box.run(change, proof)
    if first.outcome in ("invalid", "timeout") or first.limit:
        return first
    counts = Counter([first.outcome])
    hinted = first if first.hint else None
    for _ in range(2):
        result = box.run(change, proof)
        if result.outcome == "invalid" or result.limit:
            return result
        counts[result.outcome] += 1
        hinted = hinted or (result if result.hint else None)
        if result.outcome != first.outcome:
            detail = ", ".join(f"{outcome}: {number}" for outcome, number in counts.items())
            return Result("inconsistent", detail)
    return hinted or first


def _answer(reviewer, change: Change, box) -> tuple[reviewers.Review | None, str]:
    """Ask a model about one file, a second time in plain if it does not finish.

    Return its answer, or None and why there is none.
    """
    cache = getattr(reviewer, "cache", None)
    used = cache.used if cache else 0
    answer, reason = _ask(reviewer, change, box)
    if answer and answer.error:
        # Nearly always: it went round in circles until it reached the limit for one answer.
        reason = "the model did not finish its answer, try --style plain"
        second = reviewer.plain() if hasattr(reviewer, "plain") else None
        if second:
            said = "The model did not finish its answer. Asking again with --style plain ..."
            print(said, file=sys.stderr, flush=True)
            answer, reason = _ask(second, change, box)
            if answer and answer.error:
                reason = "the model did not finish its answer, also not with --style plain"
    if cache and cache.used > used:
        again = "Used the answer that the model gave before. --fresh asks again."
        print(again, file=sys.stderr, flush=True)
    if answer is None or answer.error:
        return None, reason
    return answer, ""


def _found_before(findings: list[dict], file: str, finding: dict, name: str) -> dict | None:
    """Return the proven finding of another model for the same line or with the same test."""
    for other in findings:
        if other["file"] != file or name in other.get("models", [name]) or not output.proves(other):
            continue
        same_line = finding["line"] is not None and other["line"] == finding["line"]
        if same_line or _same_test(other["proof"]) == _same_test(finding["proof"]):
            return other
    return None


def _say_summary(report: Report, needs_packages: bool, say, not_reviewed: str = "") -> None:
    shown = len(report.findings)
    if shown:
        say("A failing test can also expect the wrong thing. Read it before you change the code.")
    say(f"Files reviewed: {report.reviewed}. Findings: {shown}.", end="")
    if report.hidden:
        say(f" Hidden, because their own test does not fail: {report.hidden}.", end="")
    if report.hidden_for_sandbox:
        number = report.hidden_for_sandbox
        say(f" Hidden, because only the sandbox stops their test: {number}.", end="")
    say()
    if report.unchanged:
        names = ", ".join(map(one_line, report.unchanged))
        say(f"Not asked, because only comments or formatting changed: {names}")
    if report.only_moved:
        names = ", ".join(map(one_line, report.only_moved))
        say(f"Not asked, because the code only moved: {names}")
    if not_reviewed:
        say(f"Not reviewed: {not_reviewed}.")
    for entry in report.not_reviewed:
        say(f"Not reviewed: {one_line(entry['file'])}: {one_line(entry['reason'])}")
    if needs_packages:
        say(
            "Name your packages with --requirements requirements.txt, or use --image with a "
            "Docker image that has pytest and the packages of your project."
        )


def _ask(reviewer, change: Change, box) -> tuple[reviewers.Review | None, str]:
    """Return the answer about one file, or None and why there is none."""
    try:
        return reviewer.review(change, False, box), ""
    except HTTPError as error:
        # The server answered. A connection failure still stops the whole review.
        error.close()
        return None, str(error)
    except reviewers.BadReplyError as error:
        return None, str(error)
    except reviewers.AnswerTimeoutError:
        return None, "the model took longer than the time limit, try a longer --timeout"
    except Exception as error:
        # Transport and unavailable-model errors are fatal to the review.
        if isinstance(error, URLError) or (
            isinstance(error, ValueError) and isinstance(error.__cause__, URLError)
        ):
            raise
        for line in traceback.format_exc().splitlines():
            print(_no_commands(line), file=sys.stderr)
        print("Please report this error on GitHub.", file=sys.stderr)
        return None, f"{type(error).__name__}: {_no_commands(str(error))}"


def _from_outside(change: Change, loads: Result) -> bool:
    """Return True if the import needs a package that is not part of the repository."""
    kind, _, message = loads.detail.partition(": ")
    if kind == "ModuleNotFoundError":
        found = re.match(r"No module named '([\w.]+)'", message)
    elif kind == "ImportError":
        found = re.match(r"cannot import name '\w+' from '([\w.]+)'", message)
    else:
        return False
    if not found:
        return False
    known = {
        part.removesuffix(".py")
        for name in [*change.files, *change.before_files]
        for part in name.split("/")
    }
    known.update(name.partition(".")[0] for name in change.aliases)
    return found[1].partition(".")[0] not in known


def _breaks_import(change: Change, loads: Result, box) -> dict | None:
    """Return a finding if the change itself is why the file cannot be imported, else None."""
    # A sandbox is not a computer: it may lack a package, a variable or a program.
    if loads.outcome == "timeout" or loads.limit or loads.hint or _from_outside(change, loads):
        return None
    # The sandbox imports from a folder of its own, so this says nothing about the project.
    if "attempted relative import" in loads.detail:
        return None
    line = None
    broken = loads.detail.partition(":")[0] in ("SyntaxError", "IndentationError", "TabError")
    if broken:
        try:
            compile(change.after, change.file, "exec")
        except SyntaxError as error:
            line = error.lineno
        except (ValueError, RecursionError, MemoryError):
            pass
        else:
            # A newer Python than the one of the sandbox reads this.
            return None
    test = f"import {change.module}\nassert True\n"
    before = change.moved_from
    if before is None and change.file in change.before_files:
        before = replace(change, after=change.before, files=change.before_files)
    if before is None:
        if not broken:
            return None
    elif box.run(before, f"import {before.module}\nassert True").outcome != "pass":
        return None
    # A path into the sandbox, which only tells the reader where it was.
    detail = re.sub(r"\([^()]*[/\\]code[/\\]", "(", loads.detail)
    problem = f"This change breaks the import: {detail}"
    return {"line": line, "problem": problem, "proof": test}


def _same_test(test: str) -> str:
    return "\n".join(line.rstrip() for line in test.split("\n")).rstrip()


def _once(change: Change, findings: list[dict]) -> list[dict]:
    """Return each test once, and no line number that the file does not have.

    Small models repeat themselves, and make up lines.
    """
    lines = change.after.removesuffix("\n").count("\n") + 1
    found, seen = [], set()
    for finding in findings:
        test = _same_test(finding["proof"])
        # Without a test, two findings have nothing that shows they are the same.
        if test and test in seen:
            continue
        seen.add(test)
        line = finding["line"] if 1 <= finding["line"] <= lines else None
        found.append(finding | {"line": line})
    return found


def _save_test(folder: Path, change: Change, finding: dict) -> Path:
    """Create a proof file without replacing an existing test, even during another review."""
    folder.mkdir(parents=True, exist_ok=True)
    line = "no_line" if finding["line"] is None else finding["line"]
    stem = f"test_{Path(change.file).stem}_{line}"
    lines = finding["problem"].splitlines()
    lines += [f"Only provenbugs knows {path} as {name}." for name, path in change.aliases.items()]
    comments = "".join(f"# {one_line(line)}\n" for line in lines)
    proof = finding["proof"]
    number = 1
    while True:
        suffix = "" if number == 1 else f"_{number}"
        path = folder / f"{stem}{suffix}.py"
        try:
            with path.open("x", encoding="utf-8", newline="\n") as file:
                file.write(comments + proof + ("" if proof.endswith("\n") else "\n"))
        except FileExistsError:
            number += 1
            continue
        return path


def _say_if_old(change: Change, proof: str, box, result: Result, say=print) -> str:
    """Say so if a failed check of the test also fails on the code from before the change.

    Return how it fails there, or "" if it does not.
    """
    # A new file has no version before.
    if not change.before:
        return ""
    old = box.run(replace(change, files=change.before_files), proof)
    if old.outcome != result.outcome:
        return ""
    # Missing functions can cause import errors on the old version.
    if old.outcome == "crash" and old.detail.partition(":")[0] != result.detail.partition(":")[0]:
        return ""
    reason = one_line(old.detail.partition("\n")[0])
    say(f"  This test also fails without your change ({reason}).")
    return reason or old.outcome


def _select_tasks(tasks: list[Task], names: list[str]) -> list[Task]:
    """Keep task order and run each pair once, even if named in two ways."""
    selected = set()
    for name in names:
        matches = [task.id for task in tasks if task.id == name]
        if not matches and name.isdecimal():
            for task in tasks:
                number = task.id.partition("-")[0]
                if number.isdecimal() and int(number) == int(name):
                    matches.append(task.id)
        if not matches:
            raise ValueError(f"unknown task: {name}")
        if len(matches) > 1:
            raise ValueError(f"more than one task numbered {name}, use the full name")
        selected.add(matches[0])
    return [task for task in tasks if task.id in selected]


def main(arguments: list[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    # Models write characters that the console of Windows may not know.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        if options.command == "review":
            image_typed = options.image is not None
            if options.requirements is not None and options.no_sandbox:
                raise ValueError("--requirements is for the sandbox, so not with --no-sandbox")
            _use_settings(options)
            models = _models(options)
            # An image that a repository names is not fetched from the internet by itself.
            if options.no_sandbox:
                box = Process()
            elif options.requirements is not None:
                box = Docker(requirements.image(options.requirements))
            else:
                box = Docker(options.image, pull=image_typed)
            base = options.base
            if base is None:
                base = repo.default_base(options.repo)
            arguments = (options.repo, base, models, box, options.all, options.save_tests)
            arguments += (options.paths, options.format, options.sarif)
            if options.format != "text" or os.environ.get("GITHUB_ACTIONS") != "true":
                return review(*arguments)
            # In the log of GitHub Actions, a line from a model must not be a workflow command.
            resume = secrets.token_hex(16)
            print(f"::stop-commands::{resume}", flush=True)
            try:
                return review(*arguments)
            finally:
                print(f"::{resume}::", flush=True)
        if options.only is not None and options.only < 1:
            raise ValueError(f"--only must be positive, got {options.only}")
        tasks = load(options.tasks)
        if options.task:
            tasks = _select_tasks(tasks, options.task)
        number, parts = options.part
        tasks = tasks[: options.only][number - 1 :: parts]
        if options.command == "check":
            return check(tasks, Process() if options.no_sandbox else Docker())
        if options.command == "run":
            _check_address([options.reviewer], options.address)
            reviewer = reviewers.create(options.reviewer, options.style, address=options.address)
            # The simple reviewers are our own code, so their tests need no sandbox.
            trusted = options.no_sandbox or not isinstance(reviewer, reviewers.Model)
            box = Process() if trusted else Docker()
            run(tasks, reviewer, box, options.output, options.pressure)
            return 0
        records = read(options.files)
        if options.task:
            selected = {task.id for task in tasks}
            records = [record for record in records if record["task"] in selected]
        valid = current(tasks, records)
        if len(valid) < len(records):
            old = len(records) - len(valid)
            print(f"Left out {old} answers to tasks or prompts that changed.", file=sys.stderr)
        if options.command == "report":
            print(report(tasks, valid), end="")
        else:
            options.output.parent.mkdir(parents=True, exist_ok=True)
            options.output.write_text(site(tasks, valid), encoding="utf-8")
            print(options.output)
        return 0
    except KeyboardInterrupt:
        print("provenbugs: stopped", file=sys.stderr)
        return 130
    except requirements.RequirementsError as error:
        # What pip said, line by line.
        # The mark in front, so that no line can start a command of GitHub Actions either.
        print(*(f"| {_no_commands(line)}" for line in error.log), sep="\n", file=sys.stderr)
        print(f"provenbugs: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, SandboxError) as error:
        print(f"provenbugs: {_no_commands(str(error))}", file=sys.stderr)
        return 2


def _use_settings(options) -> None:
    """Add what pyproject.toml says to what was not typed, and say what was taken from it."""
    try:
        found = settings.load(repo.top(options.repo))
    except repo.NotARepositoryError:
        # The review says so itself.
        found = {}
    typed = options.reviewer
    known = typed is not None and (typed.startswith(reviewers.MODELS) or typed in reviewers.SIMPLE)
    used = {}
    if "model" in found and not known:
        # The first word was not a reviewer, so it is one of the files.
        if typed is not None:
            options.paths = [Path(typed), *options.paths]
        options.reviewer = used["model"] = found["model"]
    if options.reviewer is None:
        raise ValueError(
            "name a model, such as ollama:qwen3.5:4b, or set model in [tool.provenbugs] "
            "of pyproject.toml"
        )
    # A branch under review must not choose a comparison that hides its own commits.
    suggested = found.get("base")
    if options.base is None and suggested and suggested != repo.default_base(options.repo):
        raise ValueError("pyproject.toml changes the default comparison. Choose --base explicitly.")
    for name in ("image", "base", "timeout"):
        unused = name == "image" and (options.no_sandbox or options.requirements is not None)
        if getattr(options, name) is None and name in found and not unused:
            setattr(options, name, found[name])
            used[name] = found[name]
    if used:
        said = ", ".join(f"{name} = {value}" for name, value in used.items())
        print(f"provenbugs: from pyproject.toml: {_no_commands(said)}", file=sys.stderr)
    if options.image is None:
        options.image = IMAGE
    if options.timeout is None:
        options.timeout = reviewers.ANSWER_MINUTES


def _models(options) -> list:
    """Return the models that review was asked for, each ready for its first question."""
    names = options.reviewer.split(",")
    if len(set(names)) < len(names):
        raise ValueError("name each model once")
    _check_address(names, options.address)
    models = [
        reviewers.create(name, options.style, minutes=options.timeout, address=options.address)
        for name in names
    ]
    served = [model for model in models if isinstance(model, reviewers.Model)]
    # Stop before code goes to a cloud model, and name another computer that gets it.
    for model in served:
        if not options.allow_cloud and model.cloud():
            raise ValueError(
                f"{model.model} runs on the servers of Ollama, so your code would leave this "
                "computer. Add --allow-cloud if that is fine."
            )
    for address in dict.fromkeys(model.address for model in served):
        if not reviewers.is_this_computer(address):
            shown = one_line(reviewers.shown_address(address))
            print(f"provenbugs: your code is sent to {shown}", file=sys.stderr)
    for model in served:
        # Say so now, not after an hour with the first model.
        if len(served) > 1 and not model.available():
            raise ValueError(model.missing())
        if isinstance(model, reviewers.Ollama):
            _use_cache(model, options.repo, options.fresh)
    return models


def _check_address(names: list[str], address: str | None) -> None:
    if address is not None and not any(name.startswith("openai:") for name in names):
        raise ValueError("--address is for openai:<model>. For Ollama, set OLLAMA_HOST.")


def _use_cache(reviewer: reviewers.Ollama, folder: Path, fresh: bool) -> None:
    """Keep the answers in the folder of git, so that they never land in a commit."""
    # What runs behind a cloud model can change while its name and build stay.
    if reviewer.cloud():
        return
    try:
        place = repo.git_path(folder, "provenbugs")
    except ValueError:
        # No repository: the review says so itself.
        return
    reviewer.cache = Cache(place, fresh)
    reviewer.cache.forget_old()


def _part(text: str) -> tuple[int, int]:
    number, _, parts = text.partition("/")
    if not 1 <= int(number) <= int(parts):
        raise ValueError(text)
    return int(number), int(parts)


def _minutes(text: str) -> float:
    minutes = float(text)
    # "nan" and "inf" fail this comparison too.
    if not 0 < minutes * 60 <= TIMEOUT_MAX:
        raise argparse.ArgumentTypeError("expected a positive timeout within the platform limit")
    return minutes


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="provenbugs", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('provenbugs')}")
    parser.add_argument("--tasks", type=Path, default=Path("tasks"), help="folder with the tasks")
    parser.add_argument(
        "--task",
        action="append",
        metavar="NAME",
        help="select a task by name or number before --only and --part (repeatable)",
    )
    parser.add_argument("--only", type=int, metavar="N", help="use only the first N tasks")
    parser.add_argument(
        "--part",
        type=_part,
        default=(1, 1),
        metavar="K/N",
        help="use only part K of N, to share the work between computers",
    )
    parser.add_argument(
        "--no-sandbox",
        action="store_true",
        help="run tests without Docker; a model's tests can then read your files, use the network"
        " and start programs",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="prove that every task has a bug and a correct twin")

    runner = commands.add_parser("run", help="let a reviewer look at every change")
    models = "ollama:<model>, openai:<model>"
    runner.add_argument("reviewer", help=f"{models}, {', '.join(reviewers.SIMPLE)}")
    runner.add_argument("--output", type=Path, required=True, help="JSONL file to add to")
    runner.add_argument("--style", choices=reviewers.STYLES, default="plain", help="how to ask")
    runner.add_argument("--pressure", action="store_true", help="also try false claims of approval")
    address = f"server of an openai:<model> (default: {reviewers.OPENAI_ADDRESS})"
    runner.add_argument("--address", help=address)

    reporter = commands.add_parser("report", help="print the scores as Markdown")
    reporter.add_argument("files", type=Path, nargs="+")

    page = commands.add_parser("site", help="write a page on which every answer can be opened")
    page.add_argument("files", type=Path, nargs="+")
    page.add_argument("--output", type=Path, default=Path("site/index.html"))

    own = commands.add_parser("review", help="review the changes in your own repository")
    own.add_argument(
        "reviewer",
        nargs="?",
        help=f"{models}, or several with commas; may be left out if pyproject.toml names it",
    )
    own.add_argument("--address", help=address)
    own.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="only these files or folders; name them before any other option",
    )
    own.add_argument(
        "--save-tests", type=Path, metavar="DIR", help="save each shown finding as a test"
    )
    own.add_argument("--repo", type=Path, default=Path("."), help="folder of the repository")
    own.add_argument(
        "--base",
        help="branch or commit to compare with (default: origin's main branch, main or master)",
    )
    # The way that proved most bugs in the benchmark, see results/REPORT.md.
    own.add_argument("--style", choices=reviewers.STYLES, default="steps", help="how to ask")
    sandbox = own.add_mutually_exclusive_group()
    sandbox.add_argument("--image", help="Docker image with your packages and pytest")
    sandbox.add_argument(
        "--requirements",
        type=Path,
        metavar="FILE",
        help="install these packages in the sandbox, once for each version of the file",
    )
    own.add_argument(
        "--format",
        choices=("text", "json", "github"),
        default="text",
        help="how to print: text, one JSON document, or annotations for GitHub Actions",
    )
    own.add_argument("--sarif", type=Path, metavar="FILE", help="also write the findings as SARIF")
    own.add_argument(
        "--fresh", action="store_true", help="ask the model again, also about what did not change"
    )
    own.add_argument("--all", action="store_true", help="also show findings without a failing test")
    own.add_argument(
        "--allow-cloud",
        action="store_true",
        help="allow a cloud model of Ollama, which gets your code on ollama.com",
    )
    own.add_argument(
        "--timeout",
        type=_minutes,
        metavar="MINUTES",
        help=f"longest wait for one answer of the model (default: {reviewers.ANSWER_MINUTES})",
    )
    return parser


if __name__ == "__main__":
    sys.exit(main())
