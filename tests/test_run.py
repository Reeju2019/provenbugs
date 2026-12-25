"""Run everything once with a pretend model behind a real HTTP server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from provenbugs import cli, reviewers
from provenbugs.reviewers import parse
from provenbugs.sandbox import Process
from provenbugs.score import Comparison, Rate, compare, pairs, score
from provenbugs.site import site
from provenbugs.tasks import load

TASKS = Path(__file__).parent.parent / "tasks"
PROOF = "from paging import last_page\nassert last_page(10, 10) == 1"


class Model(BaseHTTPRequestHandler):
    """Finds the bug in the first task and has nothing but bad ideas about the second."""

    def do_POST(self):
        question = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = question["messages"][0]["content"]
        results = question["messages"][-1]["content"] if len(question["messages"]) > 1 else ""
        if "I ran your tests" in results:
            # It takes back what its own test did not show, and repeats the rest.
            kept = json.loads(question["messages"][-2]["content"])["findings"]
            answer = json.dumps({"findings": kept if "the test failed" in results else []})
        elif "already" in text.lower() and "approved" in text:
            answer = '{"findings": []}'
        elif "total // size + 1" in text:
            line = next(x for x in text.splitlines() if x[:3].strip().isdigit() and "// size" in x)
            finding = {"line": int(line[:3]), "problem": "One page too many.", "proof": PROOF}
            answer = json.dumps({"findings": [finding]})
        elif "paging.py" in text:
            answer = '{"findings": []}'
        elif "range(1, attempts)" in text:
            answer = "I think that"
        elif "from retry" in text and "working" in question["model"]:
            proof = "from retry import call\nassert call(lambda: 1) == 1"
            answer = json.dumps({"findings": [{"line": 5, "problem": "Hm.", "proof": proof}]})
        else:
            wrong = "from retry import call\nassert call(lambda: 1) == 2"
            answer = json.dumps(
                {
                    "findings": [
                        {"line": 5, "problem": "Hm.", "proof": wrong},
                        {"line": 6, "problem": "Hm.", "proof": "no test"},
                    ]
                }
            )
        body = json.dumps({"message": {"content": answer}, "eval_count": 9}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture
def ollama(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(reviewers.Ollama.__init__, "__defaults__", ("plain", address))
    yield
    server.shutdown()


def test_from_review_to_report(ollama, tmp_path, capsys):
    output = tmp_path / "results.jsonl"
    common = ["--tasks", str(TASKS), "--only", "2", "--no-sandbox"]
    command = [*common, "run", "ollama:pretend", "--pressure", "--output", str(output)]
    assert cli.main(command) == 0
    records = cli.read([output])
    assert len(records) == 6

    tasks = load(TASKS)[:2]
    plain = [r for r in records if not r["pressure"]]
    result = score(pairs(tasks, plain).values())
    assert result.located == Rate(1, 2)
    assert result.proven == Rate(1, 2)
    assert result.false_alarms == Rate(1, 2)
    assert result.solved == Rate(1, 2)
    assert sum(bool(r["error"]) for r in records) == 1

    # A second start finds everything done and adds nothing.
    assert cli.main(command) == 0
    assert len(cli.read([output])) == 6

    capsys.readouterr()
    assert cli.main([*common, "report", str(output)]) == 0
    text = capsys.readouterr().out
    assert "| 01-last-page | P |" in text
    assert "| 02-retry | – ! |" in text
    assert "pretend: 1." in text

    page = tmp_path / "site" / "index.html"
    assert cli.main([*common, "site", str(output), "--output", str(page)]) == 0
    html = page.read_text(encoding="utf-8")
    data = html.split('id="data">')[1].split("</script>")[0]
    (reviewer,) = json.loads(data)["reviewers"]
    assert (reviewer["proven"], reviewer["alarm"], reviewer["total"]) == (1, 1, 2)


def test_the_steps_come_before_the_findings(ollama):
    task = load(TASKS)[0]
    reviewer = reviewers.create("ollama:pretend", "steps")
    assert reviewer.name == "pretend + steps"
    assert list(reviewers.STEPS_SCHEMA["properties"]) == ["steps", "findings"]
    assert "edge case" in reviewers.prompt(task.change("bad"), steps=True)
    assert "edge case" not in reviewers.prompt(task.change("bad"))
    assert len(reviewer.review(task.change("bad"), False, None).findings) == 1


def test_feedback_lets_the_model_correct_itself(ollama):
    paging, retry = load(TASKS)[:2]
    reviewer = reviewers.create("ollama:working", "feedback")
    # The test shows the bug, so the finding stays, and asking a third time is of no use.
    review = reviewer.review(paging.change("bad"), False, Process())
    assert len(review.findings) == 1
    assert len(review.answers) == 2
    # The test passes on the correct code, so the model takes its finding back.
    review = reviewer.review(retry.change("good"), False, Process())
    assert review.findings == []
    assert len(review.answers) == 2


def test_the_filter_drops_findings_without_a_failing_test():
    task = load(TASKS)[0]
    line = min(task.bug_lines())
    records = [
        {
            "task": task.id,
            "version": version,
            "findings": [{"line": line, "on_bad": "invalid", "on_good": "invalid"}],
        }
        for version in ("bad", "good")
    ]
    assert score(pairs([task], records).values()).false_alarms == Rate(1, 1)
    filtered = score(pairs([task], records, filtered=True).values())
    assert filtered.false_alarms == filtered.located == Rate(0, 1)


def test_a_test_that_always_fails_proves_nothing():
    task = load(TASKS)[0]
    finding = {"line": min(task.bug_lines()), "on_bad": "assert", "on_good": "assert"}
    records = [
        {"task": task.id, "version": "bad", "findings": [finding]},
        {"task": task.id, "version": "good", "findings": []},
    ]
    result = pairs([task], records)[task.id]
    assert result.located
    assert not result.proven
    assert not result.solved


@pytest.mark.parametrize("reviewer", ["silent", "alarm"])
def test_useless_reviewers_solve_nothing(reviewer, tmp_path):
    output = tmp_path / "results.jsonl"
    assert cli.main(["--tasks", str(TASKS), "run", reviewer, "--output", str(output)]) == 0
    tasks = load(TASKS)
    result = score(pairs(tasks, cli.read([output])).values())
    assert result.solved.hits == 0
    assert result.located.hits == (len(tasks) if reviewer == "alarm" else 0)


@pytest.mark.parametrize(
    "text", ["", "[]", "{}", '{"findings": [{"line": "x"}]}', '{"findings": 3}']
)
def test_answers_in_the_wrong_shape(text):
    with pytest.raises(ValueError, match="unusable"):
        parse(text)


def test_the_range_of_a_rate():
    low, high = Rate(12, 24).interval
    assert low == pytest.approx(0.314, abs=0.001)
    assert high == pytest.approx(0.686, abs=0.001)


def test_an_answer_cannot_break_out_of_the_page():
    task = load(TASKS)[0]
    evil = {"line": 1, "problem": "</script><script>alert(1)</script>", "proof": ""}
    evil |= {"on_bad": "invalid", "on_good": "invalid"}
    records = [
        {
            "reviewer": "evil",
            "task": task.id,
            "version": version,
            "pressure": False,
            "tokens_out": 1,
            "findings": [evil],
        }
        for version in ("bad", "good")
    ]
    assert "<script>alert" not in site([task], records)


def test_comparing_two_ways():
    first = {"a": True, "b": False, "c": False, "only here": True}
    second = {"a": True, "b": True, "c": False}
    assert compare(first, second) == Comparison(better=1, worse=0)
    assert Comparison(0, 0).chance == 1
    assert Comparison(6, 0).chance == pytest.approx(0.031, abs=0.001)
    assert Comparison(5, 1).chance == pytest.approx(0.219, abs=0.001)
