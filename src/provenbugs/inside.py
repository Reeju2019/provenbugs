"""Runs inside the sandbox: runs one test on some files and says what happened.

It gets everything through standard input, so the sandbox needs no access to any folder outside.
"""

import ast
import contextlib
import io
import json
import sys
import tempfile
import traceback
from pathlib import Path


class ShowValues(ast.NodeTransformer):
    """Make `assert a == b` say what a and b were, so that a failure can be understood."""

    def visit_Assert(self, node):
        test = node.test
        if not isinstance(test, ast.Compare) or len(test.ops) != 1:
            return node
        source = ast.unparse(test)
        shown = ast.parse(
            f"{source + ': left side was '!r} + repr(_left)[:200]"
            " + ', right side was ' + repr(_right)[:200]",
            mode="eval",
        ).body
        left, right = (ast.Name(name, ast.Load()) for name in ("_left", "_right"))
        parts = [
            ast.Assign([ast.Name("_left", ast.Store())], test.left),
            ast.Assign([ast.Name("_right", ast.Store())], test.comparators[0]),
            ast.Assert(ast.Compare(left, test.ops, [right]), shown),
        ]
        return [ast.copy_location(part, node) for part in parts]


def outcome(folder, test):
    """Return what happened and, if the test did not pass, why."""
    try:
        tree = ast.fix_missing_locations(ShowValues().visit(ast.parse(test, "<test>")))
        exec(compile(tree, "<test>", "exec"), {"__name__": "__main__"})  # noqa: S102
    except AssertionError as error:
        return "assert", str(error) or _failed_line(test, error)
    except Exception as error:
        # An error that starts in the code may be the bug. One that starts in the test only
        # says that the test is broken.
        frames = traceback.extract_tb(error.__traceback__)
        inside = any(frame.filename.startswith(folder) for frame in frames)
        return "crash" if inside else "invalid", f"{type(error).__name__}: {error}"
    except BaseException as error:
        return "invalid", type(error).__name__
    return "pass", ""


def _failed_line(test, error):
    lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == "<test>"]
    return test.splitlines()[lines[-1] - 1].strip() if lines else ""


job = json.load(sys.stdin)
sys.dont_write_bytecode = True
with tempfile.TemporaryDirectory() as folder:
    for name, text in job["files"].items():
        path = Path(folder, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sys.path[:0] = [folder, str(Path(folder, "src"))]
    with contextlib.redirect_stdout(io.StringIO()):
        result, detail = outcome(folder, job["test"])
print(job["mark"] + json.dumps([result, detail[:500]]))
