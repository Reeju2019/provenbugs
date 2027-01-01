import json

import pytest
from test_repo import START, folder, git, review, write  # noqa: F401

from provenbugs import cli, output, reviewers

# A file name and text that would be commands if anything took them as such.
NASTY = "50% [sure](https://example.org)\n::error::no\x1b[2J ##[group]x \u2603"


def finding(**more):
    return {
        "file": "src/a b,c:d.py",
        "line": 3,
        "problem": NASTY,
        "proof": "from a import f\nassert f()",
        "outcome": "assert",
        "detail": "assert 0",
        "failed_before": False,
        "sandbox_limit": "",
        "sandbox_hint": "",
    } | more


@pytest.mark.usefixtures("review")
def test_review_as_json(folder, capsys):  # noqa: F811
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(folder), "--format", "json"]
    found = folder / "found"
    assert cli.main([*command, "--save-tests", str(found)]) == 2
    captured = capsys.readouterr()
    # Only the JSON goes to standard output, and the progress stays where it was.
    assert "Reviewing 1 of 1" in captured.err
    result = json.loads(captured.out)
    assert result["findings"][0].pop("detail").startswith("assert 2 == 2.5")
    assert result == {
        "findings": [
            {
                "file": "src/maths/half.py",
                "line": 2,
                "problem": "Loses the rest.",
                "proof": START + "2.5",
                "outcome": "assert",
                "failed_before": False,
                "sandbox_limit": "",
                "sandbox_hint": "",
            }
        ],
        "reviewed": 1,
        "hidden": 1,
        "hidden_for_sandbox": 0,
        "unchanged": [],
        "only_moved": [],
        "not_reviewed": [{"file": "long.py", "reason": "too long for the model"}],
    }
    assert len(list(found.iterdir())) == 1


def test_json_when_nothing_changed(folder, capsys):  # noqa: F811
    command = ["--no-sandbox", "review", "silent", "--repo", str(folder), "--base", "topic"]
    assert cli.main([*command, "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["findings"] == []


@pytest.mark.parametrize("form", ["text", "json", "github"])
def test_review_writes_sarif(folder, review, tmp_path, form):  # noqa: F811
    path = tmp_path / "out" / "findings.sarif"
    assert review("--sarif", str(path), "--format", form) == 2
    document = json.loads(path.read_text(encoding="utf-8"))
    (run,) = document["runs"]
    (result,) = run["results"]
    assert document["version"] == "2.1.0"
    assert result["ruleId"] in {rule["id"] for rule in run["tool"]["driver"]["rules"]}
    assert result["level"] == "warning"
    place = result["locations"][0]["physicalLocation"]
    assert place["artifactLocation"]["uri"] == "src/maths/half.py"
    assert place["region"]["startLine"] == 2
    assert "Its test fails (assert 2 == 2.5):" in result["message"]["text"]


def test_sarif_escapes_text_and_paths():
    report = output.Report(
        findings=[
            finding(),
            finding(line=None, failed_before=True),
            finding(sandbox_limit="no network"),
            finding(outcome="pass"),
            finding(outcome="import", proof="import a\n", problem="Broke [it]."),
        ]
    )
    results = json.loads(output.sarif(report, "1"))["runs"][0]["results"]
    assert [result["level"] for result in results] == [
        "warning",
        "note",
        "note",
        "note",
        "warning",
    ]
    assert [result["ruleId"] for result in results][3:] == ["not-proven", "breaks-import"]
    assert "50% \\[sure\\](https://example.org)" in results[0]["message"]["text"]
    location = results[0]["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "src/a%20b%2Cc%3Ad.py"
    assert results[1]["locations"][0]["physicalLocation"]["region"]["startLine"] == 1
    assert "Its test" not in results[4]["message"]["text"]


def test_annotations_cannot_give_commands():
    findings = [finding(), finding(failed_before=True, line=None)]
    report = output.Report(findings=findings, reviewed=1)
    report.leave_out("x.py", "::error::bad\nreply")
    lines = [output.annotation(found, cli.one_line) for found in findings]
    lines += output.closing(report, cli.one_line)
    assert len(lines) == 4
    assert lines[0].startswith("::warning file=src/a b%2Cc%3Ad.py,line=3,title=provenbugs::50%25 ")
    assert lines[1].startswith("::notice file=src/a b%2Cc%3Ad.py,title=provenbugs::")
    assert lines[2].startswith("::notice file=x.py,title=provenbugs::Not reviewed: ::error::bad")
    assert lines[3] == "Files reviewed: 1. Findings: 2."
    for line in lines:
        # One line each, and nothing that a terminal would take as a command.
        assert "\n" not in line and "\r" not in line and "\x1b" not in line
    assert "%0A::error::no" in lines[0]


def test_github_actions_takes_no_commands_from_a_model(folder, monkeypatch, capsys):  # noqa: F811
    class Injector:
        def review(self, change, pressure, box):  # noqa: F811
            proof = "#::error::from a model\nassert 0, '##[group]'"
            finding = {"line": 1, "problem": "##[error]from a model", "proof": proof}
            return reviewers.Review([finding])

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Injector())
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert cli.main(["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]) == 2
    lines = capsys.readouterr().out.splitlines()
    token = lines[0].removeprefix("::stop-commands::")
    assert len(token) == 32 and lines[-1] == f"::{token}::"
    assert any("from a model" in line for line in lines[1:-1])


def test_the_text_elsewhere_has_no_commands_around_it(folder, review, capsys):  # noqa: F811
    write(folder, {"src/other.py": "x = 1\n"})
    review()
    assert "::" not in capsys.readouterr().out


def test_annotations_appear_at_once(folder, git, monkeypatch, capsys):  # noqa: F811
    write(folder, {"a.py": "x = 2\n", "b.py": "x = 3\n"})
    git("rm", "-qf", "long.py")
    seen = []

    class Slow:
        def review(self, change, pressure, box):  # noqa: F811
            # What was found before is already printed when the model starts on the next file.
            seen.append(capsys.readouterr().out)
            test = f"import {change.module}\nassert 0"
            return reviewers.Review([{"line": 1, "problem": "Wrong.", "proof": test}])

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Slow())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(folder), "--format", "github"]
    assert cli.main(command) == 1
    assert seen[0] == "" and seen[1].startswith("::warning file=a.py,line=1,")


def test_json_cannot_give_commands_to_github():
    report = output.Report(findings=[finding(problem="##[error]Stop ###[x]")])
    text = output.as_json(report)
    assert "##[" not in text
    assert json.loads(text)["findings"][0]["problem"] == "##[error]Stop ###[x]"
