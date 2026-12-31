import shutil
import subprocess
from dataclasses import replace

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


def test_without_docker_a_test_does_not_get_your_variables(monkeypatch):
    # Without Docker the test runs on this computer, where people keep tokens in variables.
    monkeypatch.setenv("DEPLOY_TOKEN", "made-up-token")
    read = "import os\nassert os.environ.get('DEPLOY_TOKEN') is None, os.environ['DEPLOY_TOKEN']"
    assert Process().run(HALF, read) == ("pass", "")


def shop(body, missing=()):
    """Return a change to shop.py with a function `f` of this body."""
    change = project({"shop.py": "def f():\n" + "".join(f"    {line}\n" for line in body)})
    return replace(change, missing=missing)


CALL = "from shop import f\nassert f() == 1"
FETCH = ["from urllib.request import urlopen", "return urlopen('http://example.org').status"]


@pytest.mark.parametrize(
    "body",
    [
        FETCH,
        # The code handles the error, and then the test fails without it.
        [
            "try:",
            "    import socket; socket.create_connection(('example.org', 80))",
            "except OSError:",
            "    return None",
        ],
        ["import socket", "return socket.socket().connect(('192.0.2.1', 80))"],
        # Nothing listens here, and on the computer of a person a server might.
        ["import socket", "return socket.create_connection(('localhost', 1))"],
    ],
)
def test_a_failure_for_lack_of_network_does_not_count(box, body):
    result = box.run(shop(body), CALL)
    assert result.failed
    if isinstance(box, Docker):
        assert result.limit
    else:
        # Without Docker, the test has the network of the computer.
        assert not result.limit


@pytest.mark.parametrize(
    ("body", "test"),
    [
        # The test puts its own function in the place of the network: this can be a real bug.
        (
            FETCH,
            "import urllib.request\nfrom urllib.error import URLError\n"
            "def lost(*_):\n    raise URLError('lost')\n"
            "urllib.request.urlopen = lost\n" + CALL,
        ),
        # A server that the test starts itself works, as on any computer.
        (
            [
                "import socket",
                "server = socket.create_server(('127.0.0.1', 0))",
                "socket.create_connection(server.getsockname()).close()",
                "return 2",
            ],
            CALL,
        ),
        # An address in numbers is read without a network.
        (["import socket", "socket.getaddrinfo('192.0.2.1', 80)", "return 2"], CALL),
        (["return None.strip()"], CALL),
    ],
)
def test_other_failures_count(box, body, test):
    result = box.run(shop(body), test)
    assert (result.limit, result.hint) == ("", "")


def test_a_timeout_after_reaching_for_the_network_does_not_count(box, monkeypatch):
    monkeypatch.setattr(sandbox, "SECONDS", 3)
    again = [
        "import socket, time",
        "while True:",
        "    try:",
        "        socket.create_connection(('example.org', 80), timeout=0.1)",
        "    except OSError:",
        "        time.sleep(0.1)",
    ]
    result = box.run(shop(again), CALL)
    if isinstance(box, Docker):
        assert (result.outcome, bool(result.limit)) == ("timeout", True)


@pytest.mark.parametrize(
    "body",
    [
        ["return len(open('data/rows.csv').readlines())"],
        [
            "from pathlib import Path",
            "path = Path(__file__).parent / 'data' / 'rows.csv'",
            "try:",
            "    return path.read_text()",
            "except OSError:",
            "    return None",
        ],
    ],
)
def test_a_file_that_was_not_copied_does_not_count(box, body):
    result = box.run(shop(body, missing=("data/rows.csv",)), CALL)
    assert result.failed and "data/rows.csv is not in the sandbox" in result.limit
    # A file that was never there is the business of the code.
    assert box.run(shop(body), CALL).limit == ""


@pytest.mark.parametrize(
    ("body", "hint"),
    [
        (["import os", "return os.environ['SHOP_URL']"], "environment variable SHOP_URL"),
        (["return input('How many? ')"], "asks for input"),
        (["import subprocess", "return subprocess.run(['no-such-program'])"], "no-such-program"),
    ],
)
def test_a_failure_says_if_the_sandbox_may_be_the_reason(box, body, hint):
    result = box.run(shop(body), CALL)
    # It can be a real bug, so it still counts.
    assert result.failed and result.limit == ""
    assert hint in result.hint


def test_the_home_folder_can_be_written(box):
    body = [
        "from pathlib import Path",
        "path = Path.home() / '.shop'",
        "path.write_text('1')",
        "return int(path.read_text())",
    ]
    assert box.run(shop(body), CALL) == ("pass", "")
