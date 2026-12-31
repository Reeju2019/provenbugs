"""Run a test on some code. Models write these tests, so nothing here trusts them."""

import base64
import json
import os
import secrets
import subprocess
import sys
import threading
from importlib.resources import files as package_files
from pathlib import PurePosixPath
from typing import NamedTuple

from .tasks import Change

IMAGE = "provenbugs-sandbox"
SECONDS = 10
# More than Docker ever needs to start and stop a container.
PATIENCE = 60
LIMIT = 100_000
# Without Docker, a test gets only the variables that Python needs to start and to behave the same.
# People keep keys and tokens in the others.
KEPT = (
    "DYLD_LIBRARY_PATH",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "LD_LIBRARY_PATH",
    # No secret, and without it code that starts a program would fail only here.
    "PATH",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "TMPDIR",
    "TZ",
)

# A test can also "pass", or be "invalid" when it is broken itself.
FAILED = {"assert", "crash", "timeout"}
OUTCOMES = FAILED | {"pass", "invalid"}

INSIDE = package_files("provenbugs").joinpath("inside.py").read_text(encoding="utf-8")


class _Answer(NamedTuple):
    outcome: str
    detail: str = ""


class Result(_Answer):
    """What a test said about the code, and why it did not pass.

    The benchmark saves only `outcome` and `detail`. `limit` says why the failure is the fault of
    the sandbox and cannot count. `hint` says why it may be.
    """

    limit = hint = ""

    @property
    def failed(self) -> bool:
        return self.outcome in FAILED


class SandboxError(RuntimeError):
    """The sandbox itself does not work, so no result can be trusted."""


def _paths(change: Change) -> list[str]:
    paths = [change.root, "."]
    folder = PurePosixPath(change.file).parent
    # `app/app.py` next to the file would hide the folder `app`, and with it the name for import.
    top = change.module.partition(".")[0]
    hiding = {str(folder / f"{top}.py"), str(folder / top / "__init__.py")}
    if str(folder / "__init__.py") in change.files or hiding & change.files.keys():
        return paths
    # As in `python folder/script.py`, the files next to the script come first.
    return [str(folder), *paths]


def _run(
    command: list[str],
    change: Change,
    test: str,
    env: dict[str, str] | None = None,
    network: bool = False,
) -> Result:
    job = {
        "network": network,
        "missing": change.missing,
        "files": {name: base64.b64encode(data).decode() for name, data in change.files.items()},
        "paths": _paths(change),
        "test": test,
        "seconds": SECONDS,
        "aliases": change.aliases,
    }
    pipe = subprocess.PIPE
    with subprocess.Popen(command, stdin=pipe, stdout=pipe, stderr=pipe, env=env) as process:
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
        result.limit, result.hint = str(answer["limit"]), str(answer["hint"])
    except (ValueError, KeyError, TypeError):
        return Result("invalid", "The test stopped without a result.")
    return result if result.outcome in OUTCOMES else Result("invalid", "Unknown result.")


class Docker:
    """A container without network, folders or rights, with little memory and time."""

    def __init__(self, image: str = IMAGE, *, pull: bool = True):
        """Get the image ready. Without `pull`, it must be on this computer already."""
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
                if not pull:
                    raise SandboxError(
                        f"The Docker image {image} is not on this computer. Build or pull it first."
                    )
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
    """A plain Python process. It is not a sandbox: use it only for code you trust.

    The test can still read your files, use the network and start programs.
    """

    def run(self, change: Change, test: str) -> Result:
        env = {name: os.environ[name] for name in KEPT if name in os.environ}
        command = [sys.executable, "-B", "-I", "-c", INSIDE]
        return _run(command, change, test, env, network=True)
