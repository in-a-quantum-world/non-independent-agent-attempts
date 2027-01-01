"""Gateway between one session container and the model API.

It holds the real key, read once from a mounted file. A request is forwarded
only when it carries this session's placeholder, goes to a path under
/v1/messages and names the one permitted model. The placeholder is then
replaced by the key. Everything else is refused.

It also holds the session's limits on output tokens and cost. Before a request
goes out, its worst case is reserved: one input token for each byte of the
body, and the most output it may produce. "max_tokens" is lowered to the
output that is left. A request that does not fit is refused, so no answer can
carry the session past a limit. A request whose connection to the API never
opened gets its reservation back. If a request was sent and its answer is lost,
the cost is unknown and the reservation stays; a later refusal is then named
after the loss ("upstream_error", or "client_gone" if the harness hung up) and
not after a limit that the session did not reach.

Standard output is the log: one JSON object per line with time, method, path,
model, size in bytes, status and token counts. No header and no body is ever
written.
"""

import argparse
import gzip
import hmac
import http.client
import json
import re
import ssl
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "te", "trailer",
              "proxy-authorization", "proxy-connection", "transfer-encoding", "upgrade"}
# The response is parsed for token counts, so it must not be compressed.
NOT_FORWARDED = HOP_BY_HOP | {"host", "content-length", "accept-encoding",
                              "authorization", "x-api-key", "content-encoding"}
ACCOUNT_HEADERS = ("anthropic-organization", "anthropic-workspace")
TOKEN_FIELDS = {"input_tokens": "input", "cache_creation_input_tokens": "cache_write",
                "cache_read_input_tokens": "cache_read", "output_tokens": "output"}

# US dollars per token, plan section 6.1.
INPUT, CACHE_READ, OUTPUT = 2.00e-6, 0.10e-6, 10.00e-6
CACHE_WRITE, CACHE_WRITE_1H = 2.50e-6, 4.00e-6
# Input that the body only points to has no size here, so it is refused.
BY_REFERENCE = re.compile(rb'"type"\s*:\s*"(?:url|file)"')

_log_lock = threading.Lock()


def log(event, **fields):
    with _log_lock:
        print(json.dumps({"ts": time.time(), "event": event, **fields}), flush=True)


class Budget:
    """The session's output tokens and cost, with requests in progress reserved."""

    def __init__(self, output_limit, cost_limit):
        self.output_left, self.cost_left = output_limit, cost_limit
        self.in_progress = 0
        self.lost = None
        self.changed = threading.Condition()

    def reserve(self, size, wanted, write_price):
        """Return ``(output tokens, cost)`` for a request, or the limit it meets."""
        with self.changed:
            while True:
                output = min(wanted, self.output_left)
                cost = size * write_price + output * OUTPUT
                if output >= 1 and cost <= self.cost_left:
                    self.output_left -= output
                    self.cost_left -= cost
                    self.in_progress += 1
                    return output, cost
                if not self.in_progress:
                    return self.lost or ("output_limit" if output < 1 else "cost_limit")
                self.changed.wait()

    def settle(self, reserved, tokens, write_price):
        """Give back what was not used. ``tokens`` is the reason if that is not known."""
        with self.changed:
            self.in_progress -= 1
            if isinstance(tokens, str):
                self.lost = self.lost or tokens
            else:
                output, cost = reserved
                self.output_left += output - tokens.get("output", 0)
                self.cost_left += cost - (
                    tokens.get("input", 0) * INPUT + tokens.get("cache_write", 0) * write_price
                    + tokens.get("cache_read", 0) * CACHE_READ + tokens.get("output", 0) * OUTPUT)
            self.changed.notify_all()


class TokenCounter:
    """Reads token counts from an answer while it passes through."""

    def __init__(self, streamed):
        self.streamed = streamed
        self.buffer = b""
        self.tokens = {}
        self.ended = not streamed

    def feed(self, data):
        self.buffer += data
        if self.streamed:
            *lines, self.buffer = self.buffer.split(b"\n")
            for line in lines:
                if line.startswith(b"data:"):
                    self._read(line[5:])

    def finish(self):
        if not self.streamed:
            self._read(self.buffer)
        return self.tokens

    def _read(self, text):
        try:
            item = json.loads(text)
        except ValueError:
            return
        if not isinstance(item, dict):
            return
        self.ended = self.ended or item.get("type") == "message_stop"
        usage = item.get("usage") or (item.get("message") or {}).get("usage") or {}
        for field, name in TOKEN_FIELDS.items():
            if isinstance(usage.get(field), int):
                self.tokens[name] = usage[field]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    config = None
    key = None
    budget = None

    def log_message(self, *args):
        pass

    def _refuse(self, status, reason, model=None):
        body = json.dumps({"type": "error", "error": {
            "type": "invalid_request_error", "message": reason}}).encode()
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        log("refused", method=self.command, path=self.path, model=model,
            status=status, reason=reason)

    def do_HEAD(self):
        if self.path != "/api/hello":
            return self._refuse(404, "not found")
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()
        log("hello", method="HEAD", path=self.path, status=200)

    def _other(self):
        self._refuse(404, "not found")

    do_GET = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_CONNECT = _other

    def do_POST(self):
        path = urlsplit(self.path).path
        allowed = path == "/v1/messages" or path.startswith("/v1/messages/")
        if not self.path.startswith("/") or not allowed or ".." in path:
            return self._refuse(404, "not found")
        given = self.headers.get("x-api-key") or ""
        if not hmac.compare_digest(given.encode(), self.config.placeholder.encode()):
            return self._refuse(401, "invalid x-api-key")
        if self.headers.get("Content-Length") is None:
            return self._refuse(411, "length required")
        body = self.rfile.read(int(self.headers["Content-Length"]))
        try:
            plain = gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body
            item = json.loads(plain)
            model = item.get("model")
            tool_types = {tool.get("type", "custom") for tool in item.get("tools") or []}
        except (OSError, ValueError, AttributeError):
            return self._refuse(400, "unreadable body")
        if model != self.config.model:
            return self._refuse(403, "model not available", model)
        if path != "/v1/messages":
            return self._forward(plain, model, len(plain))  # counting tokens costs nothing
        if BY_REFERENCE.search(plain) or tool_types - {"custom"}:
            return self._refuse(403, "request not available", model)
        if not isinstance(item.get("max_tokens"), int):
            return self._refuse(400, "max_tokens is required", model)
        write_price = CACHE_WRITE_1H if b'"1h"' in plain else CACHE_WRITE
        reserved = self.budget.reserve(len(plain), item["max_tokens"], write_price)
        if isinstance(reserved, str):
            log("limit", limit=reserved, bytes=len(plain), output_left=self.budget.output_left,
                cost_left=round(self.budget.cost_left, 6))
            return self._refuse(403, "request not available", model)
        tokens = "client_gone"  # unless _forward returns
        try:
            item["max_tokens"] = reserved[0]
            tokens = self._forward(json.dumps(item).encode(), model, len(plain))
        finally:
            self.budget.settle(reserved, tokens, write_price)

    def _forward(self, body, model, size):
        """Forward a request; return its token counts, or why they are not known.

        ``size`` is the length of the body as the harness sent it, uncompressed.
        The cost limit counts this length.
        """
        headers = {name: value for name, value in self.headers.items()
                   if name.lower() not in NOT_FORWARDED}
        headers["x-api-key"] = self.key
        headers["Accept-Encoding"] = "identity"
        upstream = urlsplit(self.config.upstream)
        if upstream.scheme == "https":
            connection = http.client.HTTPSConnection(
                upstream.netloc, timeout=600, context=ssl.create_default_context())
        else:
            connection = http.client.HTTPConnection(upstream.netloc, timeout=600)
        started, sent = time.time(), False
        try:
            connection.connect()
            sent = True
            connection.request("POST", self.path, body=body, headers=headers)
            answer = connection.getresponse()
        except (OSError, http.client.HTTPException) as exc:
            connection.close()
            log("upstream_error", path=self.path, model=model, kind=type(exc).__name__, sent=sent)
            self._refuse(502, "upstream not reachable", model)
            return "upstream_error" if sent else {}
        streamed = (answer.getheader("Content-Type") or "").startswith("text/event-stream")
        counter = TokenCounter(streamed)
        lost = "client_gone"
        try:
            lost = self._pass_on(answer, counter)
        except OSError:
            pass
        finally:
            connection.close()
            tokens = counter.finish()
            if not lost and not counter.ended:
                lost = "upstream_error"
            if lost:
                self.close_connection = True
            if lost == "upstream_error":
                log("upstream_error", path=self.path, model=model, kind="answer cut off", sent=True)
            log("request", method="POST", path=self.path, model=model, bytes=size,
                status=answer.status,
                complete=not lost, seconds=round(time.time() - started, 3), tokens=tokens)
        return lost or tokens

    def _pass_on(self, answer, counter):
        """Pass the answer on; return "upstream_error" if the API broke it off.

        An OSError from here is one of the harness's side.
        """
        length = answer.getheader("Content-Length")
        self.send_response(answer.status)
        for name, value in answer.getheaders():
            if name.lower() not in HOP_BY_HOP and not name.lower().startswith(ACCOUNT_HEADERS):
                self.send_header(name, value)
        if length is None:
            self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        while True:
            try:
                data = answer.read1(65536)
            except (OSError, http.client.HTTPException):
                return "upstream_error"
            if not data:
                break
            counter.feed(data)
            self.wfile.write(data if length is not None else b"%x\r\n%s\r\n" % (len(data), data))
            self.wfile.flush()
        if length is None and counter.ended:
            self.wfile.write(b"0\r\n\r\n")
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--placeholder", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output-limit", type=int, required=True)
    parser.add_argument("--cost-limit", type=float, required=True)
    parser.add_argument("--upstream", default="https://api.anthropic.com")
    parser.add_argument("--key-file", default="/run/key")
    parser.add_argument("--port", type=int, default=8080)
    Handler.config = parser.parse_args()
    Handler.budget = Budget(Handler.config.output_limit, Handler.config.cost_limit)
    with open(Handler.config.key_file, encoding="ascii") as handle:
        Handler.key = handle.read().strip()
    if not Handler.key:
        sys.exit("the key file is empty")
    server = ThreadingHTTPServer(("0.0.0.0", Handler.config.port), Handler)
    server.daemon_threads = True
    log("ready", upstream=Handler.config.upstream, model=Handler.config.model)
    server.serve_forever()


if __name__ == "__main__":
    main()
