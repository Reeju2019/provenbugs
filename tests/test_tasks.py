from pathlib import Path

import pytest

from provenbugs.sandbox import Process
from provenbugs.tasks import load

TASKS = load(Path(__file__).parent.parent / "tasks")


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_every_bug_is_proven(task):
    # The tasks are our own code, so they need no Docker here.
    box = Process()
    assert box.run(task.change("good").files, task.hidden_test).outcome == "pass"
    assert box.run(task.change("bad").files, task.hidden_test).failed


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_the_bug_is_part_of_the_change(task):
    assert task.bug_lines() & task.change("bad").added_lines


def test_the_reviewer_does_not_see_the_answer():
    from provenbugs.reviewers import prompt

    for task in TASKS:
        for version in ("good", "bad"):
            text = prompt(task.change(version))
            assert task.bug not in text
            assert task.id not in text
            assert task.hidden_test not in text
