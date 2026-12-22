"""Asks a live HTTP endpoint every question of a dataset and records the answers. Used by the command line only."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from http.client import HTTPException, HTTPResponse
from typing import Any
from urllib.parse import urlsplit

from rageval.answers import Answer, read_answer
from rageval.dataset import Dataset
from rageval.fields import Fields
from rageval.inputs import InputError, decode, read_json, read_yaml, unknown_field

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
QUESTION = "{{question}}"
FIELDS = ("url", "headers", "body", "answer", "citations", "contexts", "context_id", "context_text", "timeout_seconds")
_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


@dataclass(frozen=True, slots=True)
class Endpoint:
    """How to ask the assistant, and where its reply holds each part. Paths are dotted: `data.answer`."""

    url: str
    headers: Mapping[str, str]
    body: Any
    answer: str = "answer"
    citations: str = "citations"
    contexts: str = "contexts"
    context_id: str = "id"
    context_text: str = "text"
    timeout_seconds: float = 30.0

    def __repr__(self) -> str:
        """Leaves out the headers, which may hold a token."""
        return f"Endpoint(url={self.url!r})"


def _check_url(url: str) -> None:
    try:
        if not url.isascii() or not url.isprintable() or " " in url:
            raise ValueError  # a host with other letters must be written in its xn-- form
        parts = urlsplit(url)
        host = parts.hostname
        _ = parts.port
        if host:
            host.encode("idna")
    except (ValueError, UnicodeError):
        raise InputError("The “url” is not a valid address.") from None
    if parts.username or parts.password:
        raise InputError("Put the credentials in “headers”, not in the “url”.")
    if not host or not (parts.scheme == "https" or (parts.scheme == "http" and host in _LOCAL_HOSTS)):
        raise InputError("The “url” must start with https://. Plain http:// works only for localhost.")


def _headers(raw: object, environment: Mapping[str, str]) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise InputError("“headers” must be a set of names and values.")
    if missing := sorted({name for v in raw.values() for name in _VARIABLE.findall(str(v)) if name not in environment}):
        raise InputError(*(f"The environment variable {name} is not set, but “headers” uses it." for name in missing))
    headers = {name: _VARIABLE.sub(lambda match: environment[match[1]], str(value)) for name, value in raw.items()}
    for name, value in headers.items():
        if not re.fullmatch(r"[A-Za-z0-9-]+", name) or not value.isascii() or not value.isprintable():
            raise InputError(f"The header “{name[:40]}” has a character that HTTP does not allow.")
    return headers


def parse_endpoint(content: bytes | str, environment: Mapping[str, str] | None = None) -> Endpoint:
    """Reads the endpoint file. `${NAME}` in a header is replaced by that environment variable."""
    document = read_yaml(decode(content))
    if not isinstance(document, dict):
        raise InputError("The endpoint file needs at least a “url”.")
    if problems := [unknown_field(name, FIELDS) for name in document if name not in FIELDS]:
        raise InputError(*problems)
    fields = Fields(document, "Endpoint", FIELDS)
    url = fields.text("url", required=True, limit=2000)
    timeout = fields.number("timeout_seconds")
    texts = {name: fields.text(name, limit=200) for name in FIELDS[3:8]}
    body = fields.text("body") or json.dumps({"question": QUESTION})
    if fields.problems:
        raise InputError(*fields.problems)
    _check_url(url)
    if QUESTION not in body:
        raise InputError(f"“body” must contain {QUESTION}, which is replaced by the question.")
    try:
        template = read_json(body)
    except ValueError:
        raise InputError("“body” is not valid JSON.") from None
    given = {name: value for name, value in texts.items() if value}
    headers = _headers(document.get("headers"), os.environ if environment is None else environment)
    return Endpoint(url, headers, template, timeout_seconds=min(timeout or 30.0, 600.0), **given)


def _fill(template: Any, question: str) -> Any:
    """Puts the question into the parsed body, so quotes in a question cannot change the JSON around it."""
    if isinstance(template, dict):
        return {name: _fill(value, question) for name, value in template.items()}
    if isinstance(template, list):
        return [_fill(value, question) for value in template]
    return template.replace(QUESTION, question) if isinstance(template, str) else template


def _find(document: Any, path: str) -> Any:
    for part in path.split("."):
        if isinstance(document, dict):
            document = document.get(part)
        elif isinstance(document, list) and part.isdecimal() and int(part) < len(document):
            document = document[int(part)]
        else:
            return None
    return document


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect could carry the token to another host, so it counts as an error."""

    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        return None


def _read_until(response: HTTPResponse, deadline: float) -> bytes:
    """Reads the reply in parts, so a server that sends a byte now and then cannot hold the run up."""
    parts, size = [], 0
    while size <= MAX_RESPONSE_BYTES:
        if time.perf_counter() > deadline:
            raise TimeoutError
        part = response.read1(64 * 1024)
        if not part:
            break
        parts.append(part)
        size += len(part)
    return b"".join(parts)


class CollectError(Exception):
    """One question failed. The message never contains a header, the address or the response."""


def ask(endpoint: Endpoint, case_id: str, question: str) -> Answer:
    request = urllib.request.Request(  # noqa: S310  # parse_endpoint allows https and localhost only
        endpoint.url,
        data=json.dumps(_fill(endpoint.body, question)).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json", **endpoint.headers},
        method="POST",
    )
    started = time.perf_counter()
    handlers: list[urllib.request.BaseHandler] = [_NoRedirects()]
    if urlsplit(endpoint.url).hostname in _LOCAL_HOSTS:
        handlers.append(urllib.request.ProxyHandler({}))  # a proxy would carry the token off this computer
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=endpoint.timeout_seconds) as response:
            content = _read_until(response, started + endpoint.timeout_seconds)
    except urllib.error.HTTPError as error:
        error.close()
        hint = " (redirects are not followed)" if 300 <= error.code < 400 else ""
        raise CollectError(f"the endpoint replied with HTTP {error.code}{hint}") from None
    except TimeoutError:
        raise CollectError(f"no reply within {endpoint.timeout_seconds:g} seconds") from None
    except (OSError, HTTPException) as error:
        reason = getattr(error, "reason", error)
        if isinstance(reason, TimeoutError):
            raise CollectError(f"no reply within {endpoint.timeout_seconds:g} seconds") from None
        raise CollectError(f"the endpoint cannot be reached ({type(reason).__name__})") from None
    elapsed = (time.perf_counter() - started) * 1000
    try:
        document = read_json(decode(content, MAX_RESPONSE_BYTES))
    except ValueError:
        raise CollectError("the reply is not JSON, or is larger than 2 MB") from None
    return _to_answer(endpoint, case_id, document, elapsed)


def _to_answer(endpoint: Endpoint, case_id: str, document: Any, elapsed: float) -> Answer:
    text = _find(document, endpoint.answer)
    if not isinstance(text, str):
        raise CollectError(f"the reply has no text at “{endpoint.answer}”")
    contexts = _find(document, endpoint.contexts) or []
    raw = {
        "id": case_id,
        "answer": text,
        "citations": _find(document, endpoint.citations) or [],
        "contexts": [
            {"id": _find(item, endpoint.context_id), "text": _find(item, endpoint.context_text)}
            for item in (contexts if isinstance(contexts, list) else [contexts])
        ],
        "latency_ms": round(elapsed, 1),
    }
    answer, problems = read_answer(raw, "the reply")
    if problems:
        raise CollectError("; ".join(problems[:3]))
    return answer


def collect(endpoint: Endpoint, dataset: Dataset, on_result: Callable[[str, str | None], None]) -> tuple[Answer, ...]:
    """Asks every question, one at a time. A failed request becomes an empty answer, which fails its case."""
    answers, failures = [], 0
    for case in dataset.cases:
        try:
            answers.append(ask(endpoint, case.id, case.question))
            on_result(case.id, None)
        except CollectError as error:
            failures += 1
            answers.append(Answer(case.id, ""))
            on_result(case.id, str(error))
    if failures == len(dataset.cases):
        raise InputError("Every request failed, so there is nothing to evaluate.")
    return tuple(answers)
