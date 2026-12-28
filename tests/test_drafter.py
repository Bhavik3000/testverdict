"""These use the real SDK with a fake transport, so the requests are the ones it would send."""

import json

import anthropic
import httpx2
import pytest

from testwarden import drafter
from testwarden.errors import TestwardenError
from testwarden.project import gather_context, load_target

GOOD_DRAFT = {
    "code": "def test_add():\n    assert 1 + 1 == 2\n",
    "cases": [{"name": "test_add", "basis": "name", "evidence": "add"}],
}
GOOD_ANSWER = json.dumps(GOOD_DRAFT)


class FakeApi:
    def __init__(self, text=GOOD_ANSWER, stop_reason="end_turn", prompt_tokens=1_000):
        self.text, self.stop_reason, self.prompt_tokens = text, stop_reason, prompt_tokens
        self.requests = []

    def client(self):
        transport = httpx2.MockTransport(self.handle)
        return anthropic.Anthropic(
            api_key="test", http_client=anthropic.DefaultHttpxClient(transport=transport)
        )

    def handle(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        if request.url.path.endswith("/count_tokens"):
            return httpx2.Response(200, json={"input_tokens": self.prompt_tokens})
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": self.prompt_tokens, "output_tokens": 1},
        }
        events = [
            {"type": "message_start", "message": message},
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": self.text},
            },
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": self.stop_reason, "stop_sequence": None},
                "usage": {"output_tokens": 500},
            },
            {"type": "message_stop"},
        ]
        stream = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx2.Response(200, text=stream, headers={"content-type": "text/event-stream"})


def write(api, budget=1.0):
    client = api.client()
    return drafter.draft(client, drafter.plan(client, "claude-opus-5-6", "prompt", budget))


def test_returns_the_draft_and_what_it_cost():
    result = write(FakeApi())
    assert result.draft.cases[0].basis == "name"
    assert result.cost == pytest.approx((1_000 * 4 + 500 * 20) / 1_000_000)


def test_output_is_capped_by_the_budget():
    api = FakeApi()
    write(api, budget=0.10)
    assert api.requests[-1]["max_tokens"] == 4_800


def test_too_small_a_budget_stops_before_the_paid_request():
    api = FakeApi()
    with pytest.raises(TestwardenError, match="--max-cost"):
        write(api, budget=0.01)
    assert len(api.requests) == 1  # only the free token count


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_unfinished_answers_are_rejected_even_if_they_parse(reason):
    with pytest.raises(TestwardenError, match=reason):
        write(FakeApi(stop_reason=reason))


@pytest.mark.parametrize("text", ["not json", json.dumps({**GOOD_DRAFT, "code": "def test_(:"})])
def test_unusable_answers_are_rejected(text):
    with pytest.raises(TestwardenError, match="not a valid test file"):
        write(FakeApi(text=text))


def test_prompt_holds_the_module_and_the_fixtures(make_project):
    root = make_project({"cart.py": "TOTAL = 41\n", "tests/conftest.py": "# shared fixture\n"})
    target = load_target(root / "cart.py")
    prompt = drafter.build_prompt(target, gather_context(target))
    assert "TOTAL = 41" in prompt
    assert "# shared fixture" in prompt
    assert "tests/test_cart.py" in prompt
