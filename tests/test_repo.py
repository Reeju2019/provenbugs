import subprocess

import pytest

from provenbugs import cli, repo, reviewers

OLD = "def half(n):\n    return n / 2\n"
NEW = "def half(n):\n    return n // 2\n"


@pytest.fixture
def folder(tmp_path):
    def git(*arguments):
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.org"]
        subprocess.run(["git", "-C", tmp_path, *identity, *arguments], check=True)

    git("init", "-q", "-b", "main")
    (tmp_path / "src/maths").mkdir(parents=True)
    (tmp_path / "src/maths/half.py").write_text(OLD)
    (tmp_path / "long.py").write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "Start")
    git("switch", "-qc", "topic")
    (tmp_path / "src/maths/half.py").write_text(NEW)
    (tmp_path / "long.py").write_text("x = 1\n" * 999)
    (tmp_path / "test_half.py").write_text("")
    git("add", ".")
    git("commit", "-qm", "Halve numbers\n\nHalf of 5 is 2.5.")
    return tmp_path


def test_changes_come_from_git(folder):
    (change,), left_out = repo.changes(folder, "main")
    assert change.file == "src/maths/half.py"
    assert change.module == "maths.half"
    assert (change.title, change.description) == ("Halve numbers", "Half of 5 is 2.5.")
    assert (change.before, change.after) == (OLD, NEW)
    assert left_out == ["long.py"]


def test_an_unknown_base_is_an_error(folder, capsys):
    assert cli.main(["--no-sandbox", "review", "silent", "--repo", str(folder), "--base", "x"]) == 2
    assert "x" in capsys.readouterr().err


def test_only_findings_with_a_failing_test_are_shown(folder, capsys, monkeypatch):
    class Reviewer:
        def review(self, change, pressure, box):
            start = "from maths.half import half\nassert half(5) == "
            return reviewers.Review(
                [
                    {"line": 2, "problem": "Loses the rest.", "proof": start + "2.5"},
                    {"line": 1, "problem": "Bad name.", "proof": start + "2"},
                ]
            )

    monkeypatch.setattr(reviewers, "create", lambda name, style: Reviewer())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]
    assert cli.main(command) == 1
    text = capsys.readouterr().out
    assert "src/maths/half.py:2: Loses the rest." in text
    assert "left side was 2, right side was 2.5" in text
    assert "Bad name." not in text
    assert "1 findings, 1 more hidden" in text
    assert cli.main([*command, "--all"]) == 1
    assert "Bad name." in capsys.readouterr().out
