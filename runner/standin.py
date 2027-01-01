"""A small stand-in for the model API. It calls no model.

It writes every request it receives (headers and body) to a directory, one
JSON file each, and returns an answer that depends on --mode:

    text    a short text, streamed in pieces with a pause between them
    tools   a request to run a shell command, every time
    call    the tool calls given with --call, one by one, then a short text;
            a sub-agent gets those of --sub-call

--output sets the number of output tokens that each answer claims. --delay
waits before it takes connections, so that the first ones fail. --cut-at N
breaks off its Nth answer.
"""

import argparse
import gzip
import itertools
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

counter = itertools.count(1)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    config = None

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        number = next(counter)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        body = json.loads(body)
        with open(os.path.join(self.config.out, "%04d.json" % number), "w") as handle:
            json.dump({"path": self.path, "headers": dict(self.headers), "body": body}, handle)
        if "count_tokens" in self.path:
            return self._json({"input_tokens": 100})
        output = min(self.config.output, body.get("max_tokens", self.config.output))
        # Only the session's own turns carry tools; background requests get text.
        answered = json.dumps(body["messages"]).count('"type": "tool_result"')
        if self.config.mode == "tools":
            calls = [{"name": "Bash", "input": {"command": "echo %d" % number,
                                                "description": "Print a number"}}]
            answered = 0
        elif self.config.mode == "call":
            in_sub_agent = self.headers.get("x-claude-code-agent-id")
            calls = self.config.sub_call if in_sub_agent else self.config.call
        else:
            calls = []
        use_tool = body.get("tools") and answered < len(calls)
        call = calls[answered] if use_tool else None
        if use_tool:
            block = {"type": "tool_use", "id": "toolu_%04d" % number, "name": call["name"], "input": {}}
            text = json.dumps(call["input"])
            deltas = [{"type": "input_json_delta", "partial_json": text}]
        else:
            block = {"type": "text", "text": ""}
            deltas = [{"type": "text_delta", "text": word} for word in ("All ", "done", ".")]
        usage = {"input_tokens": 100, "cache_creation_input_tokens": 0,
                 "cache_read_input_tokens": 0, "output_tokens": 1}
        message = {"id": "msg_%04d" % number, "type": "message", "role": "assistant",
                   "model": body.get("model"), "content": [], "stop_reason": None,
                   "stop_sequence": None, "usage": usage}
        stop = "tool_use" if use_tool else "end_turn"
        if output < self.config.output:
            stop = "max_tokens"
        if not body.get("stream"):
            content = (dict(block, input=json.loads(deltas[0]["partial_json"])) if use_tool
                       else {"type": "text", "text": "All done."})
            return self._json(dict(message, content=[content], stop_reason=stop,
                                   usage=dict(usage, output_tokens=output)))
        events = [{"type": "message_start", "message": message},
                  {"type": "content_block_start", "index": 0, "content_block": block}]
        events += [{"type": "content_block_delta", "index": 0, "delta": delta} for delta in deltas]
        events += [{"type": "content_block_stop", "index": 0},
                   {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                    "usage": {"output_tokens": output}},
                   {"type": "message_stop"}]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("anthropic-organization-id", "made-up-organisation")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for event in events:
            if number == self.config.cut_at and event["type"] == "content_block_stop":
                self.close_connection = True
                return
            data = ("event: %s\ndata: %s\n\n" % (event["type"], json.dumps(event))).encode()
            self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
            self.wfile.flush()
            time.sleep(self.config.pause)
        self.wfile.write(b"0\r\n\r\n")

    def _json(self, item):
        data = json.dumps(item).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("text", "tools", "call"), default="text")
    parser.add_argument("--call", type=json.loads, default=[], metavar="JSON",
                        help='[{"name": TOOL, "input": {...}}, ...]')
    parser.add_argument("--sub-call", type=json.loads, default=[], metavar="JSON")
    parser.add_argument("--output", type=int, default=7)
    parser.add_argument("--pause", type=float, default=0.05)
    parser.add_argument("--delay", type=float, default=0)
    parser.add_argument("--cut-at", type=int)
    parser.add_argument("--out", default="/requests")
    parser.add_argument("--port", type=int, default=9090)
    Handler.config = parser.parse_args()
    time.sleep(Handler.config.delay)
    ThreadingHTTPServer(("0.0.0.0", Handler.config.port), Handler).serve_forever()
