"""Runs inside the sandbox: runs one test on some files and says what happened.

It gets everything through standard input, so the sandbox needs no access to any folder outside.
The test runs in a second process. Whatever it does there, this first process still answers.
"""

import ast
import base64
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CHILD = '''
import json, sys
import pytest

code, test, result, *paths = sys.argv[1:]
sys.path[:0] = paths


class Watch:
    """Remember the first thing that went wrong, also while the test file is being loaded."""

    outcome, detail, ran = "pass", "", 0

    def pytest_runtest_call(self, item):
        self.ran += 1

    def pytest_exception_interact(self, node, call, report):
        if self.outcome != "pass":
            return
        error = call.excinfo
        self.detail = error.exconly(tryshort=True)
        if "\\nE   " in self.detail:
            # pytest wraps an import error in a whole report. Its last line says what is missing.
            self.detail = self.detail.rpartition("\\nE   ")[2]
        # An error that starts in the code may be the bug. One that starts in the test only says
        # that the test is broken.
        in_code = any(str(entry.path).startswith(code) for entry in error.traceback)
        if error.errisinstance(AssertionError) or error.errisinstance(pytest.fail.Exception):
            self.outcome = "assert"
        else:
            self.outcome = "crash" if in_code else "invalid"


watch = Watch()
options = ["-q", "-p", "no:cacheprovider", "--noconftest", "--import-mode=importlib"]
end = pytest.main([*options, "-c", test + ".ini", "--rootdir", code, test], plugins=[watch])
if watch.outcome == "pass" and end not in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
    watch.outcome, watch.detail = "invalid", "The test ended early."
with open(result, "w", encoding="utf-8", errors="replace") as file:
    json.dump([watch.outcome, watch.detail[:500], watch.ran], file)
'''


def checks_nothing(test):
    """Return what is wrong with a test that could never fail, or that is not Python."""
    try:
        nodes = list(ast.walk(ast.parse(test)))
    except (SyntaxError, ValueError) as error:
        return f"{type(error).__name__}: {error}"
    # Besides `assert` there are pytest.raises, pytest.fail and self.assertEqual.
    names = {n.attr if isinstance(n, ast.Attribute) else getattr(n, "id", "") for n in nodes}
    checks = any(name in ("raises", "fail") or name.startswith("assert") for name in names)
    if checks or any(isinstance(n, ast.Assert | ast.Raise) for n in nodes):
        return ""
    return "The test checks nothing."


def run(job, folder):
    code, test, result = (str(Path(folder, name)) for name in ("code", "test_proof.py", "result"))
    for name, data in job["files"].items():
        path = Path(code, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(data))
    problem = checks_nothing(job["test"])
    if problem:
        return "invalid", problem
    Path(test).write_text(job["test"], encoding="utf-8", errors="replace")
    Path(test + ".ini").touch()
    paths = [str(Path(code, path)) for path in job["paths"]]
    try:
        subprocess.run(  # noqa: S603
            [sys.executable, "-B", "-I", "-c", CHILD, code, test, result, *paths],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=job["seconds"],
            cwd=code,
        )
    except subprocess.TimeoutExpired:
        return "timeout", f"The test did not end within {job['seconds']} seconds."
    try:
        with open(result, encoding="utf-8") as file:
            outcome, detail, ran = json.load(file)
    except (OSError, ValueError):
        return "invalid", "The test stopped without a result."
    # A file without test functions is fine as long as its own lines check something.
    if outcome == "pass" and not ran and "def test" in job["test"]:
        return "invalid", "No test function ran."
    return str(outcome), str(detail)


def main():
    if not importlib.util.find_spec("pytest"):
        return {"error": "pytest is not installed where the tests run"}
    job = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        return {"result": run(job, os.path.realpath(folder))}


print(json.dumps(main()))
