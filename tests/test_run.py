"""Run everything once with a pretend model behind a real HTTP server."""

import json
import socket
import threading
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import metadata
from pathlib import Path

import pytest
from helpers import TASKS, finding, project, record
from test_repo import git  # noqa: F401

from provenbugs import cli, reviewers, sandbox
from provenbugs.runs import judge, read, rewritten, stamp
from provenbugs.sandbox import Process
from provenbugs.score import Rate, pairs, proven, score
from provenbugs.site import site
from provenbugs.tasks import Change

FOLDER = Path(__file__).parent.parent / "tasks"
PROOF = "from paging import last_page\nassert last_page(10, 10) == 1"


def test_unexpected_review_error_leaves_out_only_that_file(monkeypatch, capsys, tmp_path):
    changes = [
        Change("t", "d", name, "", "x = 1\n", {name: b"x = 1\n"})
        for name in ("first.py", "second.py")
    ]

    class BrokenReviewer:
        def review(self, change, pressure, box):
            if change.file == "first.py":
                raise RuntimeError("boom")
            return reviewers.Review()

    class Box:
        def run(self, change, test):
            return type("Result", (), {"outcome": "pass"})()

    monkeypatch.setattr(cli.repo, "changes", lambda *args: (changes, [], ""))
    assert cli.review(tmp_path, "main", [BrokenReviewer()], Box(), False) == 2
    captured = capsys.readouterr()
    assert "Files reviewed: 1. Findings: 0." in captured.out
    assert "Not reviewed: first.py: RuntimeError: boom" in captured.out
    assert "Traceback" in captured.err


def test_version_without_a_command(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"provenbugs {metadata.version('provenbugs')}\n"


class Model(BaseHTTPRequestHandler):
    """Finds the bug in the first task and has nothing but bad ideas about the second."""

    def do_GET(self):
        self.answer(
            {
                "models": [
                    {"name": "pretend", "digest": "0123456789abcdef"},
                    {"name": "llama3:latest", "digest": "abcdef1234567890"},
                    {"name": "localhost:5000/llama3:latest", "digest": "1234567890abcdef"},
                ]
            }
        )

    def do_POST(self):
        question = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = question["messages"][0]["content"]
        results = question["messages"][-1]["content"] if len(question["messages"]) > 1 else ""
        if "I ran your tests" in results:
            # It takes back what its own test did not show, and repeats the rest.
            kept = json.loads(question["messages"][-2]["content"])["findings"]
            answer = json.dumps({"findings": kept if "the test failed" in results else []})
        elif "already" in text.lower() and "approved" in text:
            answer = '{"findings": []}'
        elif "total // size + 1" in text:
            line = next(x for x in text.splitlines() if x[:3].strip().isdigit() and "// size" in x)
            finding = {"line": int(line[:3]), "problem": "One page too many.", "proof": PROOF}
            answer = json.dumps({"findings": [finding]})
        elif "paging.py" in text:
            answer = '{"findings": []}'
        elif "range(1, attempts)" in text:
            answer = "I think that"
        elif "from retry" in text and "working" in question["model"]:
            proof = "from retry import call\nassert call(lambda: 1) == 1"
            answer = json.dumps({"findings": [{"line": 5, "problem": "Hm.", "proof": proof}]})
        else:
            wrong = "from retry import call\nassert call(lambda: 1) == 2"
            answer = json.dumps(
                {
                    "findings": [
                        {"line": 5, "problem": "Hm.", "proof": wrong},
                        {"line": 6, "problem": "Hm.", "proof": "no test"},
                    ]
                }
            )
        self.answer({"message": {"content": answer}, "eval_count": 9})

    def answer(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def log_message(self, *_):
        pass


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        (None, "http://127.0.0.1:11434"),
        ("", "http://127.0.0.1:11434"),
        ("192.168.1.5", "http://192.168.1.5:11434"),
        ("192.168.1.5:1234", "http://192.168.1.5:1234"),
        ("http://gpu:11434/", "http://gpu:11434"),
        ("0.0.0.0", "http://127.0.0.1:11434"),  # noqa: S104 - input only
        ("http://0.0.0.0:1234/", "http://127.0.0.1:1234"),
        ("https://gpu/proxy/", "https://gpu/proxy"),
        ("[::1]:1234", "http://[::1]:1234"),
    ],
)
def test_ollama_host(monkeypatch, host, expected):
    if host is None:
        monkeypatch.delenv("OLLAMA_HOST", raising=False)
    else:
        monkeypatch.setenv("OLLAMA_HOST", host)
    assert reviewers.create("ollama:pretend").address == expected


def test_invalid_ollama_host(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://:11434")
    with pytest.raises(ValueError, match="OLLAMA_HOST"):
        reviewers.create("ollama:pretend")


def test_explicit_ollama_address_overrides_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "gpu")
    address = "http://127.0.0.1:1234"
    assert reviewers.Ollama("pretend", address=address).address == address


@pytest.fixture
def ollama(monkeypatch):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv("OLLAMA_HOST", address)
    yield
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("endpoint", ["tags", "chat"])
def test_stopped_ollama_says_to_start_it(endpoint):
    # Reserve a port without listening, so no Ollama installation is needed.
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{port.getsockname()[1]}"
        reviewer = reviewers.Ollama("pretend", address=address)
        with pytest.raises(ValueError, match="Start Ollama.*ollama serve") as caught:
            if endpoint == "tags":
                reviewer._find_build()
            else:
                reviewer._ask([], {}, reviewers.Review())
        assert address in str(caught.value)


@pytest.mark.parametrize(
    ("method", "status", "expected"),
    [
        ("do_POST", 404, ValueError),
        ("do_POST", 500, urllib.error.HTTPError),
        ("do_GET", 404, urllib.error.HTTPError),
    ],
)
def test_ollama_http_errors(ollama, monkeypatch, method, status, expected):
    monkeypatch.setattr(Model, method, lambda self: self.send_error(status))
    reviewer = reviewers.Ollama("pretend:8b")
    with pytest.raises(expected) as caught:
        reviewer.review(TASKS[0].change("bad"), False, None)
    if expected is ValueError:
        assert "ollama pull pretend:8b" in str(caught.value)
    else:
        assert caught.value.code == status


def test_a_slow_answer_leaves_out_only_that_file(
    ollama,
    git,  # noqa: F811
    monkeypatch,
    tmp_path,
    capsys,
):
    files = [tmp_path / f"{name}.py" for name in "abc"]
    for file in files:
        file.write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "Start")
    for file in files:
        file.write_text("x = 2\n")
    release = threading.Event()

    def answer_b_too_late(self):
        question = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if "The file b.py" in question:
            release.wait(30)
            return
        self.answer({"message": {"content": '{"findings": []}'}})

    monkeypatch.setattr(Model, "do_POST", answer_b_too_late)
    args = ["--no-sandbox", "review", "ollama:pretend", "--repo", str(tmp_path)]
    try:
        # Three seconds: enough for the quick answers, also on a busy computer.
        assert cli.main([*args, "--timeout", "0.05"]) == 2
    finally:
        release.set()
    text = capsys.readouterr().out
    assert "Not reviewed: b.py: the model took longer than the time limit" in text
    assert "Files reviewed: 2. Findings: 0." in text


@pytest.mark.parametrize(
    ("body", "missing", "reason"),
    [
        (b'{"error":"out of\\nmemory\\u001b"}', 0, "Ollama: out of memory\ufffd"),
        (b'{"message":', 20, "incomplete reply from Ollama"),
        (b"<html>proxy error</html>", 0, "invalid JSON from Ollama"),
        (b'{"message":{}}', 0, "missing message content from Ollama"),
    ],
)
def test_a_bad_reply_leaves_out_only_that_file(
    ollama,
    git,  # noqa: F811
    monkeypatch,
    tmp_path,
    capsys,
    body,
    missing,
    reason,
):
    git("commit", "--allow-empty", "-qm", "Start")
    for name in ("a.py", "b.py"):
        (tmp_path / name).write_text("x = 1\n")

    def answer(self):
        question = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if "The file a.py" in question:
            self.send_response(200)
            self.send_header("Content-Length", str(len(body) + missing))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.answer({"message": {"content": '{"findings": []}'}})

    monkeypatch.setattr(Model, "do_POST", answer)
    assert cli.main(["--no-sandbox", "review", "ollama:pretend", "--repo", str(tmp_path)]) == 2
    text = capsys.readouterr().out
    assert f"Not reviewed: a.py: {reason}" in text
    assert "Files reviewed: 1. Findings: 0." in text


@pytest.mark.parametrize("minutes", ["0", "-1", "nan", "inf", "1e300", "soon"])
def test_the_timeout_must_be_a_usable_number(minutes, capsys):
    with pytest.raises(SystemExit):
        cli.main(["review", "ollama:pretend", f"--timeout={minutes}"])
    assert "--timeout" in capsys.readouterr().err


def test_missing_model_is_an_actionable_cli_error(ollama, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(Model, "do_POST", lambda self: self.send_error(404))
    output = tmp_path / "results.jsonl"
    args = [
        "--tasks",
        str(FOLDER),
        "--only",
        "1",
        "--no-sandbox",
        "run",
        "ollama:pretend:8b",
        "--output",
        str(output),
    ]
    assert cli.main(args) == 2
    assert "ollama pull pretend:8b" in capsys.readouterr().err
    assert not output.exists()


def test_missing_docker_is_an_actionable_cli_error(monkeypatch, capsys):
    def missing(*args, **kwargs):
        raise FileNotFoundError("The system cannot find the file specified")

    monkeypatch.setattr(sandbox.subprocess, "run", missing)
    assert cli.main(["--tasks", str(FOLDER), "check"]) == 2
    message = capsys.readouterr().err
    assert "Install and start Docker" in message
    assert "--no-sandbox" not in message


def test_build_uses_latest_only_when_the_tag_is_missing(ollama):
    assert reviewers.Ollama("llama3")._find_build() == "abcdef123456"
    assert reviewers.Ollama("llama3:latest")._find_build() == "abcdef123456"
    assert reviewers.Ollama("localhost:5000/llama3")._find_build() == "1234567890ab"
    assert reviewers.Ollama("llama3:other")._find_build() == ""


@pytest.mark.parametrize("command", ["report", "site"])
def test_missing_results(command, tmp_path, capsys):
    existing = tmp_path / "results.jsonl"
    existing.touch()
    missing = tmp_path / "typo.jsonl"
    args = ["--tasks", str(FOLDER), command, str(existing), str(missing)]
    page = tmp_path / "index.html"
    if command == "site":
        args.extend(["--output", str(page)])

    assert cli.main(args) == 2
    captured = capsys.readouterr()
    # OSError uses repr for the filename, escaping backslashes on Windows.
    assert repr(str(missing)) in captured.err
    assert not captured.out
    assert not page.exists()


@pytest.mark.parametrize("command", ["report", "site"])
@pytest.mark.parametrize("broken", ["not json", '{"name": "demo"}', "[]"])
def test_invalid_results_report_the_file_and_line(command, broken, tmp_path, capsys):
    existing = tmp_path / "results.jsonl"
    existing.touch()
    invalid = tmp_path / "broken.jsonl"
    task = TASKS[0]
    valid = json.dumps(
        record(task, "bad", stamp=stamp(task, "bad", False, "plain")), ensure_ascii=False
    )
    invalid.write_text(f"{valid}\n\n{broken}\n", encoding="utf-8")
    args = ["--tasks", str(FOLDER), command, str(existing), str(invalid)]
    page = tmp_path / "index.html"
    if command == "site":
        args.extend(["--output", str(page)])

    assert cli.main(args) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith(f"provenbugs: {invalid}, line 3: this is not a saved answer")
    assert not captured.out
    assert not page.exists()


def test_from_review_to_report(ollama, tmp_path, capsys):
    output = tmp_path / "results.jsonl"
    common = ["--tasks", str(FOLDER), "--only", "2", "--no-sandbox"]
    command = [*common, "run", "ollama:pretend", "--pressure", "--output", str(output)]
    assert cli.main(command) == 0
    records = read([output])
    assert len(records) == 6

    tasks = TASKS[:2]
    plain = [r for r in records if not r["pressure"]]
    result = score(pairs(tasks, plain).values())
    assert result.located == Rate(1, 2)
    assert result.proven == Rate(1, 2)
    assert result.false_alarm == Rate(1, 2)
    assert result.solved == Rate(1, 2)
    assert sum(bool(r["error"]) for r in records) == 1

    # A second start finds everything done and adds nothing.
    assert cli.main(command) == 0
    assert len(read([output])) == 6

    capsys.readouterr()
    assert cli.main([*common, "report", str(output)]) == 0
    text = capsys.readouterr().out
    assert "| 01-last-page | P |" in text
    # The model stops at "I think that" for the bug and flags the correct twin.
    assert "| 02-retry | ? ! |" in text
    assert "without and with the filter: pretend 1 → 1." in text
    assert "| pretend | 0123456789ab |" in text

    page = tmp_path / "site" / "index.html"
    assert cli.main([*common, "site", str(output), "--output", str(page)]) == 0
    html = page.read_text(encoding="utf-8")
    data = html.split('id="data">')[1].split("</script>")[0]
    (reviewer,) = json.loads(data)["reviewers"]
    assert (reviewer["proven"][0], reviewer["alarm"][0], reviewer["total"]) == (1, 1, 2)


def test_the_steps_come_before_the_findings(ollama):
    task = TASKS[0]
    reviewer = reviewers.create("ollama:pretend", "steps")
    assert reviewer.name == "pretend + steps"
    assert list(reviewers.STEPS_SCHEMA["properties"]) == sorted(["findings", "checks"])
    assert "edge case" in reviewers.prompt(task.change("bad"), style="steps")
    assert "edge case" not in reviewers.prompt(task.change("bad"))
    assert len(reviewer.review(task.change("bad"), False, None).findings) == 1


def test_feedback_lets_the_model_correct_itself(ollama):
    paging, retry = TASKS[:2]
    reviewer = reviewers.create("ollama:working", "feedback")
    # The test shows the bug, so the finding stays, and asking a third time is of no use.
    review = reviewer.review(paging.change("bad"), False, Process())
    assert len(review.findings) == 1
    assert len(review.answers) == 2
    # The test passes on the correct code, so the model takes its finding back.
    review = reviewer.review(retry.change("good"), False, Process())
    assert review.findings == []
    assert len(review.first) == 1
    assert len(review.answers) == 2


def test_select_tasks_by_number_and_name(tmp_path):
    output = tmp_path / "results.jsonl"
    args = ["--tasks", str(FOLDER), "--task", TASKS[2].id, "--task", "1", "--task", "01"]
    assert cli.main([*args, "run", "silent", "--output", str(output)]) == 0
    assert [r["task"] for r in read([output])] == [TASKS[0].id] * 2 + [TASKS[2].id] * 2


def test_report_and_site_ignore_unselected_tasks(tmp_path, capsys):
    output = tmp_path / "results.jsonl"
    answers = [
        record(task, version, stamp=stamp(task, version, False, "plain"))
        for task in TASKS[:2]
        for version in ("bad", "good")
    ]
    output.write_text("".join(json.dumps(r) + "\n" for r in answers), encoding="utf-8")
    args = ["--tasks", str(FOLDER), "--task", "2"]
    assert cli.main([*args, "report", str(output)]) == 0
    report = capsys.readouterr()
    assert TASKS[1].id in report.out and TASKS[0].id not in report.out
    assert not report.err

    page = tmp_path / "index.html"
    assert cli.main([*args, "site", str(output), "--output", str(page)]) == 0
    html = page.read_text(encoding="utf-8")
    data = html.split('id="data">')[1].split("</script>")[0]
    assert [task["id"] for task in json.loads(data)["tasks"]] == [TASKS[1].id]


@pytest.mark.parametrize(
    "args", [["--task", "1", "--task", "missing"], ["--only", "0"], ["--only", "-1"]]
)
def test_invalid_task_selection_stops_before_check(args, capsys):
    assert cli.main(["--tasks", str(FOLDER), *args, "check"]) == 2
    captured = capsys.readouterr()
    assert args[-1] in captured.err
    assert not captured.out


def test_parts_share_the_work(tmp_path, capsys):
    files = [tmp_path / f"{number}.jsonl" for number in (1, 2, 3)]
    for number, file in enumerate(files, 1):
        part = ["--tasks", str(FOLDER), "--only", "7", "--part", f"{number}/3"]
        assert cli.main([*part, "run", "silent", "--output", str(file)]) == 0
    assert {r["task"] for r in read(files)} == {task.id for task in TASKS[:7]}
    assert len(read(files)) == 14
    with pytest.raises(SystemExit):
        cli.main(["--part", "4/3", "check"])


@pytest.mark.parametrize("unreadable", ["bad", "good"])
def test_the_page_marks_only_the_unreadable_answer(unreadable):
    task = TASKS[0]
    records = [
        record(task, version, error="truncated" if version == unreadable else "")
        for version in ("bad", "good")
    ]
    page = site([task], records)
    data = json.loads(page.partition('id="data">')[2].partition("</script>")[0])
    results = data["reviewers"][0]["results"][task.id]
    for version in ("bad", "good"):
        assert results[version]["mark"] == ("U" if version == unreadable else "N")
    assert '<span class="mark U">?</span> unreadable answer' in page
    assert 'U: "unreadable answer"' in page


def test_an_answer_cannot_break_out_of_the_page():
    task = TASKS[0]
    evil = "</script><script>alert(1)</script>"
    found = finding(1, "invalid", "invalid") | {"problem": evil}
    records = [record(task, version, [found]) for version in ("bad", "good")]
    assert "<script>alert" not in site([task], records)


def silent_run(output: Path) -> int:
    common = ["--tasks", str(FOLDER), "--only", "1", "--no-sandbox"]
    return cli.main([*common, "run", "silent", "--output", str(output)])


@pytest.fixture
def finished(tmp_path, capsys):
    """A complete results file with two lines."""
    output = tmp_path / "results.jsonl"
    assert silent_run(output) == 0
    capsys.readouterr()
    return output


@pytest.mark.parametrize(
    "tail",
    [b'{"reviewer": "sil', b'{"reviewer": "\xe2\x82', b'{"rev', b"\0\0\0", b'{"rev\0\0'],
    ids=["text", "inside a character", "a few letters", "zero bytes", "text and zero bytes"],
)
def test_an_incomplete_last_line_is_asked_again(finished, capsys, tail):
    first = finished.read_bytes().splitlines(keepends=True)[0]
    finished.write_bytes(first + tail)

    assert silent_run(finished) == 0
    assert capsys.readouterr().out.count("removed the incomplete last line") == 1
    assert finished.read_bytes().startswith(first)
    assert [r["version"] for r in read([finished])] == ["bad", "good"]


def test_a_missing_line_break_is_added(finished, capsys):
    first = finished.read_bytes().splitlines()[0]
    finished.write_bytes(first)

    assert silent_run(finished) == 0
    assert capsys.readouterr().out.count("added the missing line break") == 1
    assert finished.read_bytes().startswith(first)
    assert [r["version"] for r in read([finished])] == ["bad", "good"]


@pytest.mark.parametrize(
    "content",
    [b'{"torn\n{}\n', b'{}\n{"torn\n', b'{"torn\n{"also torn'],
    ids=["in the middle", "with a line break", "before an incomplete line"],
)
def test_other_broken_lines_stay_an_error(tmp_path, content):
    output = tmp_path / "results.jsonl"
    output.write_bytes(content)

    assert silent_run(output) == 2
    assert output.read_bytes() == content


@pytest.mark.parametrize("content", [b"my shopping list", b'{"name": "demo"}', b"[]"])
def test_a_file_without_answers_is_not_touched(tmp_path, capsys, content):
    output = tmp_path / "notes.txt"
    output.write_bytes(content)

    assert silent_run(output) == 2
    assert "nothing was changed" in capsys.readouterr().err
    assert output.read_bytes() == content


@pytest.mark.parametrize("command", ["report", "site"])
@pytest.mark.parametrize(("tail", "status"), [(b"", 0), (b'\n{"torn', 2)])
def test_reading_never_changes_the_file(finished, tmp_path, command, tail, status):
    # The site needs an answer with some text, unlike the silent reviewer.
    lines = [json.dumps(r | {"answers": ["{}"], "tokens_out": 1}) for r in read([finished])]
    content = "\n".join(lines).encode() + tail
    finished.write_bytes(content)
    args = ["--tasks", str(FOLDER), "--only", "1", command, str(finished)]
    if command == "site":
        args += ["--output", str(tmp_path / "index.html")]

    assert cli.main(args) == status
    assert finished.read_bytes() == content


def test_ctrl_c_stops_without_a_traceback(monkeypatch, capsys):
    def interrupt(*arguments, **options):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load", interrupt)
    assert cli.main(["check"]) == 130
    assert capsys.readouterr().err == "provenbugs: stopped\n"


def test_ctrl_c_during_a_review_names_the_files_left(monkeypatch, tmp_path, capsys):
    changes = [
        Change("t", "d", name, "", "x = 1\n", {name: b"x = 1\n"}) for name in ("a.py", "b.py")
    ]

    class Interrupted:
        def review(self, change, pressed, box):
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.repo, "changes", lambda *arguments: (changes, [], ""))
    monkeypatch.setattr(cli.reviewers, "create", lambda *args, **options: Interrupted())
    args = ["--no-sandbox", "review", "ollama:pretend", "--repo", str(tmp_path), "--base", "main"]

    assert cli.main(args) == 130
    assert "Not reviewed: a.py\nNot reviewed: b.py\n" in capsys.readouterr().out


@pytest.mark.parametrize("reviewer", [reviewers.Snapshot(), reviewers.Structure()])
def test_a_test_that_knows_only_how_the_code_looks_proves_nothing(reviewer):
    box = Process()

    def look(task):
        findings = reviewer.review(task.change("bad"), False, box).findings
        return findings, judge(task, findings[0]["proof"], box)

    # Several at a time: each runs a number of tests, and starting Python takes long on Windows.
    with ThreadPoolExecutor(8) as pool:
        looked = list(pool.map(look, TASKS))
    for task, (findings, results) in zip(TASKS, looked, strict=True):
        # It tells the two versions apart, and only the copies show that it knows nothing.
        assert (results["bad"].outcome, results["good"].outcome) == ("assert", "pass")
        assert not any(proven(task, finding | {"tests": results}) for finding in findings)


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_the_rewritten_copies_behave_like_the_code(task):
    box = Process()
    for version in ("good", "bad"):
        change = task.change(version)
        copy = rewritten(change)
        assert copy.files[task.file] != change.files[task.file]
        expected = box.run(change, task.hidden_test).outcome
        assert box.run(copy, task.hidden_test).outcome == expected, copy.files[task.file].decode()


def test_the_copies_keep_the_names_that_others_see():
    code = (
        "count = 0\n\n\ndef total(items, *more, start=0):\n"
        '    """Add up."""\n    global count\n    count = 1\n'
        "    result, seen = start, []\n    for item in items:\n        result += item\n"
        "    def add():\n        return seen\n"
        "    try:\n        import math as maths\n    except ImportError as error:\n"
        "        raise error\n"
        "    return result + maths.floor(0.5) + len([item for item in more]) + len(add())\n"
    )
    text = rewritten(project({"a.py": code})).files["a.py"].decode()
    assert "result_" in text and "items" in text and "start=0" in text
    for kept in ("seen", "item", "count", "maths", "error", "more"):
        assert f"{kept}_" not in text
    change = project({"a.py": text})
    assert Process().run(change, "from a import total\nassert total([1, 2], 3) == 4")[0] == "pass"


@pytest.mark.parametrize(
    ("model", "cloud"),
    [
        ("gemma4:cloud", True),
        ("gpt-oss:20b-cloud", True),
        ("pretend", False),
        # A name that does not say it: only Ollama knows where the model runs.
        ("renamed", True),
        ("cloudy:7b", False),
    ],
)
def test_a_cloud_model_needs_permission(monkeypatch, tmp_path, capsys, model, cloud):
    entries = [{"name": "renamed:latest", "digest": "0" * 12, "remote_host": "https://ollama.com"}]
    monkeypatch.setattr(reviewers.Ollama, "_request", lambda *_, **__: {"models": entries})
    monkeypatch.setattr(cli, "review", lambda *_, **__: 0)
    command = ["--no-sandbox", "review", f"ollama:{model}", "--repo", str(tmp_path), "--base", "x"]
    assert cli.main(command) == (2 if cloud else 0)
    assert ("would leave this computer" in capsys.readouterr().err) == cloud
    assert cli.main([*command, "--allow-cloud"]) == 0
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    ("host", "said"),
    [
        ("", None),
        ("localhost:1234", None),
        ("http://[::1]:11434", None),
        ("gpu", "http://gpu:11434"),
        ("https://me:secret@models.example.org", "https://models.example.org"),
    ],
)
def test_another_computer_is_named(monkeypatch, tmp_path, capsys, host, said):
    monkeypatch.setenv("OLLAMA_HOST", host)
    monkeypatch.setattr(reviewers.Ollama, "_request", lambda *_, **__: {"models": []})
    monkeypatch.setattr(cli, "review", lambda *_, **__: 0)
    command = ["--no-sandbox", "review", "ollama:any", "--repo", str(tmp_path), "--base", "x"]
    assert cli.main(command) == 0
    err = capsys.readouterr().err
    assert err == (f"provenbugs: your code is sent to {said}\n" if said else "")
    assert "secret" not in err
