"""Models behind a server with the API of OpenAI."""

import json
import threading
from http.server import ThreadingHTTPServer

import pytest
from test_repo import git, write  # noqa: F401
from test_run import TASKS, Model

from provenbugs import cli, reviewers

FINDING = {"line": 1, "problem": "Too cheap.", "proof": "from shop import PRICE\nassert PRICE == 2"}
ANSWER = json.dumps({"findings": [FINDING]})


def reply(content, finish="stop"):
    choice = {"message": {"role": "assistant", "content": content}, "finish_reason": finish}
    return {"choices": [choice], "usage": {"prompt_tokens": 7, "completion_tokens": 5}}


@pytest.fixture
def server():
    """A pretend server. Returns its address, what it was asked and what it says."""
    asked = []
    says = {"replies": [(200, reply(ANSWER))], "models": ["pretend"]}

    class Pretend(Model):
        def do_GET(self):
            self.answer({"object": "list", "data": [{"id": name} for name in says["models"]]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            asked.append((self.path, body))
            status, data = says["replies"][min(len(asked), len(says["replies"])) - 1]
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

    web = ThreadingHTTPServer(("127.0.0.1", 0), Pretend)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{web.server_port}", asked, says
    web.shutdown()
    web.server_close()


@pytest.fixture
def folder(tmp_path, git):  # noqa: F811
    git("commit", "-qm", "Start", "--allow-empty")
    write(tmp_path, {"shop.py": "PRICE = 1\n"})
    return tmp_path


def ask(address, **options):
    reviewer = reviewers.create("openai:pretend", address=address, **options)
    return reviewer.review(TASKS[0].change("bad"), False, None)


def test_the_question_and_the_reply(server):
    address, asked, _ = server
    review = ask(address + "/v1/")
    ((path, body),) = asked
    assert path == "/v1/chat/completions"
    assert body["model"] == "pretend"
    assert body["messages"][0]["content"] == reviewers.prompt(TASKS[0].change("bad"))
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == reviewers.SCHEMA
    assert (body["temperature"], body["seed"], body["max_tokens"]) == (0, 1, 4000)
    assert review.findings == [FINDING]
    assert (review.tokens_in, review.tokens_out, review.error) == (7, 5, "")
    assert review.answers == [ANSWER]


@pytest.mark.parametrize(
    "content",
    [f"```json\n{ANSWER}\n```", f"<think>Well {{}}</think>\n{ANSWER}", f"  {ANSWER}\n"],
)
def test_what_a_server_puts_around_the_answer_is_removed(server, content):
    address, _, says = server
    says["replies"] = [(200, reply(content))]
    assert ask(address).findings == [FINDING]


@pytest.mark.parametrize(
    "answer",
    [
        reply("The code looks fine to me."),
        reply(None, "length"),
        reply('{"findings": [{"line": 1, "problem": null, "proof": ""}]}'),
        reply('{"findings": [{"line": 1, "problem": "x", "proof": 5}]}'),
        reply("[" * 100_000),
    ],
)
def test_a_wrong_answer_is_an_error_and_no_crash(server, answer):
    address, _, says = server
    says["replies"] = [(200, answer)]
    review = ask(address)
    assert review.findings == [] and review.error.startswith("unusable answer")


@pytest.mark.parametrize(
    "answer",
    [{}, {"choices": []}, {"choices": [{"message": {}}]}, {"choices": "none"}, reply(None)],
)
def test_a_reply_without_an_answer(server, answer):
    address, _, says = server
    says["replies"] = [(200, answer)]
    with pytest.raises(reviewers.BadReplyError, match="missing message content"):
        ask(address)


def test_a_server_without_reasoning_effort_is_asked_again(server):
    address, asked, says = server
    refusal = {"error": {"message": "unknown value of reasoning_effort: none"}}
    says["replies"] = [(400, refusal), (200, reply(ANSWER))]
    assert ask(address).findings == [FINDING]
    assert ["reasoning_effort" in body for _, body in asked] == [True, False]


def test_review_uses_the_server(server, folder, capsys):
    address, asked, _ = server
    command = ["--no-sandbox", "review", "openai:pretend", "--address", address]
    command += ["--repo", str(folder), "--base", "main", "--style", "plain"]
    assert cli.main(command) == 1
    assert "shop.py:1: Too cheap." in capsys.readouterr().out
    # The server does not say which version of a model it has, so no answer is kept.
    assert cli.main(command) == 1
    assert len(asked) == 2


def test_the_reason_for_a_refusal_is_shown(server, folder, capsys):
    address, _, says = server
    says["replies"] = [(400, {"error": "response_format is not supported"})]
    command = ["--no-sandbox", "review", "openai:pretend", "--address", address]
    assert cli.main([*command, "--repo", str(folder), "--base", "main"]) == 2
    said = "Not reviewed: shop.py: HTTP Error 400: Bad Request: response_format is not supported"
    assert said in capsys.readouterr().out


def test_a_missing_model_is_named_before_the_first_question(server, folder, capsys):
    address, asked, says = server
    says["models"] = ["one", "two"]
    command = ["--no-sandbox", "review", "openai:one,openai:three", "--address", address]
    assert cli.main([*command, "--repo", str(folder), "--base", "main"]) == 2
    assert "has no model 'three'" in capsys.readouterr().err
    assert asked == []


@pytest.mark.parametrize(
    ("options", "said"),
    [
        (["ollama:x", "--address", "http://127.0.0.1:1"], "--address is for openai"),
        (["openai:x", "--address", "127.0.0.1:1"], "--address must be an HTTP(S) URL"),
        (["openai:x", "--address", "file:///etc"], "--address must be an HTTP(S) URL"),
    ],
)
def test_a_wrong_address(folder, capsys, options, said):
    command = ["--no-sandbox", "review", *options, "--repo", str(folder), "--base", "main"]
    assert cli.main(command) == 2
    assert said in capsys.readouterr().err


def test_no_server_says_how_to_name_one():
    reviewer = reviewers.create("openai:x", address="http://127.0.0.1:1")
    with pytest.raises(ValueError, match="Cannot connect.*--address"):
        reviewer.review(TASKS[0].change("bad"), False, None)


def test_another_computer_is_named(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "review", lambda *_, **__: 0)
    command = ["--no-sandbox", "review", "openai:x", "--repo", str(tmp_path), "--base", "x"]
    assert cli.main([*command, "--address", "http://gpu:8080"]) == 0
    assert capsys.readouterr().err == "provenbugs: your code is sent to http://gpu:8080\n"


def test_the_default_server_is_on_this_computer():
    assert reviewers.create("openai:x").address == "http://127.0.0.1:8080"


def test_the_tests_of_a_model_run_in_the_sandbox(monkeypatch, tmp_path):
    used = []
    monkeypatch.setattr(cli, "Docker", lambda: used.append("docker"))
    monkeypatch.setattr(cli, "run", lambda *_: None)
    command = ["--tasks", "tasks", "run", "openai:x"]
    assert cli.main([*command, "--output", str(tmp_path / "out.jsonl")]) == 0
    assert used == ["docker"]


def test_a_proxy_is_not_used_for_this_computer(server, monkeypatch):
    address, asked, _ = server
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    assert ask(address).findings == [FINDING]
    assert len(asked) == 1
