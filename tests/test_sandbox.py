import shutil
import subprocess

import pytest
from helpers import TASKS, finding, project

from provenbugs import sandbox
from provenbugs.runs import judge
from provenbugs.sandbox import Docker, Process, SandboxError
from provenbugs.score import proven

HALF = project({"half.py": "def half(n):\n    return 10 / n\n"})


@pytest.mark.parametrize("image", [sandbox.IMAGE, "custom-image"])
def test_missing_docker_says_how_to_install_it(image, monkeypatch):
    def missing(*args, **kwargs):
        # Windows does not include the executable name in this error.
        raise FileNotFoundError("The system cannot find the file specified")

    monkeypatch.setattr(sandbox.subprocess, "run", missing)
    with pytest.raises(SandboxError, match="Docker is not installed. Install and start Docker"):
        Docker(image)


@pytest.mark.parametrize("image", [sandbox.IMAGE, "custom-image"])
def test_docker_failure_keeps_the_detail_and_says_to_start_it(image, monkeypatch):
    detail = "Cannot connect to the Docker daemon"

    def stopped(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, stderr=detail.encode())

    monkeypatch.setattr(sandbox.subprocess, "run", stopped)
    with pytest.raises(SandboxError, match="Docker is installed and running") as caught:
        Docker(image)
    assert detail in str(caught.value)
    assert "--no-sandbox" not in str(caught.value)


def has_docker():
    if not shutil.which("docker"):
        return False
    info = subprocess.run(["docker", "info", "--format", "{{.OSType}}"], capture_output=True)
    return info.returncode == 0 and info.stdout.strip() == b"linux"


@pytest.fixture(scope="module", params=["process", "docker"])
def box(request):
    if request.param == "process":
        return Process()
    if not has_docker():
        pytest.skip("Docker with Linux containers is required")
    return Docker()


def test_outer_timer_follows_the_job_limit(monkeypatch):
    timer = sandbox.threading.Timer
    delays = []

    def record(delay, stop):
        delays.append(delay)
        return timer(delay, stop)

    monkeypatch.setattr(sandbox.threading, "Timer", record)
    assert Process().run(HALF, "assert True", seconds=3).outcome == "pass"
    assert delays == [3 + sandbox.PATIENCE]


def test_review_allows_for_import_time_only_in_that_review(box, monkeypatch):
    monkeypatch.setattr(sandbox, "SECONDS", 1)
    monkeypatch.setattr(sandbox, "IMPORT_SECONDS", 4)
    change = project({"heavy.py": "import time\ntime.sleep(1.1)\nvalue = 42\n"})
    review = sandbox.ReviewBox(box)
    assert review.load(change).outcome == "pass"
    test = "import time\nimport heavy\ntime.sleep(0.4)\nassert heavy.value == 42"
    assert review.run(change, test).outcome == "pass"
    assert box.run(change, test).outcome == "timeout"  # The benchmark still has its own limit.


def test_review_still_stops_an_endless_test(box, monkeypatch):
    monkeypatch.setattr(sandbox, "SECONDS", 1)
    monkeypatch.setattr(sandbox, "IMPORT_SECONDS", 2)
    review = sandbox.ReviewBox(box)
    assert review.load(HALF).outcome == "pass"
    assert review.run(HALF, "while True: pass\nassert True").outcome == "timeout"


@pytest.mark.parametrize(
    ("test", "expected"),
    [
        ("from half import half\nassert half(5) == 2", "pass"),
        ("from half import half\nassert half(5) == 3", "assert"),
        ("from half import half\ndef test_half():\n    assert half(5) == 2", "pass"),
        ("from half import half\ndef test_half():\n    assert half(5) == 3", "assert"),
        (
            "import pytest\nfrom half import half\n"
            "@pytest.mark.parametrize('n', [5, 10])\ndef test_half(n):\n    assert half(n) == 2",
            "assert",
        ),
        (
            "import pytest\nfrom half import half\ndef test_zero():\n"
            "    with pytest.raises(ZeroDivisionError):\n        half(0)",
            "pass",
        ),
        (
            "import pytest\nfrom half import half\ndef test_five():\n"
            "    with pytest.raises(ZeroDivisionError):\n        half(5)",
            "assert",
        ),
        (
            "import unittest\nfrom half import half\nclass TestHalf(unittest.TestCase):\n"
            "    def test_half(self):\n        self.assertEqual(half(5), 3)",
            "assert",
        ),
        ("from half import half\nhalf(0)\nassert True", "crash"),
        ("from half import missing\nassert missing", "invalid"),
        ("from half import half\ndef test_half(fixture):\n    assert half(5) == 3", "invalid"),
        ("this is not Python", "invalid"),
        ("from half import half\nhalf(5)", "pass"),
        ("from half import half\nhalf(0)", "crash"),
        ("raise SystemExit", "invalid"),
        ("print('pass')\nassert False", "assert"),
    ],
)
def test_outcomes(box, test, expected):
    assert box.run(HALF, test).outcome == expected


ASYNC = project({"double.py": "async def double(x):\n    return 2 * x\n"})
IMPORTS = "import asyncio, unittest, pytest\nfrom double import double\n"


@pytest.mark.parametrize(
    ("test", "expected"),
    [
        ("async def test_double():\n    assert await double(2) == 4", "pass"),
        ("async def test_double():\n    assert await double(2) == 5", "assert"),
        ("async def test_double():\n    await double(None)", "crash"),
        (
            "class TestDouble:\n    @pytest.mark.parametrize('n', [2])\n"
            "    async def test_double(self, n, tmp_path):\n        assert await double(n) == 5",
            "assert",
        ),
        (
            "class TestDouble(unittest.IsolatedAsyncioTestCase):\n"
            "    async def test_double(self):\n        self.assertEqual(await double(2), 5)",
            "assert",
        ),
        # None of these can run, so they say nothing about the code.
        (
            "class TestDouble(unittest.TestCase):\n"
            "    async def test_double(self):\n        self.assertEqual(await double(2), 5)",
            "invalid",
        ),
        ("async def test_double():\n    assert await double(2) == 5\n    yield", "invalid"),
        (
            "@pytest.fixture\nasync def four():\n    return 4\n\n"
            "def test_double(four):\n    assert asyncio.run(double(2)) == four",
            "invalid",
        ),
        (
            "@pytest.fixture(autouse=True)\nasync def four():\n    yield 4\n\n"
            "async def test_double():\n    assert await double(2) == 4",
            "invalid",
        ),
    ],
)
def test_async_outcomes(box, test, expected):
    assert box.run(ASYNC, IMPORTS + test).outcome == expected


@pytest.mark.parametrize(
    ("test", "advice"),
    [
        (
            "class TestDouble(unittest.TestCase):\n    async def test_double(self):\n"
            "        assert 0",
            "IsolatedAsyncioTestCase",
        ),
        (
            "@pytest.fixture\nasync def four():\n    return 4\n\n"
            "def test_four(four):\n    assert four",
            "normal fixture",
        ),
    ],
)
def test_an_async_test_that_cannot_run_says_how_to_repair_it(box, test, advice):
    assert advice in box.run(ASYNC, IMPORTS + test).detail


def test_an_async_test_cannot_cheat(box):
    task = TASKS[0]
    shown = task.change("bad").after
    proof = (
        "import paging\nasync def test_text():\n"
        f"    assert open(paging.__file__).read() != {shown!r}"
    )
    found = finding(min(task.bug_lines()), "assert", "pass")
    found["tests"] = judge(task, proof, box)
    assert found["tests"]["bad"].failed
    assert not proven(task, found)


def test_a_failure_says_what_the_values_were(box):
    detail = box.run(HALF, "from half import half\nassert half(4) == 3").detail
    assert "2.5 == 3" in detail
    assert "ZeroDivisionError" in box.run(HALF, "from half import half\nassert half(0)").detail


def test_a_test_without_a_check_says_so(box):
    result = box.run(HALF, "from half import half\nprint(half(5))")
    assert result == ("pass", "The test checks nothing.")


@pytest.mark.parametrize(
    "attack",
    [
        # Stop everything, with the code that Docker uses for its own errors.
        "import os; os._exit(125)\nassert 0",
        "import os; os._exit(0)\nassert 0",
        # Write a result of its own, or one that means nothing.
        "import os, json\nprint(json.dumps({'result': ['pass', '']}), flush=True)\nos._exit(0)\n"
        "assert 0",
        "import os, sys\nopen(sys.argv[3], 'w').write('[\"great\", \"\", 1]')\nos._exit(0)\n"
        "assert 0",
        "import os, sys\nopen(sys.argv[3], 'wb').write(b'\\xff')\nos._exit(0)\nassert 0",
    ],
)
def test_a_test_cannot_stop_or_confuse_the_run(box, attack):
    assert box.run(HALF, attack).outcome == "invalid"


def test_endless_output_is_harmless(box, monkeypatch):
    monkeypatch.setattr(sandbox, "SECONDS", 3)
    # In Docker the disk is full before the time is over.
    endless = "while True: print('x' * 9999)\nassert 0"
    assert box.run(HALF, endless).outcome in ("timeout", "invalid")


def test_large_assertion_message_is_truncated(box):
    result = box.run(HALF, f"assert 0, 'x' * {10 * sandbox.LIMIT}")
    assert result.outcome == "assert"
    assert len(result.detail) == 500


@pytest.mark.parametrize(
    "attack",
    [
        "import urllib.request; urllib.request.urlopen('https://example.com', timeout=2)",
        "open('/usr/local/owned', 'w')",
        "open('/etc/shadow').read()",
        "x = bytearray(600_000_000)",
    ],
)
def test_docker_keeps_code_in(attack):
    if not has_docker():
        pytest.skip("Docker with Linux containers is required")
    # "pass" would mean that the attack worked.
    assert Docker().run(HALF, attack + "\nassert True").outcome == "invalid"


def test_an_image_without_python_is_an_error():
    if not has_docker():
        pytest.skip("Docker with Linux containers is required")
    with pytest.raises(SandboxError):
        Docker("no.such/image")


def test_files_can_import_each_other(box):
    change = project(
        {
            "src/shop/__init__.py": "",
            "src/shop/tax.py": "from pathlib import Path\n\n"
            "TAX = int(Path(__file__).with_name('tax.txt').read_text())\n",
            "src/shop/tax.txt": "19",
            "src/shop/price.py": "from .tax import TAX\n\n\ndef tax(n):\n    return n / 0 * TAX\n",
        },
        "src",
    )
    assert change.module == "shop.price"
    result = box.run(change, "from shop.price import tax\nassert tax(1)")
    assert result == ("crash", "ZeroDivisionError: division by zero")
