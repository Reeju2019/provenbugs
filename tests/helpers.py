from pathlib import Path

from provenbugs.tasks import Change, Task, load

TASKS = load(Path(__file__).parent.parent / "tasks")


def project(files: dict[str, str], root: str = ".") -> Change:
    """Return a change to the last of these files."""
    name, text = list(files.items())[-1]
    data = {name: text.encode() for name, text in files.items()}
    return Change("Title", "Description", name, "", text, data, root)


def record(task: Task, version: str, findings: list[dict] = (), **more) -> dict:
    """Return a saved review of a model."""
    return {
        "reviewer": "model",
        "style": "plain",
        "task": task.id,
        "version": version,
        "pressure": False,
        "findings": list(findings),
        "first": [],
        "answers": ["{}"],
        "error": "",
        "build": "abc",
        "seconds": 1.0,
        "tokens_out": 1,
    } | more


def finding(line: int, bad: str, good: str, *copies: str) -> dict:
    names = ("bad", "good", "bad copy", "good copy")
    tests = {
        name: [outcome, ""] for name, outcome in zip(names, (bad, good, *copies), strict=False)
    }
    return {"line": line, "problem": "Hm.", "proof": "assert 0", "tests": tests}
