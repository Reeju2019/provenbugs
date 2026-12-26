"""Run a test on some code. Models write these tests, so nothing here trusts them."""

import base64
import json
import secrets
import subprocess
import sys
import threading
from importlib.resources import files as package_files
from typing import NamedTuple

from .tasks import Change

IMAGE = "provenbugs-sandbox"
SECONDS = 10
# More than Docker ever needs to start and stop a container.
PATIENCE = 60
LIMIT = 100_000

# A test can also "pass", or be "invalid" when it is broken itself.
FAILED = {"assert", "crash", "timeout"}
OUTCOMES = FAILED | {"pass", "invalid"}

INSIDE = package_files("provenbugs").joinpath("inside.py").read_text(encoding="utf-8")


class Result(NamedTuple):
    """What a test said about the code, and why it did not pass."""

    outcome: str
    detail: str = ""

    @property
    def failed(self) -> bool:
        return self.outcome in FAILED


class SandboxError(RuntimeError):
    """The sandbox itself does not work, so no result can be trusted."""


def _run(command: list[str], change: Change, test: str) -> Result:
    job = {
        "files": {name: base64.b64encode(data).decode() for name, data in change.files.items()},
        "paths": [change.root, "."],
        "test": test,
        "seconds": SECONDS,
    }
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as process:
        # Read only so much, and only for so long, whatever comes out.
        timer = threading.Timer(SECONDS + PATIENCE, process.kill)
        timer.start()
        try:
            process.stdin.write(json.dumps(job).encode())
            process.stdin.close()
            output = process.stdout.read(LIMIT)
        except BrokenPipeError:
            output = b""
        finally:
            timer.cancel()
        if len(output) == LIMIT:
            process.kill()
            return Result("invalid", "The test wrote too much.")
        problem = process.stderr.read(LIMIT).decode(errors="replace").strip()
    # The test runs in a process of its own, so a bad exit code is never its doing.
    if process.returncode:
        raise SandboxError(problem or f"the sandbox stopped with code {process.returncode}")
    try:
        answer = json.loads(output)
        if "error" in answer:
            raise SandboxError(answer["error"])
        result = Result(*answer["result"])
    except (ValueError, KeyError, TypeError):
        return Result("invalid", "The test stopped without a result.")
    return result if result.outcome in OUTCOMES else Result("invalid", "Unknown result.")


class Docker:
    """A container without network, folders or rights, with little memory and time."""

    def __init__(self, image: str = IMAGE):
        self.image = image
        if image == IMAGE:
            recipe = package_files("provenbugs").joinpath("Dockerfile").read_bytes()
            self._prepare(["build", "-q", "-t", image, "-"], recipe)
        else:
            try:
                done = subprocess.run(["docker", "image", "inspect", image], capture_output=True)
            except FileNotFoundError as error:
                raise SandboxError("Docker is not installed. Install and start Docker.") from error
            if done.returncode:
                self._prepare(["pull", image])

    def _prepare(self, command: list[str], data: bytes = b"") -> None:
        try:
            done = subprocess.run(["docker", *command], input=data, capture_output=True)
        except FileNotFoundError as error:
            raise SandboxError("Docker is not installed. Install and start Docker.") from error
        if done.returncode:
            detail = done.stderr.decode(errors="replace").strip()
            raise SandboxError(
                "Docker could not prepare the sandbox. "
                "Check that Docker is installed and running.\n"
                f"{detail}"
            )

    def run(self, change: Change, test: str) -> Result:
        name = f"provenbugs-{secrets.token_hex(6)}"
        limits = [
            "--network=none",
            "--read-only",
            "--tmpfs=/tmp:size=128m",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=65534:65534",
            "--memory=512m",
            "--memory-swap=512m",
            "--pids-limit=64",
            "--cpus=1",
            "--entrypoint=python",
        ]
        command = ["docker", "run", "--rm", "-i", f"--name={name}", *limits, self.image]
        try:
            return _run([*command, "-B", "-I", "-c", INSIDE], change, test)
        finally:
            # Stopping the docker command does not stop the container.
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)


class Process:
    """A plain Python process. It protects nothing: use it only for code you trust."""

    def run(self, change: Change, test: str) -> Result:
        return _run([sys.executable, "-B", "-I", "-c", INSIDE], change, test)
