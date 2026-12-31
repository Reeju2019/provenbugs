"""Pick the parts of a long file that a model must see to review a change to it."""

import ast
from difflib import SequenceMatcher

# An assignment at the top or in a class that is longer than this is shown only by its first line.
LONG = 10


def shown_lines(before: str, after: str) -> tuple[int, ...]:
    """Return the numbers of the lines of `after` to show, or () if Python cannot read it.

    These are the imports and short constants, every function that the change touches, in full
    and under its class, and only the first lines of everything else.
    """
    try:
        tree = ast.parse(after)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return ()
    touched = _touched(before, after)
    shown = set(touched)

    def look(body: list[ast.stmt]) -> None:
        for node in body:
            decorators = getattr(node, "decorator_list", [])
            start = min([node.lineno, *(d.lineno for d in decorators)])
            whole = range(start, node.end_lineno + 1)
            changed = not touched.isdisjoint(whole)
            if isinstance(node, ast.ClassDef):
                shown.update(_first_lines(node, start))
                look(node.body)
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                shown.update(whole if changed else _first_lines(node, start))
            elif (
                changed
                or isinstance(node, ast.Import | ast.ImportFrom)
                or (isinstance(node, ast.Assign | ast.AnnAssign) and len(whole) <= LONG)
            ):
                shown.update(whole)
            else:
                shown.add(start)

    try:
        look(tree.body)
    except RecursionError:
        return ()
    count = len(after.removesuffix("\n").split("\n"))
    return tuple(sorted(line for line in shown if 1 <= line <= count))


def numbered(text: str, shown: tuple[int, ...] = ()) -> str:
    """Return the text with line numbers. With `shown`, only those lines, and … for the rest."""
    lines = text.removesuffix("\n").split("\n")
    wanted = shown or range(1, len(lines) + 1)
    found, last = [], 0
    for number in wanted:
        if number > last + 1:
            found.append("    …")
        found.append(f"{number:3} {lines[number - 1]}")
        last = number
    if last < len(lines):
        found.append("    …")
    return "\n".join(found)


def _first_lines(node: ast.stmt, start: int) -> range:
    """Return the decorators and the signature of a function or class."""
    end = max(node.lineno, node.body[0].lineno - 1)
    return range(start, end + 1)


def _touched(before: str, after: str) -> set[int]:
    """Return the lines of `after` that are new, and those around lines that were removed."""
    old, new = (text.removesuffix("\n").split("\n") for text in (before, after))
    touched = set()
    for kind, _, _, start, end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if kind == "delete":
            touched.update((start, start + 1))
        elif kind != "equal":
            touched.update(range(start + 1, end + 1))
    return {line for line in touched if 1 <= line <= len(new)}
