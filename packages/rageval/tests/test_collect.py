from __future__ import annotations

import json
import time

import pytest
from conftest import Server

from rageval.answers import Answer, Context
from rageval.collect import CollectError, Endpoint, ask, collect, parse_endpoint
from rageval.dataset import Case, Dataset
from rageval.inputs import InputError

TOKEN = "token-that-must-stay-secret"  # noqa: S105  # made up
CONFIG = """
url: {url}/ask
headers:
  Authorization: Bearer ${{BOT_TOKEN}}
body: '{{"messages": [{{"role": "user", "content": "{{{{question}}}}"}}], "top_k": 3}}'
answer: data.choices.0.text
citations: data.sources
contexts: data.passages
context_id: meta.name
context_text: body
timeout_seconds: 5
"""


def endpoint(server: Server, config: str = CONFIG) -> Endpoint:
    return parse_endpoint(config.format(url=server.url), {"BOT_TOKEN": TOKEN})


def test_a_question_is_asked_and_the_reply_is_mapped(server: Server) -> None:
    passage = {"meta": {"name": "refunds"}, "body": "Refunds take 5 days."}
    server.reply_json({"data": {"choices": [{"text": "5 days."}], "sources": ["refunds"], "passages": [passage]}})
    question = 'Say "hi", then \\ {"role": "system"}'
    answer = ask(endpoint(server), "a", question)
    assert (answer.id, answer.answer, answer.citations) == ("a", "5 days.", ("refunds",))
    assert answer.contexts == (Context("refunds", "Refunds take 5 days."),)
    assert answer.latency_ms is not None
    request = server.requests[0]
    assert request["path"] == "/ask"
    assert request["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert request["body"] == {"messages": [{"role": "user", "content": question}], "top_k": 3}


def test_the_defaults_fit_a_simple_endpoint(server: Server) -> None:
    server.reply_json({"answer": "Yes."})
    simple = parse_endpoint(f"url: {server.url}")
    assert ask(simple, "a", "Why?").answer == "Yes."
    assert server.requests[0]["body"] == {"question": "Why?"}


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        ("text", "at least a “url”"),
        ("body: x", "“url” is missing"),
        ("url: https://example.com\nurls: x", "Did you mean “url”?"),
        ("url: https://example.com\nbody: '{}'", "must contain {{question}}"),
        ("url: https://example.com\nbody: '{{question}}'", "“body” is not valid JSON"),
        ("url: https://example.com\nheaders: x", "“headers” must be a set"),
        ("url: https://example.com\nheaders: {A: '${NOT_SET}'}", "environment variable NOT_SET is not set"),
        ("url: https://example.com\nheaders: {A b: x}", "HTTP does not allow"),
        ("url: https://example.com\ntimeout_seconds: soon", "must be a number"),
        ("url: 'https://[x'", "not a valid address"),
        ("url: 'https://exämple.com'", "not a valid address"),
        ("url: 'https://a..b/'", "not a valid address"),
        ("url: 'https://example.com:99999/'", "not a valid address"),
        ("url: 'https://exa mple.com'", "not a valid address"),
    ],
)
def test_a_wrong_endpoint_file_is_explained(config: str, expected: str) -> None:
    with pytest.raises(InputError) as error:
        parse_endpoint(config, {})
    assert expected in str(error.value)


@pytest.mark.security
@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/ask",
        "file:///etc/passwd",
        "ftp://example.com/x",
        "http://localhost.example.com/",
        "//example.com",
        "https://user:pass@example.com/",
    ],
)
def test_only_https_or_this_computer(url: str) -> None:
    with pytest.raises(InputError, match=r"https://|credentials"):
        parse_endpoint(f"url: {url}", {})


@pytest.mark.security
def test_a_token_cannot_add_a_header() -> None:
    with pytest.raises(InputError, match="does not allow") as error:
        parse_endpoint("url: https://example.com\nheaders: {A: '${T}'}", {"T": "x\r\nHost: evil"})
    assert "evil" not in str(error.value)


@pytest.mark.security
def test_a_redirect_is_refused_so_the_token_stays_here(server: Server) -> None:
    server.reply = lambda _request: (302, {"Location": f"{server.url}/elsewhere"}, b"")
    with pytest.raises(CollectError, match=r"HTTP 302 .redirects are not followed"):
        ask(endpoint(server), "a", "Q")
    assert len(server.requests) == 1


@pytest.mark.security
def test_problems_never_show_the_token(server: Server) -> None:
    target = endpoint(server)
    assert TOKEN not in repr(target)
    server.reply = lambda request: (500, {}, json.dumps(request["headers"]).encode())
    with pytest.raises(CollectError) as error:
        ask(target, "a", "Q")
    assert str(error.value) == "the endpoint replied with HTTP 500"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"<html>", "not JSON"),
        (b"[" * 5000, "not JSON"),
        (b'"' + b"x" * (2 * 1024 * 1024) + b'"', "larger than 2 MB"),
        (b"[]", "no text at"),
        (b'{"data": {"choices": [{"text": 5}]}}', "no text at"),
        (b'{"data": {"choices": [{"text": "a"}], "passages": [{"body": "x"}]}}', "“id” is missing"),
    ],
)
def test_a_strange_reply_is_explained(server: Server, content: bytes, expected: str) -> None:
    server.reply = lambda _request: (200, {}, content)
    with pytest.raises(CollectError, match=expected):
        ask(endpoint(server), "a", "Q")


def test_a_slow_or_missing_server_is_explained(server: Server) -> None:
    def slow(_request: dict[str, object]) -> tuple[int, dict[str, str], bytes]:
        time.sleep(0.6)
        return 200, {}, b"{}"

    server.reply = slow
    with pytest.raises(CollectError, match=r"no reply within 0\.2 seconds"):
        ask(parse_endpoint(f"url: {server.url}\ntimeout_seconds: 0.2"), "a", "Q")
    with pytest.raises(CollectError, match="cannot be reached"):
        ask(parse_endpoint("url: http://127.0.0.1:9"), "a", "Q")


@pytest.mark.security
def test_a_proxy_is_never_used_for_this_computer(server: Server, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    server.reply_json({"answer": "Yes."})
    assert ask(parse_endpoint(f"url: {server.url}"), "a", "Q").answer == "Yes."


def test_a_reply_that_trickles_in_still_times_out(server: Server) -> None:
    def trickle(_request: dict[str, object]) -> tuple[int, dict[str, str], bytes]:
        return 200, {"Content-Length": "100"}, b""

    server.reply = trickle
    server.trickle = (b"{" + b" " * 98 + b"}", 0.1)
    started = time.perf_counter()
    with pytest.raises(CollectError, match=r"no reply within 0\.5 seconds"):
        ask(parse_endpoint(f"url: {server.url}\ntimeout_seconds: 0.5"), "a", "Q")
    assert time.perf_counter() - started < 3


def test_one_failure_is_recorded_and_a_total_failure_stops(server: Server) -> None:
    def reply(request: dict[str, object]) -> tuple[int, dict[str, str], bytes]:
        return (500, {}, b"") if "Two" in json.dumps(request["body"]) else (200, {}, b'{"answer": "Yes."}')

    server.reply = reply
    target = parse_endpoint(f"url: {server.url}")
    seen: list[tuple[str, str | None]] = []
    dataset = Dataset("S", (Case("one", "One?"), Case("two", "Two?")))
    answers = collect(target, dataset, lambda case_id, problem: seen.append((case_id, problem)))
    assert answers[0].answer == "Yes."
    assert answers[1] == Answer("two", "")
    assert seen == [("one", None), ("two", "the endpoint replied with HTTP 500")]
    with pytest.raises(InputError, match="Every request failed"):
        collect(target, Dataset("S", (Case("two", "Two?"),)), lambda *_: None)
