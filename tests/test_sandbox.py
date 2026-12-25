import shutil
import subprocess

import pytest

from provenbugs.sandbox import Docker, Process

FILES = {"half.py": "def half(n):\n    return 10 / n\n"}


def has_docker():
    return (
        shutil.which("docker")
        and not subprocess.run(["docker", "info"], capture_output=True).returncode
    )


@pytest.fixture(scope="module", params=["process", "docker"])
def box(request):
    if request.param == "process":
        return Process()
    if not has_docker():
        pytest.skip("Docker is not running")
    return Docker()


@pytest.mark.parametrize(
    ("test", "expected"),
    [
        ("from half import half\nassert half(5) == 2", "pass"),
        ("from half import half\nassert half(5) == 3", "assert"),
        ("from half import half\nhalf(0)", "crash"),
        ("from half import missing", "invalid"),
        ("this is not Python", "invalid"),
        ("raise SystemExit", "invalid"),
        ("import os; os._exit(0)", "invalid"),
        ("print('pass')\nassert False", "assert"),
    ],
)
def test_outcomes(box, test, expected):
    assert box.run(FILES, test).outcome == expected


def test_a_failure_says_what_the_values_were(box):
    test = "from half import half\nassert half(4) == 3"
    detail = box.run(FILES, test).detail
    assert detail == "half(4) == 3: left side was 2.5, right side was 3"
    assert "ZeroDivisionError" in box.run(FILES, "from half import half\nhalf(0)").detail
    test = "from half import half\nassert not half(4), 'too much'"
    assert box.run(FILES, test).detail == "too much"


def test_a_test_that_never_ends(box, monkeypatch):
    monkeypatch.setattr("provenbugs.sandbox.SECONDS", 3)
    assert box.run(FILES, "while True: pass").outcome == "timeout"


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
        pytest.skip("Docker is not running")
    # "pass" would mean that the attack worked.
    assert Docker().run(FILES, attack).outcome == "invalid"


def test_files_can_import_each_other(box):
    files = {
        "src/shop/__init__.py": "",
        "src/shop/tax.py": "TAX = 19\n",
        "src/shop/price.py": "from .tax import TAX\n\n\ndef tax(n):\n    return n / 0 * TAX\n",
    }
    result = box.run(files, "from shop.price import tax\ntax(1)")
    assert result == ("crash", "ZeroDivisionError: division by zero")
