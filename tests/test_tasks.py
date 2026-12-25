from pathlib import Path

import pytest

from provenbugs.sandbox import FAILED, Process
from provenbugs.tasks import load

TASKS = load(Path(__file__).parent.parent / "tasks")


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_every_bug_is_proven(task):
    # The tasks are our own code, so they need no Docker here.
    box = Process()
    assert box.run(task.file, task.good, task.hidden_test) == "pass"
    assert box.run(task.file, task.bad, task.hidden_test) in FAILED


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_the_bug_is_part_of_the_change(task):
    assert task.bug_lines() & task.added_lines("bad")


def test_the_reviewer_does_not_see_the_answer():
    from provenbugs.reviewers import prompt

    for task in TASKS:
        for version in ("good", "bad"):
            text = prompt(task, version)
            assert task.bug not in text
            assert task.id not in text
            assert task.hidden_test not in text
