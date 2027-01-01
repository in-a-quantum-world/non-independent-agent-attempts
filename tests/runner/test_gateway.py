"""The gateway when the API is lost, over real sockets on this host. No container runs."""

import contextlib
import http.client
import json
import socket
import threading
import time
import types
from http.server import ThreadingHTTPServer

import pytest

from runner import session
from tests.runner.test_runner import gateway

START = b'event: message_start\ndata: {"type": "message_start", "message": {"usage": {"input_tokens": 50, "output_tokens": 1}}}\n\n'
STOP = b'event: message_delta\ndata: {"type": "message_delta", "usage": {"output_tokens": 7}}\n\ndata: {"type": "message_stop"}\n\n'
HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nTransfer-Encoding: chunked\r\n\r\n"
GOOD, CUT, NOTHING = (START, STOP), (START,), ()


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answer_with(port, *answers):
    """An API that gives these answers, one for each connection, and hangs up after each."""
    server = socket.create_server(("127.0.0.1", port))

    def serve():
        for parts in answers:
            connection, _ = server.accept()
            with connection:
                data = b""
                while b"\r\n\r\n" not in data or not data.endswith(b"}"):
                    data += connection.recv(65536)
                if parts:
                    connection.sendall(HEAD + b"".join(b"%x\r\n%s\r\n" % (len(part), part) for part in parts)
                                       + (b"0\r\n\r\n" if parts is GOOD else b""))
        server.close()

    threading.Thread(target=serve, daemon=True).start()


@pytest.fixture
def ask(monkeypatch, tmp_path):
    """A gateway with 24,000 output tokens; a function that asks it, and its log file."""
    port, log = free_port(), []
    monkeypatch.setattr(gateway, "log", lambda event, **fields: log.append(dict(fields, event=event)))
    handler = type("Handler", (gateway.Handler,), {
        "key": "k", "budget": gateway.Budget(24000, 0.60), "config": types.SimpleNamespace(
            placeholder="p", model="m", upstream="http://127.0.0.1:%d" % port)})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def _ask():
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        connection.request("POST", "/v1/messages", json.dumps({"model": "m", "max_tokens": 32000}),
                           {"x-api-key": "p"})
        answer = connection.getresponse()
        with contextlib.suppress(http.client.HTTPException):
            answer.read()
        connection.close()
        return answer.status

    def _log():
        time.sleep(0.2)  # the gateway writes its entry after the answer has gone out
        path = tmp_path / "gateway.jsonl"
        path.write_text("".join(json.dumps(entry) + "\n" for entry in log))
        return str(path)

    yield _ask, _log, port
    server.shutdown()


def test_a_connection_that_never_opened_costs_nothing_and_the_retry_passes(ask):
    ask, log, port = ask
    assert ask() == 502
    assert session.ended_offline(log())
    answer_with(port, GOOD)
    assert ask() == 200
    assert session.limit_met(log()) is None and not session.ended_offline(log())
    assert [entry["sent"] for entry in session.read_log(log()) if entry["event"] == "upstream_error"] == [False]
    assert session.token_sums(log())["output"] == 7


@pytest.mark.parametrize("lost, status", [(CUT, 200), (NOTHING, 502)])
def test_a_lost_answer_keeps_its_reservation_and_gives_the_later_refusal_its_name(ask, lost, status):
    ask, log, port = ask
    answer_with(port, GOOD, lost)
    assert ask() == 200
    assert ask() == status
    assert session.ended_offline(log())
    assert ask() == 403
    assert session.limit_met(log()) == "upstream_error"
    assert [entry["sent"] for entry in session.read_log(log()) if entry["event"] == "upstream_error"] == [True]
