"""Only the review check repeats tests; a model and a real sandbox are not needed."""

import json
from pathlib import Path

import pytest

from provenbugs import cli, output, reviewers
from provenbugs.sandbox import Result
from provenbugs.tasks import Change

CODE = b"x = 1\n"
PROOF = "from a import x\nassert x == 2"
FINDING = {"line": 1, "problem": "Wrong value.", "proof": PROOF}


class FakeBox:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.calls = 0

    def run(self, change, test):
        if test != PROOF:
            assert test == "import a\nassert True"
            return Result("pass")
        self.calls += 1
        return next(self.outcomes)


class Reviewer:
    def review(self, change, pressure, box):
        return reviewers.Review([FINDING])


@pytest.fixture
def change():
    return Change("Test", "", "a.py", "", CODE.decode(), {"a.py": CODE})


@pytest.mark.parametrize(
    ("outcomes", "expected", "calls", "detail"),
    [
        (["pass", "assert"], "inconsistent", 2, "pass: 1, assert: 1"),
        (["assert", "assert", "pass"], "inconsistent", 3, "assert: 2, pass: 1"),
        (["assert", "crash"], "inconsistent", 2, "assert: 1, crash: 1"),
        (["pass", "pass", "pass"], "pass", 3, ""),
        (["assert", "assert", "assert"], "assert", 3, ""),
        (["timeout"], "timeout", 1, ""),
        (["pass", "timeout"], "inconsistent", 2, "pass: 1, timeout: 1"),
        (["invalid"], "invalid", 1, ""),
        (["pass", "invalid"], "invalid", 2, ""),
    ],
)
def test_review_checks_twice_then_third_if_equal(change, outcomes, expected, calls, detail):
    box = FakeBox([Result(outcome) for outcome in outcomes])
    result = cli._review_test(change, PROOF, box)
    assert (result.outcome, result.detail, box.calls) == (expected, detail, calls)


def test_sandbox_limit_is_not_a_disagreement(change):
    blocked = Result("crash", "missing input")
    blocked.limit = "file not in sandbox"
    box = FakeBox([Result("pass"), blocked])
    assert cli._review_test(change, PROOF, box) is blocked
    assert box.calls == 2


@pytest.mark.parametrize("form", ["text", "json", "github"])
def test_pass_then_failure_is_shown_not_proven(change, monkeypatch, capsys, form):
    monkeypatch.setattr(cli.repo, "changes", lambda *_: ([change], [], ""))
    box = FakeBox([Result("pass"), Result("assert")])
    assert cli.review(Path("."), "main", [Reviewer()], box, False, form=form) == 1
    text = capsys.readouterr().out
    assert box.calls == 2
    assert "pass: 1, assert: 1" in text
    if form == "json":
        findings = json.loads(text)["findings"]
        assert findings[0]["outcome"] == "inconsistent"
        assert not output.proves(findings[0])
        report = output.Report(findings=findings)
        result = json.loads(output.sarif(report, "1"))["runs"][0]["results"][0]
        assert result["ruleId"] == "inconsistent-test"
        assert result["level"] == "note"
    else:
        assert "Its test is inconsistent" in text
        if form == "github":
            assert text.startswith("::notice ")


def test_invalid_test_after_pass_remains_hidden(change, monkeypatch, capsys):
    monkeypatch.setattr(cli.repo, "changes", lambda *_: ([change], [], ""))
    box = FakeBox([Result("pass"), Result("invalid")])
    assert cli.review(Path("."), "main", [Reviewer()], box, False, form="json") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["findings"] == []
    assert box.calls == 2
