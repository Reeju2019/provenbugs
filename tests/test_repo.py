import subprocess
from urllib.error import HTTPError, URLError

import pytest

from provenbugs import cli, repo, reviewers, sandbox
from provenbugs.tasks import Change

OLD = "def half(n):\n    return n / 2\n"
NEW = "def half(n):\n    return n // 2\n"


@pytest.fixture
def git(tmp_path):
    def git(*arguments):
        identity = ["-c", "user.name=Test", "-c", "user.email=test@example.org"]
        subprocess.run(["git", "-C", tmp_path, *identity, *arguments], check=True)

    git("init", "-q", "-b", "main")
    return git


def write(folder, files):
    for name, data in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())


@pytest.fixture
def folder(tmp_path, git):
    write(tmp_path, {"src/maths/half.py": OLD, "long.py": "x = 1\n", "notes.txt": "Hi"})
    git("add", ".")
    git("commit", "-qm", "Start")
    git("switch", "-qc", "topic")
    write(tmp_path, {"src/maths/half.py": NEW, "long.py": "x = 1\n" * 9999, "test_half.py": ""})
    git("add", ".")
    git("commit", "-qm", "Halve numbers\n\nHalf of 5 is 2.5.")
    return tmp_path


@pytest.mark.parametrize("name", ["shop_test.py", "test/helpers.py", "pkg/test/util.py"])
def test_pytest_suffix_and_test_directories_are_skipped(name):
    assert repo._is_test(name)


@pytest.mark.parametrize("name", ["contest.py", "latest.py", "pkg/tester/shop.py"])
def test_similar_source_names_are_reviewed(name):
    assert not repo._is_test(name)


def test_changes_come_from_git(folder):
    (change,), left_out = repo.changes(folder, "main")
    assert change.file == "src/maths/half.py"
    assert change.module == "maths.half"
    assert (change.title, change.description) == ("Halve numbers", "Half of 5 is 2.5.")
    assert (change.before, change.after) == (OLD, NEW)
    assert change.files["notes.txt"] == b"Hi"
    assert left_out == ["long.py: too long for the model"]


def test_long_commit_history_keeps_the_first_message_and_the_code(folder, git):
    git("commit", "--allow-empty", "-qm", "More detail\n\n" + "Some words. " * 1200)
    (change,), left_out = repo.changes(folder, "main")
    assert change.title == "Halve numbers"
    assert change.description.startswith("Half of 5 is 2.5.")
    assert change.description.endswith("…")
    assert len(reviewers.prompt(change)) < repo.MAX_LETTERS
    assert (change.before, change.after) == (OLD, NEW)
    assert left_out == ["long.py: too long for the model"]


@pytest.mark.parametrize("size", [2000, 2001])
def test_the_first_line_alone_can_fill_the_message_budget(tmp_path, git, size):
    git("commit", "--allow-empty", "-qm", "Start")
    git("switch", "-qc", "topic")
    write(tmp_path, {"half.py": NEW})
    git("add", ".")
    git("commit", "-qm", "x" * size)
    (change,), _ = repo.changes(tmp_path, "main")
    assert change.title == ("x" * 2000 if size == 2000 else "x" * 1999 + "…")
    assert change.description == ""


def test_moved_new_and_odd_files_are_found(folder, git):
    git("mv", "src/maths/half.py", "src/maths/part.py")
    write(folder, {"new file.py": "x = 1\n", "old.py": "# Größe\nx = 2\n".encode("latin-1")})
    write(folder, {".gitignore": "secret.py\n", "secret.py": "key = 1\n"})
    # Started in a folder below the top, as people do.
    found, _ = repo.changes(folder / "src", "main")
    assert [c.file for c in found] == ["new file.py", "old.py", "src/maths/part.py"]
    assert "secret.py" not in found[0].files


@pytest.mark.parametrize(
    ("name", "files", "module"),
    [
        ("tool.py", [], "tool"),
        ("app/shop/tax.py", ["app/shop/__init__.py"], "shop.tax"),
        ("shop/sub/tax.py", ["shop/__init__.py", "shop/sub/__init__.py"], "shop.sub.tax"),
        ("libs/a/src/shop/tax.py", [], "shop.tax"),
        ("src/shop/__init__.py", ["src/shop/__init__.py"], "shop"),
        ("src/app.py", ["src/__init__.py"], "src.app"),
        ("lib/src/app.py", ["lib/src/__init__.py"], "src.app"),
        ("src/shop/tax.py", ["src/__init__.py", "src/shop/__init__.py"], "src.shop.tax"),
        ("scripts/run.py", [], "scripts.run"),
    ],
)
def test_the_name_for_import(name, files, module):
    root = repo._root(name, dict.fromkeys([name, *files], b""))
    assert Change("", "", name, "", "", {}, root).module == module


@pytest.mark.parametrize(
    ("file", "line", "others"),
    [
        # Like `python backend/main.py`, the file next to it wins over one in the root folder.
        ("backend/main.py", "from db import URL", ["backend/db.py", "db.py"]),
        # A folder without `__init__.py` is also a package.
        ("backend/main.py", "from backend.db import URL", ["backend/db.py"]),
        # `app/app.py` must not hide the folder `app`.
        ("app/main.py", "from app.db import URL", ["app/db.py", "app/app.py"]),
    ],
)
def test_both_kinds_of_import_work(tmp_path, git, file, line, others):
    # Only the file next to the changed one has the right value.
    nearest = file.partition("/")[0] + "/db.py"
    write(tmp_path, {name: f"URL = {int(name == nearest)}\n" for name in others})
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {file: line + "\n"})
    (change,), _ = repo.changes(tmp_path, "HEAD")
    proof = f"from {change.module} import URL\nassert URL == 1"
    assert sandbox.Process().run(change, proof) == ("pass", "")


def test_an_unknown_base_is_an_error(folder, capsys):
    assert cli.main(["--no-sandbox", "review", "silent", "--repo", str(folder), "--base", "x"]) == 2
    assert "x" in capsys.readouterr().err


START = "from maths.half import half\nassert half(5) == "


@pytest.fixture
def review(folder, monkeypatch):
    class Reviewer:
        def review(self, change, pressure, box):
            return reviewers.Review(
                [
                    {"line": 2, "problem": "Loses the rest.", "proof": START + "2.5"},
                    {"line": 1, "problem": "Bad name.", "proof": START + "2"},
                ]
            )

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Reviewer())
    return lambda *more: cli.main(
        ["--no-sandbox", "review", "ollama:any", "--repo", str(folder), *more]
    )


def test_only_findings_with_a_failing_test_are_shown(folder, review, git, capsys):
    git("rm", "-qf", "long.py")
    assert review() == 1
    text = capsys.readouterr().out
    assert "src/maths/half.py:2: Loses the rest." in text
    assert "Its test fails (assert 2 == 2.5):" in text
    assert "Bad name." not in text
    assert "Findings: 1. Hidden, because their own test does not fail: 1." in text
    assert review("--all") == 1
    assert "Bad name.\n  Its test passes, so it shows nothing:" in capsys.readouterr().out


def test_code_that_does_not_load_is_not_a_bug(folder, review, capsys):
    write(folder, {"src/maths/half.py": "import no_such_package\n" + NEW})
    assert review() == 2
    text = capsys.readouterr().out
    assert "Loses the rest." not in text
    assert "half.py: cannot be imported in the sandbox (ModuleNotFoundError" in text
    assert "--image" in text


def test_a_server_error_leaves_out_only_the_affected_file(folder, git, monkeypatch, capsys):
    git("rm", "-qf", "long.py")
    write(folder, {"a.py": NEW, "b.py": NEW})
    seen = []

    class Intermittent:
        def review(self, change, pressure, box):
            seen.append(change.file)
            if change.file == "b.py":
                raise HTTPError("http://localhost", 500, "Out of memory", {}, None)
            return reviewers.Review()

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Intermittent())
    assert cli.main(["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]) == 2
    text = capsys.readouterr().out
    assert seen == ["a.py", "b.py", "src/maths/half.py"]
    assert "Not reviewed: b.py: HTTP Error 500: Out of memory" in text
    assert "Files reviewed: 2. Findings: 0." in text


def test_an_unreachable_reviewer_stops_at_the_first_file(folder, monkeypatch, capsys):
    write(folder, {"a.py": NEW})
    seen = []

    class Offline:
        def review(self, change, pressure, box):
            seen.append(change.file)
            raise URLError("connection refused")

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Offline())
    assert cli.main(["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]) == 2
    assert seen == ["a.py"]
    assert "connection refused" in capsys.readouterr().err


def test_an_answer_that_never_ends_is_not_silence(folder, monkeypatch, capsys):
    class Lost:
        def review(self, change, pressure, box):
            return reviewers.Review(error="unusable answer")

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Lost())
    assert cli.main(["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]) == 2
    text = capsys.readouterr().out
    assert "Files reviewed: 0. Findings: 0." in text
    assert "half.py: the model did not finish its answer, try --style plain" in text


def test_file_above_the_read_limit_is_reported(folder, git, capsys):
    write(folder, {"long.py": b"#" * (repo.MAX_FILE + 1)})
    assert cli.main(["--no-sandbox", "review", "silent", "--repo", str(folder)]) == 2
    assert "long.py: too large" in capsys.readouterr().out


def test_silence_means_that_everything_was_reviewed(folder, git, capsys):
    command = ["--no-sandbox", "review", "silent", "--repo", str(folder)]
    # long.py is too long for a model.
    assert cli.main(command) == 2
    git("rm", "-qf", "long.py")
    assert cli.main(command) == 0
