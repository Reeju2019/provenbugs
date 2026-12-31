"""--requirements: a sandbox image with the packages of a project."""

import io
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest
from helpers import project
from test_repo import git, write  # noqa: F401
from test_sandbox import has_docker

from provenbugs import cli, requirements, reviewers
from provenbugs.sandbox import Docker


def wheel(path: Path, name: str, code: str) -> None:
    """Write a small wheel by hand, so that no test needs a package from the internet."""
    info = f"{name}-1.0.dist-info"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{name}.py", code)
        archive.writestr(f"{info}/METADATA", f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n")
        archive.writestr(
            f"{info}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
        )
        archive.writestr(f"{info}/RECORD", "")


def test_the_local_files_that_it_names_go_along(tmp_path):
    (tmp_path / "deps").mkdir()
    (tmp_path / "requirements.txt").write_text(
        "# -r comment.txt\n"
        "--index-url https://example.org/simple\n"
        "requests>=2 ; python_version >= '3'  # ./not/a/file\n"
        "name @ https://example.org/name-1.0.tar.gz\n"
        "-r deps/more.txt\n"
        "-cpins.txt\n"
        "./wheels/a-1.0-py3-none-any.whl[extra] --hash=sha256:00\n"
    )
    (tmp_path / "deps" / "more.txt").write_text("--requirement=../pins.txt\n")
    (tmp_path / "pins.txt").write_text("requests==2.0\n")
    wheel(tmp_path / "wheels" / "a-1.0-py3-none-any.whl", "a", "")
    (tmp_path / "secret.txt").write_text("not named")
    assert sorted(requirements.collect(tmp_path / "requirements.txt")) == [
        "deps/more.txt",
        "pins.txt",
        "requirements.txt",
        "wheels/a-1.0-py3-none-any.whl",
    ]


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("-e .", "cannot install '-e .'"),
        ("--editable=./lib", "cannot install"),
        (".", "a folder cannot be installed"),
        ("./lib", "a folder cannot be installed"),
        ("-r ../outside.txt", "is not in the folder"),
        ("/etc/hostname", "is not in the folder"),
        ("-r link.txt", "is not in the folder"),
        ("./gone.whl", "there is no such file"),
    ],
)
def test_what_cannot_be_installed_is_named(tmp_path, line, said):
    folder = tmp_path / "project"
    (folder / "lib").mkdir(parents=True)
    (tmp_path / "outside.txt").write_text("x")
    (folder / "link.txt").symlink_to(tmp_path / "outside.txt")
    (folder / "requirements.txt").write_text(line + "\n")
    with pytest.raises(ValueError, match=said):
        requirements.collect(folder / "requirements.txt")


@pytest.fixture
def docker(monkeypatch):
    """A pretend Docker. Returns the commands, and the data that each of them got."""
    ran = []
    status = {"inspect": 1, "build": 0, "output": b""}

    real = subprocess.run

    def run(command, input=b"", **options):
        # git goes through the same function.
        if command[0] != "docker":
            return real(command, input=input or None, **options)
        ran.append((command[1:], input))
        code = status["inspect" if command[1] == "image" else command[1]]
        return subprocess.CompletedProcess(command, code, stdout=status["output"], stderr=b"")

    monkeypatch.setattr(requirements.subprocess, "run", run)
    return ran, status


def test_the_image_is_built_once_for_each_version(tmp_path, docker, capsys):
    ran, status = docker
    path = tmp_path / "requirements.txt"
    path.write_text("requests\n")
    first = requirements.image(path)
    assert first.startswith("provenbugs-sandbox:with-")
    assert [command[:2] for command, _ in ran] == [["image", "inspect"], ["build", "-f"]]
    assert "installing the packages of requirements.txt" in capsys.readouterr().err
    with tarfile.open(fileobj=io.BytesIO(ran[1][1])) as tar:
        assert sorted(tar.getnames()) == [requirements.RECIPE, "requirements.txt"]
        recipe = tar.extractfile(requirements.RECIPE).read().decode()
    assert recipe.startswith("# The sandbox")
    assert '"-r", "requirements.txt"]' in recipe
    status["inspect"] = 0
    ran.clear()
    assert requirements.image(path) == first
    assert len(ran) == 1
    path.write_text("requests==2\n")
    assert requirements.image(path) != first


def test_what_pip_said_is_shown(tmp_path, docker, git, capsys, monkeypatch):  # noqa: F811
    # No test may need a model server to run.
    monkeypatch.setattr(reviewers.Ollama, "_entry", lambda self: {})
    _, status = docker
    status["build"] = 1
    status["output"] = b"".join(f"line {n}\x1b[2J\n".encode() for n in range(49)) + b"##[error]x\n"
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"requirements.txt": "no-such-package\n"})
    command = ["review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    command += ["--requirements", str(tmp_path / "requirements.txt"), "--allow-cloud"]
    assert cli.main(command) == 2
    said = capsys.readouterr().err
    assert "line 29\N{REPLACEMENT CHARACTER}" not in said and "line 49" not in said
    assert "| line 30\N{REPLACEMENT CHARACTER}[2J\n| line 31" in said
    assert "Docker could not install the requirements." in said
    assert "\x1b" not in said and "##[" not in said


@pytest.mark.parametrize("other", ["--image=x", "--no-sandbox"])
def test_not_with_another_sandbox(tmp_path, other, capsys):
    command = ["review", "ollama:x", "--requirements", "r.txt"]
    command = [other, *command] if other == "--no-sandbox" else [*command, other]
    try:
        status = cli.main(command)
    except SystemExit as stop:
        status = stop.code
    assert status == 2
    said = capsys.readouterr().err
    assert "not with --no-sandbox" in said or "not allowed with argument" in said


@pytest.mark.skipif(not has_docker(), reason="Docker with Linux containers is required")
def test_a_package_from_the_requirements_is_in_the_sandbox(tmp_path):
    wheel(tmp_path / "wheels" / "shop_rates-1.0-py3-none-any.whl", "shop_rates", "RATE = 3\n")
    path = tmp_path / "requirements.txt"
    path.write_text("./wheels/shop_rates-1.0-py3-none-any.whl\n")
    tag = requirements.image(path)
    try:
        change = project({"price.py": "from shop_rates import RATE\n\nPRICE = 2 * RATE\n"})
        result = Docker(tag).run(change, "from price import PRICE\nassert PRICE == 6")
        assert result.outcome == "pass", result.detail
    finally:
        subprocess.run(["docker", "image", "rm", "-f", tag], capture_output=True)
