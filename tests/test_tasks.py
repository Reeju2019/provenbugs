import pytest
from helpers import TASKS

from provenbugs.sandbox import Process
from provenbugs.tasks import Change


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_every_bug_is_proven(task):
    # The tasks are our own code, so they need no Docker here.
    box = Process()
    assert box.run(task.change("good"), task.hidden_test).outcome == "pass"
    assert box.run(task.change("bad"), task.hidden_test).failed
    assert task.bug_lines() & task.change("bad").added_lines


def test_every_kind_has_as_many_tasks():
    kinds = [task.category for task in TASKS]
    assert len({kinds.count(kind) for kind in kinds}) == 1


def test_a_form_feed_is_not_the_end_of_a_line():
    change = Change("", "", "a.py", "a = 1\n", "a = 1\n\x0c\nb = 2\n", {})
    assert change.added_lines == {2, 3}
