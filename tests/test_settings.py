"""The settings of review in pyproject.toml, which a stranger may have written."""

import pytest
from test_repo import git, write  # noqa: F401

from provenbugs import cli, reviewers, sandbox


@pytest.fixture
def folder(tmp_path, git, monkeypatch):  # noqa: F811
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"src/a.py": "x = 1\n", "src/b.py": "x = 2\n", "c.py": "x = 3\n"})
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def seen(monkeypatch):
    """What review was started with, without a model and without Docker."""
    found = {}

    class Box:
        def __init__(self, image, *, pull=True):
            found.update(image=image, pull=pull)

    def create(name, style, *, minutes, address):
        found.update(model=name, minutes=minutes)

    def review(folder, base, reviewer, box, show_all, save_tests, paths, *_):
        found.update(base=base, paths=[path.as_posix() for path in paths])
        return 0

    monkeypatch.setattr(reviewers, "create", create)
    monkeypatch.setattr(cli, "Docker", Box)
    monkeypatch.setattr(cli, "review", review)
    return found


def keep(folder, text):
    write(folder, {"pyproject.toml": text})


ALL = (
    '[tool.provenbugs]\nmodel = "ollama:in-file"\nimage = "tests:1"\nbase = "main"\ntimeout = 45\n'
)


def test_the_file_is_enough(folder, seen, capsys):
    keep(folder, ALL)
    assert cli.main(["review"]) == 0
    assert seen == {
        "model": "ollama:in-file",
        "image": "tests:1",
        "pull": False,
        "base": "main",
        "minutes": 45,
        "paths": [],
    }
    said = "model = ollama:in-file, image = tests:1, base = main, timeout = 45"
    assert capsys.readouterr().err == f"provenbugs: from pyproject.toml: {said}\n"


def test_what_is_typed_wins(folder, seen, capsys):
    keep(folder, ALL)
    command = ["review", "ollama:typed", "--image", "mine", "--base", "other", "--timeout", "2"]
    assert cli.main(command) == 0
    assert seen == {
        "model": "ollama:typed",
        "image": "mine",
        "pull": True,
        "base": "other",
        "minutes": 2,
        "paths": [],
    }
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    ("command", "paths"),
    [(["review", "src"], ["src"]), (["review", "src/a.py", "c.py"], ["src/a.py", "c.py"])],
)
def test_files_can_be_named_without_the_model(folder, seen, command, paths):
    keep(folder, ALL)
    assert cli.main(command) == 0
    assert (seen["model"], seen["paths"]) == ("ollama:in-file", paths)


def test_the_file_is_at_the_top_of_the_repository(folder, seen):
    keep(folder, ALL)
    assert cli.main(["review", "--repo", "src"]) == 0
    assert seen["model"] == "ollama:in-file"


def test_without_settings_nothing_changes(folder, seen, capsys):
    keep(folder, '[project]\nname = "shop"\n')
    assert cli.main(["review", "ollama:typed", "--base", "main"]) == 0
    assert seen["image"] == sandbox.IMAGE
    assert seen["minutes"] == reviewers.ANSWER_MINUTES
    assert capsys.readouterr().err == ""


def test_a_model_must_be_named_somewhere(folder, seen, capsys):
    assert cli.main(["review"]) == 2
    assert "name a model" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("no-sandbox = true", "has no setting 'no-sandbox'"),
        ('address = "http://example.org"', "has no setting 'address'"),
        ("allow-cloud = true", "has no setting 'allow-cloud'"),
        ('modle = "ollama:x"', "has no setting 'modle'"),
        ('model = "silent"', "model must be a model such as"),
        ('image = "--privileged"', "image must be the name of a Docker image"),
        ('image = "a b"', "image must be"),
        ('base = "--output=/tmp/x"', "base must be a branch or commit"),
        ('timeout = "45"', "timeout must be a positive number"),
        ("timeout = true", "timeout must be"),
        ("timeout = -1", "timeout must be"),
        ("timeout = inf", "timeout must be"),
    ],
)
def test_a_wrong_setting_is_named(folder, seen, capsys, line, said):
    keep(folder, f"[tool.provenbugs]\n{line}\n")
    assert cli.main(["review", "ollama:typed"]) == 2
    assert said in capsys.readouterr().err
    assert seen == {}


def test_a_file_that_cannot_be_read_is_only_mentioned(folder, seen, capsys):
    keep(folder, "[tool.provenbugs\n")
    assert cli.main(["review", "ollama:typed", "--base", "main"]) == 0
    assert "cannot read pyproject.toml" in capsys.readouterr().err


@pytest.mark.parametrize("target", ["/dev/zero", "/no/such/file"])
def test_a_link_to_no_file_is_not_read(folder, seen, target):
    (folder / "pyproject.toml").symlink_to(target)
    assert cli.main(["review", "ollama:typed", "--base", "main"]) == 0
    assert seen["model"] == "ollama:typed"


def test_a_very_large_file_is_not_read(folder, seen, capsys):
    keep(folder, "#" * 1_000_001)
    assert cli.main(["review", "ollama:typed", "--base", "main"]) == 0
    assert "too large" in capsys.readouterr().err


def test_the_file_cannot_give_commands_to_github(folder, seen, capsys):
    keep(folder, '[tool.provenbugs]\n"##[error]x" = 1\n')
    assert cli.main(["review", "ollama:typed"]) == 2
    assert "##[" not in capsys.readouterr().err


def test_an_image_from_the_file_is_not_fetched(folder, monkeypatch, capsys):
    asked = []

    def run(command, **_):
        asked.append(command[1])
        return type("Done", (), {"returncode": 1, "stderr": b""})

    monkeypatch.setattr(sandbox.subprocess, "run", run)
    with pytest.raises(sandbox.SandboxError, match="not on this computer"):
        sandbox.Docker("some/image", pull=False)
    assert asked == ["image"]


@pytest.mark.parametrize("base", ["HEAD", "topic"])
def test_settings_cannot_hide_a_commit(folder, git, seen, capsys, base):  # noqa: F811
    git("switch", "-qc", "topic")
    keep(folder, f'[tool.provenbugs]\nbase = "{base}"\n')
    git("add", ".")
    git("commit", "-qm", "Add Python files and settings")
    assert cli.main(["review", "ollama:typed"]) == 2
    assert "--base" in capsys.readouterr().err
    assert seen == {}
    assert cli.main(["review", "ollama:typed", "--base", "main"]) == 0
    assert seen["base"] == "main"
