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
import asyncio, inspect, ipaddress, json, os, shutil, socket, subprocess, sys, unittest
import pytest
from importlib.machinery import ModuleSpec
from importlib.util import spec_from_file_location
from pathlib import Path

code, test, result, aliases, sandbox, *paths = sys.argv[1:]
sys.path[:0] = paths
aliases = json.loads(aliases)
sandbox = json.loads(sandbox)


class Lacks:
    """Notice where only this sandbox can be why a test fails, and not the code.

    `limit`: the failure cannot count. `hint`: it may count, but the reader should know.
    The audit events of Python show what really happens, so a test that puts its own function
    in the place of the network, to see what the code does then, is not noticed here.
    """

    limit = hint = program = ""
    local = False

    def __init__(self):
        self.missing = {_same(os.path.join(code, name)): name for name in sandbox["missing"]}
        self.programs = set()

    def note(self, reason):
        if not self.limit:
            self.limit = reason
            # At once, so that it is also known if the test never ends.
            with open(result + ".limit", "w", encoding="utf-8", errors="replace") as file:
                file.write(reason)

    def audit(self, event, args):
        if event == "open" and self.missing and isinstance(args[0], str | bytes):
            name = self.missing.get(_same(os.fsdecode(args[0])))
            if name:
                self.note(f"{name} is not in the sandbox: it is a link, or too large to copy")
        elif event == "subprocess.Popen":
            executable, command = args[0], args[1]
            if executable is None:
                # Windows gets the whole command in one line, which starts with the program.
                line = str(command)
                quoted = line.startswith('"')
                executable = line[1:].partition('"')[0] if quoted else line.partition(" ")[0]
            self.program = str(executable)
            self.programs.add(self.program)
        elif sandbox["network"]:
            return
        elif event in ("socket.getaddrinfo", "socket.gethostbyname"):
            # An address in numbers needs no network to be looked up.
            if args[0] is not None and _address(args[0]) is None and not _here(args[0]):
                self.note("the test needs the network, and the sandbox has none")
        elif event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
            client, to = args[0], args[1]
            if client.family in (socket.AF_INET, socket.AF_INET6) and isinstance(to, tuple):
                if _here(to[0]):
                    self.local = True
                else:
                    self.note("the test needs the network, and the sandbox has none")

    def look(self, error):
        """Find the reason in the error and in all errors that led to it."""
        todo, seen = [error], []
        while todo:
            error = todo.pop()
            if not isinstance(error, BaseException) or error in seen:
                continue
            seen.append(error)
            todo += [error.__cause__, error.__context__, getattr(error, "reason", None)]
            todo += [*error.args, *getattr(error, "exceptions", ())]
            trace = error.__traceback__
            while trace and trace.tb_next:
                trace = trace.tb_next
            environment = type(os.environ).__getitem__.__code__
            if isinstance(error, ConnectionRefusedError) and self.local:
                if not sandbox["network"]:
                    self.note("no server runs at localhost in the sandbox")
            elif isinstance(error, KeyError) and trace and trace.tb_frame.f_code is environment:
                name = os.fsdecode(error.args[0])
                self.hint = f"it does not have your environment variable {name}"
            elif isinstance(error, OSError) and "reading from stdin" in str(error):
                self.hint = "the code asks for input, and nobody can type in a test"
            elif isinstance(error, FileNotFoundError):
                program = error.filename if error.filename in self.programs else None
                # Windows does not say which program it did not find: it is the one just started.
                start = getattr(subprocess.Popen, "_execute_child", None)
                if error.filename is None and trace and start:
                    program = self.program if trace.tb_frame.f_code is start.__code__ else None
                if program and shutil.which(program) is None:
                    self.hint = f"it does not have the program {program}"


def _same(path):
    """Return the path in the one way of writing it, so that two can be compared."""
    return os.path.normcase(os.path.abspath(path))


def _address(host):
    try:
        return ipaddress.ip_address(os.fsdecode(host).partition("%")[0])
    except (TypeError, ValueError):
        return None


def _here(host):
    """Return True if this is the computer that the test runs on."""
    address = _address(host)
    if address is None:
        return os.fsdecode(host) in ("", "localhost", socket.gethostname())
    return address.is_loopback or address.is_unspecified


lacks = Lacks()


class Aliases:
    """Import a file or folder under its name in the prompt, if it has no Python name itself."""

    def find_spec(self, name, path=None, target=None):
        if name not in aliases:
            return None
        real = Path(code, aliases[name])
        if real.is_file():
            return spec_from_file_location(name, real)
        init = real / "__init__.py"
        if init.is_file():
            return spec_from_file_location(name, init, submodule_search_locations=[str(real)])
        spec = ModuleSpec(name, None, is_package=True)
        spec.submodule_search_locations.append(str(real))
        return spec


sys.meta_path.insert(0, Aliases())


class Watch:
    """Remember the first thing that went wrong, also while the test file is being loaded."""

    outcome, detail, ran = "pass", "", 0

    # pytest runs no async code by itself and calls that a failure, as if a check had failed.
    # An error raised here starts outside the code, so such a test counts as invalid.

    def pytest_runtest_call(self, item):
        self.ran += 1
        case = getattr(item, "cls", None) or object
        if (
            issubclass(case, unittest.TestCase)
            and not issubclass(case, unittest.IsolatedAsyncioTestCase)
            and inspect.iscoroutinefunction(item.obj)
        ):
            # unittest would not await it, and the test would always pass.
            raise TypeError("For async methods use unittest.IsolatedAsyncioTestCase.")

    def pytest_fixture_setup(self, fixturedef):
        function = fixturedef.func
        if inspect.iscoroutinefunction(function) or inspect.isasyncgenfunction(function):
            raise TypeError(
                f"The fixture {fixturedef.argname!r} is async. Make it a normal fixture."
            )

    @pytest.hookimpl(tryfirst=True)
    def pytest_pyfunc_call(self, pyfuncitem):
        function = pyfuncitem.obj
        if inspect.isasyncgenfunction(function):
            raise TypeError("A test cannot use yield.")
        if not inspect.iscoroutinefunction(function):
            return None
        names = pyfuncitem._fixtureinfo.argnames
        asyncio.run(function(**{name: pyfuncitem.funcargs[name] for name in names}))
        return True

    def pytest_exception_interact(self, node, call, report):
        if self.outcome != "pass":
            return
        error = call.excinfo
        lacks.look(error.value)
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
sys.addaudithook(lacks.audit)
end = pytest.main([*options, "-c", test + ".ini", "--rootdir", code, test], plugins=[watch])
if watch.outcome == "pass" and end not in (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED):
    watch.outcome, watch.detail = "invalid", "The test ended early."
with open(result, "w", encoding="utf-8", errors="replace") as file:
    answer = [watch.outcome, watch.detail[:500], watch.ran, lacks.limit[:500], lacks.hint[:500]]
    json.dump(answer, file)
'''


def checks_something(nodes):
    """Return False for a test that could only fail if the code raises an error."""
    # Besides `assert` there are pytest.raises, pytest.fail and self.assertEqual.
    names = {n.attr if isinstance(n, ast.Attribute) else getattr(n, "id", "") for n in nodes}
    checks = any(name in ("raises", "fail") or name.startswith("assert") for name in names)
    return checks or any(isinstance(n, ast.Assert | ast.Raise) for n in nodes)


def run(job, folder):
    """Return the outcome, its detail, and why only the sandbox may be the reason."""
    code, test, result = (str(Path(folder, name)) for name in ("code", "test_proof.py", "result"))
    for name, data in job["files"].items():
        path = Path(code, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(data))
    try:
        nodes = list(ast.walk(ast.parse(job["test"])))
    except (SyntaxError, ValueError) as error:
        return "invalid", f"{type(error).__name__}: {error}", "", ""
    Path(test).write_text(job["test"], encoding="utf-8", errors="replace")
    Path(test + ".ini").touch()
    paths = [str(Path(code, path)) for path in job["paths"]]
    aliases = json.dumps(job["aliases"])
    sandbox = json.dumps({"network": job["network"], "missing": job["missing"]})
    # The home of the user in the sandbox cannot be written to, unlike a real one.
    home = str(Path(folder, "home"))
    os.mkdir(home)
    command = [sys.executable, "-B", "-I", "-c", CHILD, code, test, result, aliases, sandbox]
    try:
        subprocess.run(  # noqa: S603
            [*command, *paths],
            env=os.environ | {"HOME": home, "USERPROFILE": home},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=job["seconds"],
            cwd=code,
        )
    except subprocess.TimeoutExpired:
        try:
            limit = Path(result + ".limit").read_text(encoding="utf-8")[:500]
        except (OSError, ValueError):
            limit = ""
        return "timeout", f"The test did not end within {job['seconds']} seconds.", limit, ""
    try:
        with open(result, encoding="utf-8") as file:
            outcome, detail, ran, *lacking = json.load(file)
        limit, hint = lacking or ("", "")
    except (OSError, TypeError, ValueError):
        return "invalid", "The test stopped without a result.", "", ""
    # A file without test functions is fine as long as its own lines check something.
    if outcome == "pass" and not ran and "def test" in job["test"]:
        return "invalid", "No test function ran.", "", ""
    if outcome == "pass" and not checks_something(nodes):
        detail = "The test checks nothing."
    return str(outcome), str(detail), str(limit), str(hint)


def main():
    if not importlib.util.find_spec("pytest"):
        return {"error": "pytest is not installed where the tests run"}
    job = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        outcome, detail, limit, hint = run(job, os.path.realpath(folder))
        return {"result": [outcome, detail], "limit": limit, "hint": hint}


print(json.dumps(main()))
