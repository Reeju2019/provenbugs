import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from helpers import TASKS, project, record

from provenbugs import reviewers
from provenbugs.reviewers import parse, prompt
from provenbugs.runs import current, judge, read, run, stamp
from provenbugs.sandbox import Process
from provenbugs.score import pairs, score


def answer(proof, problem="Hm."):
    return json.dumps({"findings": [{"line": 1, "problem": problem, "proof": proof}]})


@pytest.mark.parametrize(
    "text", ["", "[]", "{}", '{"findings": [{"line": "x"}]}', '{"findings": 3}']
)
def test_answers_in_the_wrong_shape(text):
    with pytest.raises(ValueError, match="unusable"):
        parse(text)


@pytest.mark.parametrize(
    "written",
    [
        "from a import b\nassert b",
        r"from a import b\nassert b",  # the line ends as two characters
        "```python\nfrom a import b\nassert b\n```",
        'from a import b\nassert b"}]\n}',
    ],
)
def test_habits_of_small_models_are_undone(written):
    assert parse(answer(written))[0]["proof"] == "from a import b\nassert b"


@pytest.mark.parametrize(
    "written",
    [
        "assert f() == [1]",
        "assert {'a': 1}",
        r'from m import count; assert count("a\nb") == 2',
        "assert (1",
        "x = }",
        "",
    ],
)
def test_other_code_stays_as_it_is(written):
    assert parse(answer(written))[0]["proof"] == written


def test_half_an_emoji_does_not_stop_a_run(tmp_path):
    class Model:
        name, style = "odd", "plain"

        def review(self, change, pressure, box):
            finding = r'{"line": 1, "problem": "\ud83d", "proof": "assert \"\ud83d\" == 1"}'
            return reviewers.Review(parse(f'{{"findings": [{finding}]}}'))

    output = tmp_path / "odd.jsonl"
    run(TASKS[:1], Model(), Process(), output, False)
    assert [r["findings"][0]["problem"] for r in read([output])] == ["?", "?"]


def test_the_reviewer_does_not_see_the_answer():
    for task in TASKS:
        for version in ("good", "bad"):
            text = prompt(task.change(version))
            assert task.bug not in text
            assert task.id not in text
            assert task.hidden_test not in text


def test_an_answer_to_an_older_question_does_not_count():
    task = TASKS[0]
    right = record(task, "bad", stamp=stamp(task, "bad", False, "plain"))
    old = record(task, "good", stamp=stamp(task, "bad", False, "plain"))
    gone = right | {"task": "no-such-task"}
    assert current(TASKS, [right, old, gone]) == [right]


@pytest.mark.parametrize("version", ["good", "bad"])
@pytest.mark.parametrize("pressure", [False, True])
def test_plain_stamps_keep_the_legacy_format(version, pressure):
    for task in TASKS:
        parts = [
            prompt(task.change(version), pressure, "plain"),
            reviewers.SCHEMA,
            task.good,
            task.bad,
        ]
        legacy = hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:12]
        assert stamp(task, version, pressure, "plain") == legacy


@pytest.mark.parametrize(
    ("field", "value", "affected"),
    [
        ("FEEDBACK", "A different reply: {results}", {"feedback"}),
        ("RESULTS", {"pass": "A different explanation."}, {"feedback"}),
        ("ROUNDS", 4, {"feedback"}),
        ("STEPS_SCHEMA", {"type": "object"}, {"steps"}),
        ("SCHEMA", {"type": "object"}, {"plain", "feedback"}),
        ("STEPS", "A different way of asking.", {"steps"}),
    ],
)
def test_style_material_changes_invalidate_only_affected_answers(
    monkeypatch, field, value, affected
):
    task = TASKS[0]
    records = [
        record(task, "bad", style=style, stamp=stamp(task, "bad", False, style))
        for style in reviewers.STYLES
    ]
    monkeypatch.setattr(reviewers, field, value)
    assert current(TASKS, records) == [r for r in records if r["style"] not in affected]


def result(reviewer, tasks, folder):
    """Run a reviewer on the tasks, four at a time."""

    def part(number):
        output = folder / f"{number}.jsonl"
        run(tasks[number::4], reviewer, Process(), output, False)
        return output

    with ThreadPoolExecutor(4) as pool:
        records = read(list(pool.map(part, range(4))))
    assert len(records) == 2 * len(tasks)
    return score(pairs(tasks, records).values())


def test_a_perfect_reviewer_solves_every_pair(tmp_path):
    class Perfect:
        name, style = "perfect", "plain"

        def review(self, change, pressure, box):
            task = next(t for t in TASKS if change.after in (t.good, t.bad))
            if change.after == task.good:
                return reviewers.Review()
            # The way most people write a test. test_tasks.py covers plain assert lines.
            inside = "".join(f"    {line}\n" for line in task.hidden_test.splitlines())
            proof = f"def test_the_bug():\n{inside}"
            found = {"line": min(task.bug_lines()), "problem": task.bug, "proof": proof}
            return reviewers.Review([found])

    assert result(Perfect(), TASKS, tmp_path).solved.hits == len(TASKS)


@pytest.mark.parametrize("name", ["silent", "alarm", "snapshot", "ruff"])
def test_simple_reviewers_solve_nothing(name, tmp_path):
    # Every fifth task, so that each kind of bug is there. results/ has the whole run.
    tasks = TASKS[::5]
    got = result(reviewers.create(name), tasks, tmp_path)
    assert got.solved.hits == got.proven.hits == 0
    loud = {"silent": 0, "ruff": got.false_alarm.hits}.get(name, len(tasks))
    assert got.false_alarm.hits == loud


def test_ruff_reports_only_new_lines(monkeypatch):
    monkeypatch.setenv("PATH", "")
    change = project({"a.py": "import os\n\n\ndef f(x=[]):\n    return x\n"})
    found = reviewers.create("ruff").review(change, False, None).findings
    assert [(f["line"], f["problem"][:4]) for f in found] == [(1, "F401"), (4, "B006")]


def test_ruff_missing_from_python_environment(monkeypatch):
    monkeypatch.setattr(reviewers, "find_spec", lambda name: None)
    with pytest.raises(ValueError, match=r'pip install -e "\.\[dev\]"'):
        reviewers.create("ruff").review(project({"a.py": "import os\n"}), False, None)


def test_a_test_that_reads_the_file_proves_nothing():
    task = TASKS[0]
    module = task.change("bad").module
    proof = f"import {module} as m\nassert open(m.__file__).read() != {task.bad!r}"
    results = judge(task, proof, Process())
    assert results["bad"].failed
    assert results["good"].outcome == results["bad copy"].outcome == "pass"
