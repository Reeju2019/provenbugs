"""Run a test on a piece of code. Models write tests too, so this code is not trusted."""

import json
import secrets
import subprocess
import sys
from importlib.resources import files
from typing import NamedTuple

IMAGE = "python:3.13-slim"
SECONDS = 10
# A test can also "pass", or be "invalid" when it is broken itself.
FAILED = {"assert", "crash", "timeout"}

INSIDE = files("provenbugs").joinpath("inside.py").read_text(encoding="utf-8")


class Result(NamedTuple):
    """What a test said about the code, and why it did not pass."""

    outcome: str
    detail: str = ""

    @property
    def failed(self) -> bool:
        return self.outcome in FAILED


class SandboxError(RuntimeError):
    """The sandbox itself does not work, so no result can be trusted."""


def _run(command: list[str], job: dict) -> Result:
    # The random mark keeps output of the test from being read as the result.
    mark = secrets.token_hex(16)
    try:
        done = subprocess.run(
            command,
            input=json.dumps(job | {"mark": mark}),
            capture_output=True,
            text=True,
            timeout=SECONDS,
        )
    except subprocess.TimeoutExpired:
        return Result("timeout", f"The test did not end within {SECONDS} seconds.")
    if done.returncode == 125:
        raise SandboxError(done.stderr.strip())
    for line in done.stdout.splitlines():
        if line.startswith(mark):
            return Result(*json.loads(line.removeprefix(mark)))
    return Result("invalid", "The test stopped without a result.")


class Docker:
    """A container without network, folders or rights, with little memory and time."""

    def __init__(self, image: str = IMAGE):
        self.image = image
        known = subprocess.run(["docker", "image", "inspect", image], capture_output=True)
        if known.returncode:
            pulled = subprocess.run(["docker", "pull", image], capture_output=True, text=True)
            if pulled.returncode:
                raise SandboxError(pulled.stderr.strip())

    def run(self, files: dict[str, str], test: str) -> Result:
        """Run a test that may import the files, given by their path."""
        name = f"provenbugs-{secrets.token_hex(6)}"
        limits = [
            "--network=none",
            "--read-only",
            "--tmpfs=/tmp:size=64m",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--memory=256m",
            "--memory-swap=256m",
            "--pids-limit=64",
            "--cpus=1",
        ]
        command = ["docker", "run", "--rm", "-i", f"--name={name}", *limits, self.image]
        result = _run([*command, "python", "-I", "-c", INSIDE], {"files": files, "test": test})
        if result.outcome == "timeout":
            # Stopping the docker command does not stop the container.
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return result


class Process:
    """A plain Python process. It protects nothing: use it only for code you trust."""

    def run(self, files: dict[str, str], test: str) -> Result:
        return _run([sys.executable, "-I", "-c", INSIDE], {"files": files, "test": test})
