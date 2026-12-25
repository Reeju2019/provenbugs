"""Run a test on a piece of code. Reviewers write tests too, so this code is not trusted."""

import json
import secrets
import subprocess
import sys
from importlib.resources import files

IMAGE = "python:3.13-slim"
SECONDS = 10
# What a test can say about the code. The first three mean that the test failed.
FAILED = {"assert", "crash", "timeout"}
OUTCOMES = FAILED | {"pass", "invalid"}

INSIDE = files("provenbugs").joinpath("inside.py").read_text(encoding="utf-8")


class SandboxError(RuntimeError):
    """The sandbox itself does not work, so no result can be trusted."""


def _run(command: list[str], job: dict) -> str:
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
        return "timeout"
    if done.returncode == 125:
        raise SandboxError(done.stderr.strip())
    for line in done.stdout.splitlines():
        if line.startswith(mark):
            return line.removeprefix(mark)
    return "invalid"


class Docker:
    """A container without network, folders or rights, with little memory and time."""

    def __init__(self):
        pulled = subprocess.run(["docker", "pull", "-q", IMAGE], capture_output=True, text=True)
        if pulled.returncode:
            raise SandboxError(pulled.stderr.strip())

    def run(self, file: str, code: str, test: str) -> str:
        name = f"provenbugs-{secrets.token_hex(6)}"
        limits = [
            "--network=none",
            "--read-only",
            "--tmpfs=/tmp:size=16m",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--memory=256m",
            "--memory-swap=256m",
            "--pids-limit=64",
            "--cpus=1",
        ]
        command = ["docker", "run", "--rm", "-i", f"--name={name}", *limits, IMAGE]
        result = _run([*command, "python", "-I", "-c", INSIDE], _job(file, code, test))
        if result == "timeout":
            # Stopping the docker command does not stop the container.
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        return result


class Process:
    """A plain Python process. It protects nothing: use it only for code you trust."""

    def run(self, file: str, code: str, test: str) -> str:
        return _run([sys.executable, "-I", "-c", INSIDE], _job(file, code, test))


def _job(file: str, code: str, test: str) -> dict:
    return {"file": file, "code": code, "test": test}
