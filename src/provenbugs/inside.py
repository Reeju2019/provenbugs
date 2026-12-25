"""Runs inside the sandbox: loads one module, runs one test on it and says what happened.

It gets everything through standard input, so the sandbox needs no access to any folder.
"""

import contextlib
import io
import json
import sys
import traceback
import types


def outcome(file, code, test):
    module = types.ModuleType(file.removesuffix(".py"))
    exec(compile(code, file, "exec"), module.__dict__)  # noqa: S102
    sys.modules[module.__name__] = module
    try:
        exec(compile(test, "<test>", "exec"), {"__name__": "__main__"})  # noqa: S102
    except AssertionError:
        return "assert"
    except Exception as error:
        # An error that starts in the reviewed file may be the bug. One that starts in the
        # test only says that the test is broken.
        frames = traceback.extract_tb(error.__traceback__)
        return "crash" if any(frame.filename == file for frame in frames) else "invalid"
    except BaseException:
        return "invalid"
    return "pass"


job = json.load(sys.stdin)
with contextlib.redirect_stdout(io.StringIO()):
    result = outcome(job["file"], job["code"], job["test"])
print(job["mark"] + result)
