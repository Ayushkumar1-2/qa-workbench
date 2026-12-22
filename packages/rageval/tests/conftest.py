from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

Reply = Callable[[dict[str, Any]], tuple[int, dict[str, str], bytes]]


@dataclass
class Server:
    """A real local web server that records what it receives."""

    url: str = ""
    requests: list[dict[str, Any]] = field(default_factory=list)
    reply: Reply = lambda _request: (200, {}, b"{}")
    trickle: tuple[bytes, float] | None = None  # sent one byte at a time, with this pause in seconds

    def reply_json(self, document: object, status: int = 200) -> None:
        self.reply = lambda _request: (status, {"Content-Type": "application/json"}, json.dumps(document).encode())


@pytest.fixture
def server() -> Iterator[Server]:
    state = Server()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            request = {"path": self.path, "headers": dict(self.headers.items()), "body": json.loads(body)}
            state.requests.append(request)
            status, headers, content = state.reply(request)
            self.send_response(status)
            for name, value in {"Content-Length": str(len(content)), **headers}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(content)
            if state.trickle:
                self.send_slowly(*state.trickle)

        def send_slowly(self, content: bytes, pause: float) -> None:
            try:
                for index in range(len(content)):
                    self.wfile.write(content[index : index + 1])
                    self.wfile.flush()
                    time.sleep(pause)
            except OSError:
                return  # the client gave up, as it should

        def log_message(self, *_args: object) -> None:
            """Keeps the test output quiet."""

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{httpd.server_port}"
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    yield state
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
