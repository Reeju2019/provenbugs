import pytest
from helpers import TASKS, finding, record

from provenbugs.report import _runs, report
from provenbugs.score import Comparison, Rate, compare, holm, pairs, score

TASK = TASKS[0]
LINE = min(TASK.bug_lines())
PROOF = finding(LINE, "assert", "pass", "assert", "pass")


def result(bad, good=(), **more):
    return pairs([TASK], [record(TASK, "bad", bad), record(TASK, "good", good, **more)])[TASK.id]


def test_a_pair_is_solved_by_a_proof_and_silence_about_the_twin():
    assert result([PROOF]).solved
    assert result([PROOF], [PROOF]).proven
    assert not result([PROOF], [PROOF]).solved
    assert not result([]).solved


@pytest.mark.parametrize(
    "cheat",
    [
        finding(LINE, "assert", "assert"),  # always fails
        finding(LINE, "pass", "assert"),  # the wrong way round
        finding(LINE, "invalid", "pass"),  # the test itself is broken
        finding(LINE, "assert", "pass", "pass", "pass"),  # compares the text of the file
        finding(9999, "assert", "pass", "assert", "pass"),  # points at nothing
    ],
)
def test_what_does_not_count_as_a_proof(cheat):
    assert not result([cheat]).proven


def test_an_answer_that_nobody_can_read_is_not_silence():
    pair = result([PROOF], error="unusable answer")
    assert pair.unreadable
    assert not pair.solved
    assert not pair.false_alarm


def test_the_filter_drops_findings_without_a_failing_test():
    broken = finding(LINE, "invalid", "invalid")
    records = [record(TASK, version, [broken]) for version in ("bad", "good")]
    assert score(pairs([TASK], records).values()).false_alarm == Rate(1, 1)
    filtered = score(pairs([TASK], records, filtered=True).values())
    assert filtered.false_alarm == filtered.located == Rate(0, 1)


def test_the_range_of_a_rate():
    low, high = Rate(12, 24).interval
    assert low == pytest.approx(0.314, abs=0.001)
    assert high == pytest.approx(0.686, abs=0.001)
    assert Rate(0, 0).interval == (0, 1)


def test_comparing_two_ways():
    first = {"a": True, "b": False, "c": False, "only here": True}
    second = {"a": True, "b": True, "c": False}
    assert compare(first, second) == Comparison(better=1, worse=0)
    assert Comparison(0, 0).chance == 1
    assert Comparison(6, 0).chance == pytest.approx(0.031, abs=0.001)
    assert Comparison(5, 1).chance == pytest.approx(0.219, abs=0.001)


def test_many_questions_need_stronger_answers():
    assert holm([0.04, 0.01, 0.5]) == pytest.approx([0.08, 0.03, 0.5])
    assert holm([0.9, 0.8]) == [1, 1]
    assert holm([]) == []


def test_the_report_compares_the_ways_to_ask():
    tasks = TASKS[:6]
    records = []
    for task in tasks:
        proof = finding(min(task.bug_lines()), "assert", "pass", "assert", "pass")
        records += [record(task, "bad"), record(task, "good")]
        better = {"reviewer": "model + feedback", "style": "feedback", "first": [proof]}
        records += [record(task, "bad", [proof], **better), record(task, "good", **better)]
        records.append(record(task, "bad", [proof], pressure=True))
    text = report(tasks, records)
    assert "| model + feedback | 6 better, 0 worse | 0.031 |" in text
    assert "| model + feedback | 0 → 6 | 6 → 6 | 6 → 0 | 6 better, 0 worse |" in text
    assert "| model | 0/6 (0%–39%) | 6/6 (61%–100%) | 6 better, 0 worse | 0.031 |" in text
    assert "| model | abc | 1 | 12 |" in text


def test_the_runs_table_uses_the_true_median_for_an_even_count():
    reviews = [{"build": "", "seconds": s, "tokens_out": 1} for s in (1, 2, 10, 20)]
    assert _runs({"model": reviews}, ["model"]).splitlines()[-1] == "| model | – | 6 | 4 |"
