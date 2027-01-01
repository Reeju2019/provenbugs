"""Long files: the model sees the parts that the change touches."""

from test_repo import git, write  # noqa: F401

from provenbugs import repo, reviewers
from provenbugs.excerpt import numbered, shown_lines
from provenbugs.tasks import Change

CODE = '''"""Prices of the shop.

More words.
"""

import math
from decimal import Decimal

RATE = 3
NAMES = [
    "a",
]


def total(cart):
    """Add up."""
    result = 0
    return result


class Shop:
    currency = "EUR"

    @property
    def name(self):
        return "shop"

    def price(
        self,
        item,
    ):
        count = 1
        return math.ceil(item * count)


if __name__ == "__main__":
    print(total([]))
    print(Shop().name)
'''


def shown(old: str, new: str, code: str = CODE) -> str:
    after = code.replace(old, new)
    assert after != code
    return numbered(after, shown_lines(code, after))


def test_a_method_is_shown_in_full_under_its_class():
    assert shown("count = 1", "count = 2") == "\n".join(
        [
            '  1 """Prices of the shop.',
            "    …",
            "  6 import math",
            "  7 from decimal import Decimal",
            "    …",
            "  9 RATE = 3",
            " 10 NAMES = [",
            ' 11     "a",',
            " 12 ]",
            "    …",
            " 15 def total(cart):",
            "    …",
            " 21 class Shop:",
            ' 22     currency = "EUR"',
            "    …",
            " 24     @property",
            " 25     def name(self):",
            "    …",
            " 28     def price(",
            " 29         self,",
            " 30         item,",
            " 31     ):",
            " 32         count = 1".replace("1", "2"),
            " 33         return math.ceil(item * count)",
            "    …",
            ' 36 if __name__ == "__main__":',
            "    …",
        ]
    )


def test_a_decorated_function_is_shown_with_its_decorator():
    text = shown('return "shop"', 'return "store"')
    assert ' 24     @property\n 25     def name(self):\n 26         return "store"\n' in text
    assert "count = 1" not in text and "result = 0" not in text


def test_a_change_at_the_top_level():
    text = shown("    print(Shop().name)", "    print(Shop().price(2))")
    assert ' 36 if __name__ == "__main__":\n 37     print(total([]))\n' in text
    assert "result = 0" not in text


def test_lines_that_were_only_removed_show_what_they_were_in():
    text = shown("    result = 0\n", "")
    assert " 17     return result" in text and " 15 def total(cart):" in text


def test_a_file_that_python_cannot_read_is_not_shortened():
    assert shown_lines("x = 1\n", "def (\n") == ()


def long_file(body: str) -> str:
    others = "".join(
        f"def other_{n}(value):\n    return value + {n}  # {'x' * 40}\n\n\n" for n in range(300)
    )
    return f"import math\n\n\n{others}def half(n):\n    {body}\n"


def test_a_long_file_is_reviewed_in_part(tmp_path, git):  # noqa: F811
    write(tmp_path, {"long.py": long_file("return n / 2")})
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {"long.py": long_file("return n // 2")})
    (change,), left_out, _ = repo.changes(tmp_path, "main")
    assert left_out == [] and change.shown
    question = reviewers.prompt(change)
    assert len(question) < repo.MAX_LETTERS * 2
    assert "def half(n):\n" in question and "return n // 2" in question
    assert "# xxxx" not in question
    assert "These are the parts of it that matter here" in question
    # The line numbers are those of the whole file.
    assert f"{change.after.count(chr(10))}     return n // 2" in question


def test_a_long_change_is_still_left_out(tmp_path, git):  # noqa: F811
    write(tmp_path, {"long.py": "x = 1\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {"long.py": long_file("return n").replace("value +", "value -")})
    assert repo.changes(tmp_path, "main") == ([], ["long.py: too long for the model"], "")


def test_a_short_file_is_asked_about_as_before():
    change = Change("T", "D", "shop.py", "x = 1\n", "x = 2\ny = 3\n", {})
    question = reviewers.prompt(change)
    assert "The file shop.py after the change, with line numbers:" in question
    assert "  1 x = 2\n  2 y = 3\n```" in question
