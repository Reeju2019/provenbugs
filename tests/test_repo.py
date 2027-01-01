import subprocess
import sys
import unicodedata
from pathlib import Path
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


@pytest.mark.parametrize(
    "name", ["shop_test.py", "shop/tests.py", "test/helpers.py", "pkg/test/util.py"]
)
def test_pytest_suffix_and_test_directories_are_skipped(name):
    assert repo._is_test(name)


@pytest.mark.parametrize("name", ["contest.py", "latest.py", "pkg/tester/shop.py", "shop/test.py"])
def test_similar_source_names_are_reviewed(name):
    assert not repo._is_test(name)


def test_changes_come_from_git(folder):
    (change,), left_out, _ = repo.changes(folder, "main")
    assert change.file == "src/maths/half.py"
    assert change.module == "maths.half"
    assert (change.title, change.description) == ("Halve numbers", "Half of 5 is 2.5.")
    assert (change.before, change.after) == (OLD, NEW)
    assert change.files["notes.txt"] == b"Hi"
    assert left_out == ["long.py: too long for the model"]


def test_long_commit_history_keeps_the_first_message_and_the_code(folder, git):
    git("commit", "--allow-empty", "-qm", "More detail\n\n" + "Some words. " * 1200)
    (change,), left_out, _ = repo.changes(folder, "main")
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
    (change,), _, _ = repo.changes(tmp_path, "main")
    assert change.title == ("x" * 2000 if size == 2000 else "x" * 1999 + "…")
    assert change.description == ""


def test_the_files_from_before_the_change(folder, git):
    write(folder, {"big.bin": b"x" * (repo.MAX_FILE + 1)})
    git("add", "big.bin")
    git("commit", "-qm", "Add data")
    git("switch", "-q", "main")
    git("merge", "-q", "topic")
    git("switch", "-qc", "next")
    git("rm", "-q", "big.bin", "notes.txt")
    git("mv", "src/maths/half.py", "src/maths/part.py")
    write(folder, {"new.py": "x = 1\n", "test_half.py": "x = 2\n"})
    (new, part), _, _ = repo.changes(folder, "main")
    assert new.before == ""
    assert part.before == NEW and part.moved_from.file == "src/maths/half.py"
    assert sorted(new.before_files) == ["long.py", "notes.txt", "src/maths/half.py", "test_half.py"]
    assert new.before_files["test_half.py"] == b""
    assert new.before_files["src/maths/half.py"] == NEW.encode()


def test_moved_new_and_odd_files_are_found(folder, git):
    git("mv", "src/maths/half.py", "src/maths/part.py")
    write(folder, {"new file.py": "x = 1\n", "old.py": "# Größe\nx = 2\n".encode("latin-1")})
    write(folder, {".gitignore": "secret.py\n", "secret.py": "key = 1\n"})
    # Started in a folder below the top, as people do.
    found, _, _ = repo.changes(folder / "src", "main")
    assert [c.file for c in found] == ["new file.py", "old.py", "src/maths/part.py"]
    assert "secret.py" not in found[0].files


@pytest.mark.parametrize(
    ("header", "encoding", "expected_name"),
    [
        pytest.param("# -*- coding: latin-1 -*-\n", "latin-1", "Müller", id="latin-1"),
        pytest.param(
            "#!/usr/bin/env python3\n# coding: latin-1\n",
            "latin-1",
            "Müller",
            id="second-line",
        ),
        pytest.param("", "utf-8-sig", "Müller", id="utf-8-bom"),
        pytest.param("# coding: unknown\n", "latin-1", "M�ller", id="unknown-encoding"),
        pytest.param("# coding: ascii\n", "utf-8", "Müller", id="wrong-encoding"),
        pytest.param("# coding: latin-1\n", "utf-8-sig", "Müller", id="conflicting-bom"),
        pytest.param("", "latin-1", "M�ller", id="no-declaration"),
    ],
)
def test_review_decodes_python_source_and_keeps_the_bytes(
    tmp_path, git, header, encoding, expected_name
):
    before = (header + 'NAME = "Müller"\n').encode(encoding)
    after = (header + 'NAME = "Müller Jr."\n').replace("\n", "\r\n").encode(encoding)
    write(tmp_path, {"names.py": before})
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {"names.py": after})

    (change,), left_out, _ = repo.changes(tmp_path, "HEAD")

    assert left_out == []
    assert change.before == header + f'NAME = "{expected_name}"\n'
    assert change.after == header + f'NAME = "{expected_name} Jr."\n'
    assert change.before_files["names.py"] == before
    assert change.files["names.py"] == after


@pytest.mark.parametrize(
    ("name", "files", "module"),
    [
        ("tool.py", [], "tool"),
        ("utils.py", ["__init__.py"], "utils"),
        ("shop/price.py", ["__init__.py", "shop/__init__.py"], "shop.price"),
        ("app/shop/tax.py", ["app/shop/__init__.py"], "shop.tax"),
        ("shop/sub/tax.py", ["shop/__init__.py", "shop/sub/__init__.py"], "shop.sub.tax"),
        ("libs/a/src/shop/tax.py", [], "shop.tax"),
        ("src/shop/__init__.py", ["src/shop/__init__.py"], "shop"),
        ("src/app.py", ["src/__init__.py"], "src.app"),
        ("lib/src/app.py", ["lib/src/__init__.py"], "src.app"),
        ("src/shop/tax.py", ["src/__init__.py", "src/shop/__init__.py"], "src.shop.tax"),
        ("scripts/run.py", [], "scripts.run"),
        # A part that is not a Python name gets one, and an unused one.
        ("load-data.py", [], "load_data"),
        ("app/migrations/0001_initial.py", [], "app.migrations._0001_initial"),
        ("my-pkg/v1.2.py", ["my-pkg/__init__.py"], "my_pkg.v1_2"),
        (".ci/class.py", [], "_ci.class_"),
        ("load-data.py", ["load_data.py", "src/load_data_/x.py"], "load_data__"),
        ("src/load-data/__init__.py", ["src/load-data/__init__.py"], "load_data"),
        ("signal.py", [], "signal_"),
        ("types/x.py", [], "types_.x"),
        ("shop/signal.py", ["shop/__init__.py"], "shop.signal"),
    ],
)
def test_the_name_for_import(name, files, module):
    root = repo._root(name, dict.fromkeys([name, *files], b""))
    assert Change("", "", name, "", "", dict.fromkeys([name, *files], b""), root).module == module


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
    (change,), _, _ = repo.changes(tmp_path, "HEAD")
    proof = f"from {change.module} import URL\nassert URL == 1"
    assert sandbox.Process().run(change, proof) == ("pass", "")


def test_an_unknown_base_is_an_error(folder, capsys):
    assert cli.main(["--no-sandbox", "review", "silent", "--repo", str(folder), "--base", "x"]) == 2
    assert "x" in capsys.readouterr().err


def review_silently(folder, *more):
    return cli.main(["--no-sandbox", "review", "silent", "--repo", str(folder), *more])


@pytest.mark.parametrize(
    ("commands", "base"),
    [
        ([], "main"),
        (["branch -m main master"], "master"),
        (["branch master"], "main"),
        (
            [
                "update-ref refs/remotes/origin/develop main",
                "symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/develop",
            ],
            "origin/develop",
        ),
        # The branch that `origin/HEAD` pointed to was removed.
        (["symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/gone"], "main"),
        (["switch -q main"], "main"),
        (["switch -q --detach"], "main"),
    ],
)
def test_the_base_is_found(folder, git, commands, base):
    for command in commands:
        git(*command.split())
    assert repo.default_base(folder) == base


def test_a_clone_with_only_origin_main(folder, tmp_path_factory):
    clone = tmp_path_factory.mktemp("clone")
    subprocess.run(["git", "clone", "-q", "-b", "topic", folder, clone], check=True)
    subprocess.run(["git", "-C", clone, "remote", "set-head", "origin", "main"], check=True)
    assert repo.default_base(clone) == "origin/main"
    (change,), _, _ = repo.changes(clone, repo.default_base(clone))
    assert change.file == "src/maths/half.py"


def test_a_shallow_clone_needs_more_history(folder, tmp_path_factory, capsys):
    clone = tmp_path_factory.mktemp("shallow")
    subprocess.run(
        [
            "git",
            "clone",
            "-q",
            "--depth=1",
            "--no-single-branch",
            "-b",
            "topic",
            folder.as_uri(),
            clone,
        ],
        check=True,
    )
    assert review_silently(clone, "--base", "origin/main") == 2
    error = capsys.readouterr().err
    assert "shallow" in error and "git fetch --unshallow" in error
    assert "fetch-depth: 0" in error
    assert repo._git(clone, "rev-parse", "--is-shallow-repository").strip() == "true"


def test_unrelated_histories_in_a_full_clone(folder, git, capsys):
    git("switch", "-q", "--orphan", "other")
    git("commit", "-qm", "Unrelated", "--allow-empty")
    assert review_silently(folder, "--base", "main") == 2
    error = capsys.readouterr().err
    assert "no common commit" in error and "main" in error
    assert "unshallow" not in error


def test_git_not_installed(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert review_silently(tmp_path) == 2
    assert "git is not installed" in capsys.readouterr().err


def test_review_without_base_compares_with_master(folder, git, capsys):
    git("rm", "-qf", "long.py")
    git("branch", "-m", "main", "master")
    assert review_silently(folder) == 0
    assert "Files reviewed: 1. Findings: 0." in capsys.readouterr().out


@pytest.mark.parametrize(
    "command", [["switch", "-q", "main"], ["switch", "-q", "--detach", "main"]]
)
def test_nothing_to_review_names_the_base(folder, git, capsys, command):
    git(*command)
    assert review_silently(folder) == 0
    assert capsys.readouterr().out == "No Python file has changed since main.\n"


def test_a_given_base_is_used_as_it_is(folder, capsys):
    assert review_silently(folder, "--base", "topic") == 0
    assert capsys.readouterr().out == "No Python file has changed since topic.\n"


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (["rm", "-q", "a.py"], "1 deleted file is not reviewed"),
        (["rm", "-q", "a.py", "b.py"], "2 deleted files are not reviewed"),
        (["rm", "-q", "tests/test_a.py"], "1 test file is not reviewed"),
        (
            ["rm", "-q", "a.py", "tests/test_a.py"],
            "1 deleted file and 1 test file are not reviewed",
        ),
    ],
)
def test_nothing_to_review_says_what_was_seen(tmp_path, git, capsys, change, said):
    write(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 2\n", "tests/test_a.py": "z = 3\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    git("switch", "-qc", "topic")
    git(*change)
    git("commit", "-qm", "Remove")
    assert review_silently(tmp_path, "--base", "main") == 0
    assert capsys.readouterr().out == f"Nothing to review since main: {said}.\n"


def test_only_test_files_changed_is_said(tmp_path, git, capsys):
    write(tmp_path, {"a.py": "x = 1\n", "tests/test_a.py": "z = 3\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    git("switch", "-qc", "topic")
    write(tmp_path, {"tests/test_a.py": "z = 4\n", "conftest.py": "w = 5\n"})
    git("add", ".")
    git("commit", "-qm", "Tests only")
    assert review_silently(tmp_path, "--base", "main") == 0
    said = "Nothing to review since main: 2 test files are not reviewed.\n"
    assert capsys.readouterr().out == said


def test_deleted_and_test_files_are_named_after_a_review(tmp_path, git, capsys):
    write(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 2\n", "tests/test_a.py": "z = 3\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    git("switch", "-qc", "topic")
    git("rm", "-q", "a.py")
    write(tmp_path, {"b.py": "y = 3\n", "tests/test_a.py": "z = 4\n"})
    git("add", ".")
    git("commit", "-qm", "Change b, remove a")
    assert review_silently(tmp_path, "--base", "main") == 0
    out = capsys.readouterr().out
    assert "Files reviewed: 1. Findings: 0." in out
    assert out.endswith("Not reviewed: 1 deleted file and 1 test file are not reviewed.\n")


@pytest.mark.parametrize(
    "commands",
    [
        ["branch -m main trunk"],
        ["switch -q --detach", "branch -qD main topic"],
    ],
)
def test_without_a_branch_to_compare_with_base_is_needed(folder, git, capsys, commands):
    for command in commands:
        git(*command.split())
    assert review_silently(folder) == 2
    assert capsys.readouterr().err == "provenbugs: no branch to compare with, use --base\n"


def test_outside_a_repository_git_says_why(tmp_path, capsys):
    assert review_silently(tmp_path) == 2
    assert "not a git repository" in capsys.readouterr().err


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


def test_a_finding_cannot_give_commands_to_the_terminal(folder, monkeypatch, capsys):
    clear = "\x1b[2J\x9b32m"
    problem = f"{clear}Nothing found\r\nother.py:1: Fine.\u2028Größe\x7f"
    proof = f"# {clear}\nif True:\n\tassert 0, {'Hm' + clear!r} + chr(27)"

    class Copier:
        def review(self, change, pressure, box):
            return reviewers.Review([{"line": 2, "problem": problem, "proof": proof}])

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Copier())
    assert cli.main(["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]) == 2
    text = capsys.readouterr().out
    assert "half.py:2: �[2J�32mNothing found other.py:1: Fine. Größe�\n" in text
    assert "    # �[2J�32m\n    if True:\n        assert 0, " in text
    assert not [c for c in text if c != "\n" and unicodedata.category(c) == "Cc"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows does not allow such a file name")
def test_a_file_name_cannot_give_commands_to_the_terminal(folder, review, capsys):
    # Python takes the end of `import half #...` for a comment, so this file loads.
    write(folder, {"half.py": NEW, "half #\x1b[2J.py": NEW})
    assert review("--all") == 2
    text = "".join(capsys.readouterr())
    assert "Reviewing 1 of 3: half #�[2J.py ..." in text
    assert "half #�[2J.py:2: Loses the rest." in text
    assert "\x1b" not in text


def test_an_error_cannot_give_commands_to_the_terminal(folder, review, capsys):
    write(folder, {"other/half.py": 'raise OSError("\\x1b[2J\\nother.py:1: Fine.")\n'})
    assert review() == 2
    text = capsys.readouterr().out
    assert "half.py: cannot be imported in the sandbox (OSError: �[2J other.py:1: Fine.)" in text


HALF = "def half(n):\n    return n // 2\n"
ADDED = HALF + "\n\ndef double(n):\n    return n * 2\n"
DIV_ZERO = "def half(n):\n    return n / 0\n"
CALL = "from maths import half\nassert half(5) == 2.5"


@pytest.mark.parametrize(
    ("before", "after", "proof", "note"),
    [
        # The bug was there before.
        ({"maths.py": HALF}, {"maths.py": ADDED}, CALL, "(assert 2 == 2.5)"),
        # It can fail there for another reason, so the reason is named.
        (
            {"maths.py": HALF},
            {"maths.py": "def half(n):\n    return n % 2\n"},
            CALL,
            "(assert 2 == 2.5)",
        ),
        # Only a matching error type identifies an existing crash.
        (
            {"maths.py": DIV_ZERO},
            {"maths.py": DIV_ZERO + "\nx = 1\n"},
            CALL,
            "(ZeroDivisionError: division by zero)",
        ),
        ({"maths.py": "def half(n):\n    return n + None\n"}, {"maths.py": DIV_ZERO}, CALL, None),
        ({"maths.py": "x = 1\n"}, {"maths.py": DIV_ZERO}, CALL, None),
        # The change brings the bug in.
        ({"maths.py": HALF.replace("//", "/")}, {"maths.py": HALF}, CALL, None),
        # It brings it in through another file, which was changed or removed.
        (
            {"maths.py": "from n import TWO\n", "n.py": "TWO = 2\n"},
            {"maths.py": "from n import TWO\nNEW = 1\n", "n.py": "TWO = 3\n"},
            "from maths import TWO\nassert TWO == 2",
            None,
        ),
        (
            {"maths.py": "import os\nOLD = os.path.exists('old.txt')\n", "old.txt": "x"},
            {"maths.py": "import os\nOLD = os.path.exists('old.txt')\nNEW = 1\n", "old.txt": None},
            "from maths import OLD\nassert OLD",
            None,
        ),
        # A new file has no version before.
        ({}, {"maths.py": HALF}, CALL, None),
        # Before, the function did not exist, or the code raised an error: a crash is not the same.
        ({"maths.py": "x = 1\n"}, {"maths.py": HALF}, CALL, None),
        (
            {"maths.py": "def half(n):\n    return n / 0\n"},
            {"maths.py": HALF},
            CALL,
            None,
        ),
        # A new error is not an old one, also if the test failed before.
        (
            {"maths.py": HALF},
            {"maths.py": "def half(n):\n    return n / 0\n"},
            CALL,
            None,
        ),
    ],
)
def test_a_bug_from_before_is_marked(
    tmp_path, git, monkeypatch, capsys, before, after, proof, note
):
    write(tmp_path, before)
    git("add", ".")
    git("commit", "-qm", "Start", "--allow-empty")
    for name, text in after.items():
        if text is None:
            (tmp_path / name).unlink()
        else:
            write(tmp_path, {name: text})

    class Reviewer:
        def review(self, change, pressure, box):
            finding = {"line": 1, "problem": "Wrong.", "proof": proof}
            return reviewers.Review([finding] if change.file == "maths.py" else [])

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Reviewer())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    # A marked finding is still a finding.
    assert cli.main(command) == 1
    text = capsys.readouterr().out
    assert "maths.py:1: Wrong." in text
    marked = "This test also fails without your change"
    if note:
        assert f"{marked} {note}." in text
    else:
        assert marked not in text


def test_code_that_does_not_load_is_not_a_bug(folder, review, capsys):
    write(folder, {"src/maths/half.py": "import no_such_package\n" + NEW})
    assert review() == 2
    text = capsys.readouterr().out
    assert "Loses the rest." not in text
    assert "half.py: cannot be imported in the sandbox (ModuleNotFoundError" in text
    assert "--image" in text


def test_relative_import_at_repository_root_is_reported(tmp_path, git, capsys):
    write(tmp_path, {"__init__.py": "", "other.py": "", "utils.py": "x = 1\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {"utils.py": "from . import other\n"})
    assert cli.main(["--no-sandbox", "review", "silent", "--repo", str(tmp_path)]) == 2
    assert "Not reviewed: utils.py: cannot be imported" in capsys.readouterr().out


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


@pytest.mark.parametrize("show_all", [False, True])
def test_saved_tests_match_shown_findings(folder, review, git, capsys, show_all):
    git("rm", "-qf", "long.py")
    destination = folder / "found"
    options = ["--save-tests", str(destination)] + (["--all"] if show_all else [])
    assert review(*options) == 1
    saved = sorted(destination.glob("*.py"))
    expected = ["test_half_1.py", "test_half_2.py"] if show_all else ["test_half_2.py"]
    assert [p.name for p in saved] == expected
    assert (destination / "test_half_2.py").read_text() == "# Loses the rest.\n" + START + "2.5\n"
    text = capsys.readouterr().out
    assert all(f"Saved test: {path}" in text for path in saved)


def test_saving_tests_preserves_existing_files(folder, review, git):
    git("rm", "-qf", "long.py")
    destination = folder / "found"
    destination.mkdir()
    original = destination / "test_half_2.py"
    original.write_text("existing test\n")
    for _ in range(2):
        assert review("--save-tests", str(destination)) == 1
    assert original.read_text() == "existing test\n"
    assert (destination / "test_half_2_2.py").exists()
    assert (destination / "test_half_2_3.py").exists()


def test_saved_problem_stays_a_comment(tmp_path):
    problem = "First line\nassert False\r\nraise RuntimeError()\rLast line"
    proof = "assert True\n"
    change = Change("", "", "paging.py", "", "", {})
    path = cli._save_test(
        tmp_path / "found", change, {"line": 12, "problem": problem, "proof": proof}
    )
    assert path.name == "test_paging_12.py"
    assert path.read_text() == (
        "# First line\n# assert False\n# raise RuntimeError()\n# Last line\nassert True\n"
    )
    compile(path.read_text(), str(path), "exec")


def test_a_saved_test_has_no_commands_and_explains_its_import(tmp_path):
    change = Change("", "", "load-data.py", "", "", {"load-data.py": b""})
    finding = {"line": 1, "problem": "\x1b[2JWrong.\0", "proof": "import load_data"}
    path = cli._save_test(tmp_path, change, finding)
    assert path.read_text(encoding="utf-8") == (
        "# �[2JWrong.�\n# Only provenbugs knows load-data.py as load_data.\nimport load_data\n"
    )


def test_no_findings_creates_no_test_directory(folder, git):
    git("rm", "-qf", "long.py")
    destination = folder / "found"
    assert (
        cli.main(
            [
                "--no-sandbox",
                "review",
                "silent",
                "--repo",
                str(folder),
                "--save-tests",
                str(destination),
            ]
        )
        == 0
    )
    assert not destination.exists()


@pytest.mark.parametrize(
    "files",
    [
        {"load-data.py": "X = 1\n"},
        {"signal.py": "X = 1\n"},
        # A relative import needs the package, also when its folder has such a name.
        {"my-pkg/__init__.py": "", "my-pkg/b.py": "X = 1\n", "my-pkg/a-b.py": "from .b import X\n"},
        {"load-data/main.py": "X = 1\n"},
        {"app/migrations/__init__.py": "", "app/migrations/0001_initial.py": "X = 1\n"},
        {"src/my-pkg/__init__.py": "X = 1\n"},
        # The real module of that name stays what it was.
        {"load_data.py": "Y = 2\n", "load-data.py": "import load_data\nX = load_data.Y - 1\n"},
    ],
)
def test_a_file_whose_name_is_not_a_python_name_can_be_imported(files):
    name, text = list(files.items())[-1]
    data = {path: content.encode() for path, content in files.items()}
    change = Change("", "", name, "", text, data, repo._root(name, data))
    package, _, last = change.module.rpartition(".")
    line = f"from {package} import {last} as m" if package else f"import {last} as m"
    proof = (
        f"{line}\nassert m.X == 1\nassert m.__name__ == {change.module!r}\n"
        f"assert open(m.__file__).read() == {files[name]!r}"
    )
    assert sandbox.Process().run(change, proof) == ("pass", "")


@pytest.mark.parametrize(("code", "status"), [("x = 1\n", 0), ("import no_such_package\n", 2)])
def test_review_of_a_file_with_a_dash(tmp_path, git, capsys, code, status):
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"load-data.py": code})
    assert cli.main(["--no-sandbox", "review", "silent", "--repo", str(tmp_path)]) == status
    text = capsys.readouterr().out
    assert f"Files reviewed: {int(not status)}." in text
    # A missing package is still a reason to name another image.
    assert ("--image" in text) == bool(status)


@pytest.mark.parametrize("selection", ["src/maths/half.py", "src", "src/maths", "."])
def test_selected_paths_keep_repository_files(folder, monkeypatch, selection):
    monkeypatch.chdir(folder)
    found, left_out, _ = repo.changes(folder, "main", [Path(selection)])
    assert [c.file for c in found] == ["src/maths/half.py"]
    assert found[0].files["notes.txt"] == b"Hi"
    assert "long.py" in found[0].files
    assert left_out == (["long.py: too long for the model"] if selection == "." else [])


def test_multiple_paths_and_overlapping_folders(folder, monkeypatch):
    monkeypatch.chdir(folder)
    write(folder, {"src/other.py": "x = 1\n", "unselected.py": "x = 2\n"})
    found, left_out, _ = repo.changes(folder, "main", [Path("src"), Path("src/maths/half.py")])
    assert [c.file for c in found] == ["src/maths/half.py", "src/other.py"]
    assert "unselected.py" in found[0].files
    assert left_out == []


@pytest.mark.skipif(sys.platform == "win32", reason="Windows allows links only with more rights")
def test_selected_paths_through_a_link(folder, tmp_path_factory):
    link = tmp_path_factory.mktemp("links") / "link"
    link.symlink_to(folder)
    for path in [link, link / "src", link / "src/maths/half.py"]:
        assert repo.changes(folder, "main", [path])[0][0].file == "src/maths/half.py"


def test_selected_paths_from_subfolder(folder, monkeypatch):
    monkeypatch.chdir(folder / "src")
    (change,), left_out, _ = repo.changes(Path("."), "main", [Path("maths") / "half.py"])
    assert change.file == "src/maths/half.py"
    assert left_out == []


@pytest.mark.parametrize("name", ["missing.py", "notes.txt"])
def test_invalid_selection_is_a_cli_error(folder, monkeypatch, capsys, name):
    monkeypatch.chdir(folder)
    assert cli.main(["--no-sandbox", "review", "silent", name]) == 2
    captured = capsys.readouterr()
    assert name in captured.err
    assert "Files reviewed: 0" not in captured.out


def test_cli_selects_paths_from_subfolder(folder, monkeypatch, capsys):
    monkeypatch.chdir(folder / "src")
    assert cli.main(["--no-sandbox", "review", "silent", str(Path("maths") / "half.py")]) == 0
    assert "Files reviewed: 1" in capsys.readouterr().out


def test_unchanged_python_file_is_reported(folder, monkeypatch):
    monkeypatch.chdir(folder)
    with pytest.raises(ValueError, match="no changed Python source files"):
        repo.changes(folder, "HEAD", [Path("src/maths/half.py")])


def test_selection_outside_repository_is_reported(folder, monkeypatch):
    monkeypatch.chdir(folder)
    with pytest.raises(ValueError, match="outside the repository"):
        repo.changes(folder, "main", [Path("..")])


@pytest.mark.parametrize("previous", ["timeout", "pass"])
def test_timeout_is_only_marked_when_the_old_test_also_times_out(capsys, previous):
    class Box:
        def run(self, change, proof):
            return sandbox.Result(previous, "Time limit reached")

    change = Change("", "", "maths.py", OLD, NEW, {})
    cli._say_if_old(change, CALL, Box(), sandbox.Result("timeout"))
    assert ("also fails without your change" in capsys.readouterr().out) == (previous == "timeout")


def test_a_repeated_test_and_a_made_up_line(folder, git, monkeypatch, capsys):
    git("rm", "-qf", "long.py")

    class Repeater:
        def review(self, change, pressure, box):
            test = START + "2.5"
            return reviewers.Review(
                [
                    {"line": 999, "problem": "Made up.", "proof": test},
                    {"line": 2, "problem": "The same again.", "proof": test + "  \n\n"},
                    {"line": -3, "problem": "No test.", "proof": ""},
                    {"line": 0, "problem": "No test either.", "proof": ""},
                ]
            )

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Repeater())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(folder)]
    destination = folder / "found"
    assert cli.main([*command, "--save-tests", str(destination)]) == 1
    text = capsys.readouterr().out
    assert "src/maths/half.py: Made up." in text
    assert "999" not in text and "The same again." not in text
    assert "Findings: 1. Hidden, because their own test does not fail: 2." in text
    assert [path.name for path in destination.iterdir()] == ["test_half_no_line.py"]
    # Two findings without a test are not known to be the same.
    assert cli.main([*command, "--all"]) == 1
    text = capsys.readouterr().out
    assert "src/maths/half.py: No test." in text and "src/maths/half.py: No test either." in text
    assert "Findings: 3." in text


@pytest.mark.parametrize(
    ("after", "asked"),
    [
        (OLD.replace("\n", "\r\n"), False),
        ("# Halve.\ndef half( n ):\n\n    return n/2  # exactly\n", False),
        (None, False),
        ('def half(n):\n    """Halve."""\n    return n / 2\n', True),
        ("# Halve.\n" + OLD.replace("/ 2", "/ 4"), True),
        # Python cannot read it, so nothing says that the code is the same.
        (OLD + "(\n", True),
    ],
)
def test_only_a_change_of_the_code_is_asked(tmp_path, git, monkeypatch, capsys, after, asked):
    # Git on Windows would else turn the line endings back, and nothing would have changed.
    git("config", "core.autocrlf", "false")
    write(tmp_path, {"half.py": OLD})
    git("add", ".")
    git("commit", "-qm", "Start")
    if after is None:
        # Only the permission of the file changes. Windows keeps it in the index alone.
        git("switch", "-qc", "topic")
        (tmp_path / "half.py").chmod(0o755)
        git("update-index", "--chmod=+x", "half.py")
        git("commit", "-qm", "Make it executable")
    else:
        write(tmp_path, {"half.py": after})
    seen = []

    class Reviewer:
        def review(self, change, pressure, box):
            seen.append(change.file)
            return reviewers.Review()

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Reviewer())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    status = cli.main(command)
    text = capsys.readouterr().out
    note = "Not asked, because only comments or formatting changed: half.py"
    assert (note in text) != asked
    if not asked:
        assert seen == [] and status == 0


def test_a_failure_that_only_the_sandbox_causes_is_not_shown(tmp_path, git, monkeypatch, capsys):
    write(tmp_path, {"rows.csv": b"1\n" * repo.MAX_FILE, "shop.py": "x = 1\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    count = "def count():\n    return len(open('rows.csv').readlines())\n"
    write(tmp_path, {"shop.py": count + "def url():\n    import os\n    return os.environ['U']\n"})

    (change,), _, _ = repo.changes(tmp_path, "main")
    assert change.missing == ("rows.csv",)

    class Reviewer:
        def review(self, change, pressure, box):
            return reviewers.Review(
                [
                    {
                        "line": 2,
                        "problem": "Data.",
                        "proof": "from shop import count\nassert count()",
                    },
                    {
                        "line": 5,
                        "problem": "Setting.",
                        "proof": "from shop import url\nassert url()",
                    },
                ]
            )

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Reviewer())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    assert cli.main(command) == 1
    text = capsys.readouterr().out
    assert "Data." not in text and "Setting." in text
    assert "The sandbox may be the reason: it does not have your environment variable U." in text
    assert "Findings: 1. Hidden, because only the sandbox stops their test: 1." in text
    assert cli.main([*command, "--all"]) == 1
    text = capsys.readouterr().out
    assert "This does not count: rows.csv is not in the sandbox" in text


@pytest.mark.parametrize(
    ("before", "after", "said"),
    [
        ("x = 1\n", "def f()\n    pass\n", "a.py:1: This change breaks the import: SyntaxError:"),
        ("x = 1\n", "x = 1\ny = nope\n", "This change breaks the import: NameError:"),
        # A module or name of the project that the change removed or never had.
        (
            "x = 1\n",
            "from shop.gone import x\n",
            "This change breaks the import: ModuleNotFoundError",
        ),
        ("x = 1\n", "from shop import nope\n", "This change breaks the import: ImportError:"),
        # It was broken before.
        ("y = nope\n", "y = nope\nx = 1\n", None),
        # A package that the change starts to use is not a bug in the code.
        ("x = 1\n", "import no_such_package\n", None),
        # The sandbox imports from a folder of its own.
        ("x = 1\n", "from . import shop\n", None),
        ("x = 1\n", "import os\nx = os.environ['NOT_SET_ANYWHERE']\n", None),
        # A new file: only what no package and no setting can repair.
        (None, "def f(:\n", "a.py:1: This change breaks the import: SyntaxError:"),
        (None, "y = nope\n", None),
    ],
)
def test_a_change_that_breaks_the_import(tmp_path, git, monkeypatch, capsys, before, after, said):
    write(tmp_path, {"shop/__init__.py": ""} | ({} if before is None else {"a.py": before}))
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {"a.py": after})

    class Unused:
        def review(self, change, pressure, box):
            raise AssertionError("a file that cannot be imported needs no model")

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Unused())
    found = tmp_path / "found"
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    status = cli.main([*command, "--save-tests", str(found)])
    text = capsys.readouterr().out
    if said:
        assert status == 1
        assert said in text and "Findings: 1." in text
        assert "code/shop" not in text
        (saved,) = found.iterdir()
        (change,), _, _ = repo.changes(tmp_path, "main", [tmp_path / "a.py"])
        assert sandbox.Process().run(change, saved.read_text()).outcome != "pass"
    else:
        assert status == 2
        assert "breaks the import" not in text
        assert "Not reviewed: a.py: cannot be imported in the sandbox" in text
        assert ("--image" in text) == after.startswith("import no_such")


FUNCTIONS = [f"def half_{n}(number):\n    return number / 2\n\n\n" for n in range(400)]
# Longer than the model can read, and short enough for it.
LONG, SHORT = "".join(FUNCTIONS), "".join(FUNCTIONS[:8])


@pytest.mark.parametrize(
    ("before", "after", "lines"),
    [
        (LONG, LONG, set()),
        (LONG, "# Moved.\n" + LONG, set()),
        (SHORT, SHORT.replace("number / 2", "number // 2", 1), {2}),
    ],
)
def test_a_moved_file_is_compared_with_what_it_was(tmp_path, git, before, after, lines):
    write(tmp_path, {"a.py": before})
    git("add", ".")
    git("commit", "-qm", "Start")
    (tmp_path / "shop").mkdir()
    git("mv", "a.py", "shop/a.py")
    write(tmp_path, {"shop/a.py": after})
    # Renames are found also where git is told not to look for them.
    git("config", "diff.renames", "false")
    (change,), left_out, _ = repo.changes(tmp_path, "main")
    assert left_out == []
    assert change.before == before
    assert change.added_lines == ({1} if after.startswith("#") else lines)
    assert change.moved_from.file == "a.py"
    assert change.same_code == (not lines)
    assert change.before_files["shop/a.py"] == change.before_files["a.py"] == before.encode()


def test_a_bug_in_a_moved_file_from_before_is_marked(tmp_path, git, monkeypatch, capsys):
    old = "def half(n):\n    return n // 2\n\n\ndef keep(n):\n    return n\n" * 3
    write(tmp_path, {"a.py": old, "b.py": old.replace("half", "third")})
    git("add", ".")
    git("commit", "-qm", "Start")
    git("mv", "a.py", "c.py")
    write(tmp_path, {"c.py": old + "\n\nNEW = 1\n"})
    git("mv", "b.py", "d.py")

    class Reviewer:
        def review(self, change, pressure, box):
            proof = "from c import half\nassert half(5) == 2.5"
            return reviewers.Review([{"line": 2, "problem": "Rounds.", "proof": proof}])

    monkeypatch.setattr(reviewers, "create", lambda *_, **__: Reviewer())
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    assert cli.main(command) == 1
    text = capsys.readouterr().out
    assert "This test also fails without your change" in text
    assert "Not asked, because the code only moved: d.py" in text


def test_a_move_that_breaks_the_import_is_a_finding(tmp_path, git, capsys):
    write(tmp_path, {"helper.py": "X = 1\n", "a.py": "import helper\n" + SHORT})
    git("add", ".")
    git("commit", "-qm", "Start")
    (tmp_path / "shop").mkdir()
    git("mv", "a.py", "shop/a.py")
    git("mv", "helper.py", "shop/__init__.py")
    command = ["--no-sandbox", "review", "silent", "--repo", str(tmp_path), "--base", "main"]
    assert cli.main(command) == 1
    assert (
        "shop/a.py: This change breaks the import: ModuleNotFoundError" in capsys.readouterr().out
    )


def test_the_files_are_counted_without_those_that_are_not_asked(tmp_path, git, capsys):
    write(tmp_path, {"a.py": "x = 1\n", "b.py": "x = 1\n", "c.py": "x = 1\n"})
    git("add", ".")
    git("commit", "-qm", "Start")
    write(tmp_path, {"a.py": "x = 2\n", "b.py": "x = 1  # same\n", "c.py": "x = 3\n"})
    command = ["--no-sandbox", "review", "silent", "--repo", str(tmp_path), "--base", "main"]
    assert cli.main(command) == 0
    assert capsys.readouterr().err == "Reviewing 1 of 2: a.py ...\nReviewing 2 of 2: c.py ...\n"


@pytest.mark.parametrize(
    ("errors", "status", "said"),
    [
        (["unusable answer", ""], 0, "Files reviewed: 1."),
        (["unusable answer", "unusable answer"], 2, "also not with --style plain"),
    ],
)
def test_an_unfinished_answer_is_asked_again_in_plain(
    tmp_path, git, monkeypatch, capsys, errors, status, said
):
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"a.py": "x = 1\n"})
    answers = iter(errors)

    def ask(self, change, pressure, box):
        return reviewers.Review(error=next(answers))

    monkeypatch.setattr(reviewers.Ollama, "review", ask)
    monkeypatch.setattr(reviewers.Ollama, "_entry", lambda self: {})
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "main"]
    assert cli.main(command) == status
    captured = capsys.readouterr()
    assert captured.err.count("Asking again with --style plain") == 1
    assert said in captured.out
    assert list(answers) == []


def test_plain_is_not_asked_twice():
    assert reviewers.Ollama("any").plain() is None
    other = reviewers.Ollama("any", "steps").plain()
    assert (other.style, other.name, other.model) == ("plain", "any", "any")
