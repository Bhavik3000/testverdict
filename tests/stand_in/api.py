"""A stand-in for the Anthropic API, with fixed answers about examples/shop/cart.py.

CI uses it to try the GitHub Action without a model. It says nothing about how good a model is.
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

CODE = """\
import pytest

from cart import discounted


def test_discount_is_a_percentage():
    assert discounted(200, 10) == 180


@pytest.mark.parametrize("percent", [-1, 101])
def test_percent_out_of_range(percent):
    with pytest.raises(ValueError):
        discounted(200, percent)
"""
QUOTES = {
    "test_discount_is_a_percentage": "Take a percentage off an amount.",
    "test_percent_out_of_range": "Raises ValueError unless percent is between 0 and 100.",
}


def answer(title: str) -> dict:
    if title == "Draft":
        cases = [{"name": n, "basis": "docstring", "evidence": q} for n, q in QUOTES.items()]
        return {"code": CODE, "cases": cases}
    if title == "Triage":
        name = "test_discount_is_a_percentage"
        # The last part must show up as text on GitHub, not as a command, a heading or a link.
        reason = (
            "It subtracts `percent` itself.\n::error::no\n# no\n[no](https://example.com) <b>no"
        )
        verdict = {"name": name, "verdict": "code_wrong", "quote": QUOTES[name], "reason": reason}
        return {"verdicts": [verdict]}
    raise ValueError(f"No answer for {title}.")


class Api(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.split("?")[0].endswith("/count_tokens"):
            self.reply("application/json", json.dumps({"input_tokens": 1000}))
            return
        title = body["output_config"]["format"]["schema"]["title"]
        self.reply("text/event-stream", stream(body["model"], json.dumps(answer(title))))

    def reply(self, kind: str, text: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(text.encode())))
        self.end_headers()
        self.wfile.write(text.encode())


def stream(model: str, text: str) -> str:
    message = {"id": "msg_1", "type": "message", "role": "assistant", "model": model}
    message |= {"content": [], "stop_reason": None, "stop_sequence": None}
    message |= {"usage": {"input_tokens": 1000, "output_tokens": 1}}
    end = {"stop_reason": "end_turn", "stop_sequence": None}
    events = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 0},
        {"type": "message_delta", "delta": end, "usage": {"output_tokens": 500}},
        {"type": "message_stop"},
    ]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8765), Api).serve_forever()
