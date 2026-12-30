"""The number of the weakness that each security pair has."""

import shutil

import pytest
from helpers import TASKS

from provenbugs.report import WEAKNESSES, _weaknesses
from provenbugs.runs import stamp
from provenbugs.tasks import load

SOURCE = next(t for t in TASKS if t.category == "security")


def test_every_security_pair_has_a_known_weakness():
    security = [t for t in TASKS if t.category == "security"]
    assert len(security) == 8
    assert all(t.cwe in WEAKNESSES for t in security)
    assert not any(t.cwe for t in TASKS if t.category != "security")


def copy_with(tmp_path, change):
    folder = tmp_path / "tasks" / SOURCE.id
    shutil.copytree(f"tasks/{SOURCE.id}", folder)
    facts = folder / "task.toml"
    facts.write_text(change(facts.read_text(encoding="utf-8")), encoding="utf-8")
    return tmp_path / "tasks"


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        (f"cwe = {SOURCE.cwe}\n", "", "missing cwe"),
        (f"cwe = {SOURCE.cwe}", 'cwe = "89"', "cwe must be a positive whole number"),
        (f"cwe = {SOURCE.cwe}", "cwe = 0", "cwe must be a positive whole number"),
        (f"cwe = {SOURCE.cwe}", "cwe = true", "cwe must be a positive whole number"),
        ('category = "security"', 'category = "logic"', "cwe is only for security pairs"),
    ],
)
def test_a_wrong_number_is_refused(tmp_path, old, new, said):
    folder = copy_with(tmp_path, lambda text: text.replace(old, new))
    with pytest.raises(ValueError, match=said):
        load(folder)


def test_the_number_is_not_part_of_the_question(tmp_path):
    folder = copy_with(tmp_path, lambda text: text.replace(f"cwe = {SOURCE.cwe}", "cwe = 1"))
    (changed,) = load(folder)
    assert stamp(changed, "bad", False, "plain") == stamp(SOURCE, "bad", False, "plain")


def test_no_table_without_security_pairs():
    assert _weaknesses([t for t in TASKS if not t.cwe], {}, {}, []) == ""
