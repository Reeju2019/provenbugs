from pathlib import Path
from shutil import copytree

import pytest
from helpers import TASKS

from provenbugs.sandbox import Process
from provenbugs.tasks import Change, load


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("category =", "kind =", "missing category.*unknown kind"),
        ('file = "paging.py"', "", "missing file"),
        ("bug =", "hidden_test =", "unknown hidden_test"),
        ('category = "', "category = ", "task.toml"),
        ('"boundary"', '"bounday"', "category.*bounday"),
        ('"change"', '"both"', "needs.*both"),
        ('"paging.py"', "42", "file.*string"),
    ],
)
def test_invalid_task_names_the_pair(tmp_path, old, new, problem):
    source = Path(__file__).parent.parent / "tasks" / "01-last-page"
    pair = copytree(source, tmp_path / "49-mine")
    path = pair / "task.toml"
    path.write_text(path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"^49-mine: .*{problem}"):
        load(tmp_path)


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
