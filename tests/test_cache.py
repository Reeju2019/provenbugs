"""The answers that review keeps, so that it asks the same question once."""

import json
import os
import threading
import time
from http.server import ThreadingHTTPServer

import pytest
from test_repo import git, write  # noqa: F401
from test_run import Model

from provenbugs import cli, reviewers
from provenbugs.cache import DAYS, Cache


@pytest.fixture
def model(monkeypatch):
    """A pretend Ollama. Returns the questions that it was asked and what it answers."""
    asked = []
    says = {"content": '{"findings": []}', "done_reason": "stop", "digest": "0123456789abcdef"}

    class Pretend(Model):
        def do_GET(self):
            self.answer({"models": [{"name": name, "digest": says["digest"]} for name in "ab"]})

        def do_POST(self):
            asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            message = {"content": says["content"]}
            self.answer({"message": message, "done_reason": says["done_reason"]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{server.server_port}")
    yield asked, says
    server.shutdown()
    server.server_close()


@pytest.fixture
def folder(tmp_path, git):  # noqa: F811
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"shop.py": "PRICE = 1\n"})
    return tmp_path


def review(folder, *options, model="a", paths=()):
    # Paths come before the options, or Python 3.11 does not take them.
    command = ["--no-sandbox", "review", f"ollama:{model}", *paths, "--repo", str(folder)]
    return cli.main([*command, "--base", "main", "--style", "plain", *options])


def test_the_same_change_is_asked_once(folder, model, capsys):
    asked, _ = model
    assert review(folder) == 0
    assert "before" not in capsys.readouterr().err
    assert review(folder) == 0
    captured = capsys.readouterr()
    assert len(asked) == 1
    assert "Used the answer that the model gave before. --fresh" in captured.err
    assert "Files reviewed: 1. Findings: 0." in captured.out


def test_what_changes_the_question_asks_again(folder, model, git):  # noqa: F811
    asked, says = model
    assert review(folder) == 0
    write(folder, {"shop.py": "PRICE = 2\n"})
    assert review(folder) == 0
    assert review(folder, model="b") == 0
    # The same name can stand for a newer model.
    says["digest"] = "fedcba9876543210"
    assert review(folder) == 0
    assert review(folder, "--fresh") == 0
    assert len(asked) == 5


def test_the_tests_of_an_old_answer_run_again(folder, model, capsys):
    asked, says = model
    proof = "from shop import PRICE\nassert PRICE == 2"
    finding = {"line": 1, "problem": "Too cheap.", "proof": proof}
    says["content"] = json.dumps({"findings": [finding]})
    write(folder, {"limits.py": "PRICE = 1\n", "shop.py": "from limits import PRICE\n"})
    only = str(folder / "shop.py")
    assert review(folder, paths=[only]) == 1
    write(folder, {"limits.py": "PRICE = 2\n"})
    assert review(folder, paths=[only]) == 0
    assert len(asked) == 1
    assert "Hidden, because their own test does not fail: 1." in capsys.readouterr().out


@pytest.mark.parametrize(
    ("key", "value"), [("content", "I think that"), ("done_reason", "length"), ("digest", "")]
)
def test_what_is_not_kept(folder, model, key, value):
    asked, says = model
    says[key] = value
    review(folder)
    review(folder)
    assert len(asked) == 2


def test_the_files_hold_answers_and_no_code(folder, model):
    review(folder)
    (path,) = (folder / ".git" / "provenbugs").iterdir()
    assert json.loads(path.read_text(encoding="utf-8")) == {"answer": '{"findings": []}'}


def test_a_damaged_file_is_asked_again(folder, model):
    asked, _ = model
    review(folder)
    (path,) = (folder / ".git" / "provenbugs").iterdir()
    path.write_text("{", encoding="utf-8")
    assert review(folder) == 0
    assert review(folder) == 0
    assert len(asked) == 2


def test_an_answer_that_cannot_be_kept_does_not_stop_the_review(folder, model, capsys):
    (folder / ".git" / "provenbugs").write_text("not a folder")
    assert review(folder) == 0
    captured = capsys.readouterr()
    assert "the answer could not be kept" in captured.err
    assert "Files reviewed: 1." in captured.out


def test_old_answers_are_deleted_and_nothing_else(tmp_path):
    cache = Cache(tmp_path)
    cache.put("build", {"old": True}, "old")
    cache.put("build", {"new": True}, "new")
    notes = tmp_path / "notes.json"
    notes.write_text("{}")
    long_ago = time.time() - (DAYS + 1) * 24 * 60 * 60
    for path in (cache._path("build", {"old": True}), notes):
        os.utime(path, (long_ago, long_ago))
    cache.forget_old()
    assert cache.get("build", {"old": True}) is None
    assert cache.get("build", {"new": True}) == "new"
    assert notes.exists()


def test_the_benchmark_asks_every_time():
    assert reviewers.create("ollama:a").cache is None
