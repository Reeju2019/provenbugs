"""review with more than one model."""

import json
import threading
from http.server import ThreadingHTTPServer

import pytest
from test_repo import git, write  # noqa: F401
from test_run import Model

from provenbugs import cli

CODE = "def half(n):\n    return n // 2\n\n\ndef twice(n):\n    return n + 2\n"
HALF = "from shop import half\nassert half(5) == 2.5"
HALF_AGAIN = "from shop import half\nassert half(3) == 1.5"
TWICE = "from shop import twice\nassert twice(5) == 10"


def found(*findings):
    keys = ("line", "problem", "proof")
    return json.dumps({"findings": [dict(zip(keys, f, strict=True)) for f in findings]})


@pytest.fixture
def pretend(monkeypatch):
    """Models "a" and "b". Returns who was asked about what, and what each of them says."""
    asked = []
    says = {
        "a": found((2, "Halves wrongly.", HALF)),
        "b": found((2, "Cuts off.", HALF_AGAIN), (6, "Adds.", TWICE)),
    }

    class Pretend(Model):
        def do_GET(self):
            self.answer({"models": [{"name": name, "digest": name * 12} for name in says]})

        def do_POST(self):
            question = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            text = question["messages"][0]["content"]
            name = question["model"]
            asked.append((name, "other.py" if "The file other.py" in text else "shop.py"))
            content = found() if "The file other.py" in text else says[name]
            self.answer({"message": {"content": content}, "done_reason": "stop"})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{server.server_port}")
    yield asked, says
    server.shutdown()
    server.server_close()


@pytest.fixture
def folder(tmp_path, git):  # noqa: F811
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"shop.py": CODE, "other.py": "x = 1\n"})
    return tmp_path


def review(folder, *options, models="ollama:a,ollama:b"):
    command = ["--no-sandbox", "review", models, "--repo", str(folder), "--base", "main"]
    return cli.main([*command, "--style", "plain", *options])


def test_each_model_reads_all_files_before_the_next_starts(folder, pretend, capsys):
    asked, _ = pretend
    assert review(folder) == 1
    files = ["other.py", "shop.py"]
    assert asked == [(name, file) for name in "ab" for file in files]
    assert "Reviewing 2 of 2 with b: shop.py" in capsys.readouterr().err


def test_a_bug_that_both_prove_is_shown_once(folder, pretend, capsys):
    assert review(folder) == 1
    text = capsys.readouterr().out
    assert "shop.py:2: Halves wrongly.\n  Found by a.\n" in text
    assert "shop.py:2: b found this too." in text
    assert "Cuts off." not in text
    assert "shop.py:6: Adds.\n  Found by b.\n" in text
    assert "Files reviewed: 2. Findings: 2." in text


def test_json_names_the_models(folder, pretend, capsys):
    review(folder, "--format", "json")
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [(f["line"], f["models"]) for f in findings] == [(2, ["a", "b"]), (6, ["b"])]


def test_one_model_is_not_named(folder, pretend, capsys):
    review(folder, "--format", "json", models="ollama:b")
    findings = json.loads(capsys.readouterr().out)["findings"]
    assert [f["line"] for f in findings] == [2, 6]
    assert all("models" not in f for f in findings)


def test_the_same_test_at_another_line_is_one_finding(folder, pretend, capsys):
    _, says = pretend
    says["b"] = found((1, "Halves wrongly too.", HALF))
    review(folder)
    assert "Findings: 1." in capsys.readouterr().out


def test_a_test_that_shows_nothing_takes_no_place(folder, pretend, capsys):
    _, says = pretend
    says["a"] = found((2, "Halves wrongly.", "from shop import half\nassert half(4) == 2"))
    review(folder)
    text = capsys.readouterr().out
    assert "shop.py:2: Cuts off.\n  Found by b." in text
    assert "found this too" not in text


@pytest.mark.parametrize("models", ["ollama:a,ollama:c", "ollama:a,ollama:a"])
def test_a_wrong_list_stops_before_the_first_question(folder, pretend, capsys, models):
    asked, _ = pretend
    assert review(folder, models=models) == 2
    said = "name each model once" if models.endswith("a") else "'c' is not available"
    assert said in capsys.readouterr().err
    assert asked == []


def test_the_file_that_one_model_could_not_read_is_named(folder, pretend, capsys):
    _, says = pretend
    says["b"] = "I think that"
    assert review(folder) == 2
    text = capsys.readouterr().out
    assert "Not reviewed: shop.py: b: the model did not finish its answer" in text
    assert "Files reviewed: 2." in text


def test_pyproject_can_name_two_models(folder, pretend):
    asked, _ = pretend
    write(folder, {"pyproject.toml": '[tool.provenbugs]\nmodel = "ollama:a,ollama:b"\n'})
    command = ["--no-sandbox", "review", "--repo", str(folder), "--base", "main"]
    assert cli.main(command) == 1
    assert {name for name, _ in asked} == {"a", "b"}
