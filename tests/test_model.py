"""These use the real SDK with a fake transport, so the requests are the ones it would send."""

import json

import anthropic
import httpx2
import pytest

from testverdict.backends import ApiBackend, OutOfBudget
from testverdict.errors import TestverdictError
from testverdict.model import BadAnswer, Model, Trouble
from testverdict.project import gather_context, load_target

DRAFT = {
    "code": "def test_add():\n    assert 1 + 1 == 2\n",
    "cases": [{"name": "test_add", "basis": "docstring", "evidence": "Adds."}],
}


class FakeApi:
    """Gives the listed answers in order, one for each paid request."""

    def __init__(self, *answers, stop_reason="end_turn", prompt_tokens=1_000):
        self.answers = [a if isinstance(a, str) else json.dumps(a) for a in answers]
        self.stop_reason, self.prompt_tokens = stop_reason, prompt_tokens
        self.requests = []

    def client(self):
        transport = httpx2.MockTransport(self.handle)
        return anthropic.Anthropic(
            api_key="test", http_client=anthropic.DefaultHttpxClient(transport=transport)
        )

    def handle(self, request):
        body = json.loads(request.content)
        if request.url.path.endswith("/count_tokens"):
            return httpx2.Response(200, json={"input_tokens": self.prompt_tokens})
        self.requests.append(body)
        answer = self.answers.pop(0)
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
                "delta": {"type": "text_delta", "text": answer},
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


@pytest.fixture
def make_model(make_project):
    root = make_project({"cart.py": "TOTAL = 41\n", "tests/conftest.py": "# shared fixture\n"})
    target = load_target(root / "cart.py")

    def make(api, budget=1.0):
        return Model(
            ApiBackend(api.client()), "claude-opus-5-6", target, gather_context(target), budget
        )

    return make


def test_returns_the_draft_and_adds_up_what_it_cost(make_model):
    model = make_model(FakeApi(DRAFT, DRAFT))
    assert model.draft().cases[0].basis == "docstring"
    model.draft()
    assert model.spent == pytest.approx(2 * (1_000 * 4 + 500 * 20) / 1_000_000)
    assert [entry["step"] for entry in model.log] == ["draft", "draft"]


def test_longest_answer_fits_in_what_is_left(make_model):
    api = FakeApi(DRAFT)
    make_model(api, budget=0.105).draft()
    # $0.105 less $0.005 for the prompt buys 5,000 tokens.
    assert 4_990 < api.requests[0]["max_tokens"] <= 5_000


def test_stops_before_a_request_that_could_overspend(make_model):
    api = FakeApi(DRAFT)
    model = make_model(api, budget=0.01)
    with pytest.raises(OutOfBudget, match="--max-cost"):
        model.check_budget()
    with pytest.raises(OutOfBudget):
        model.draft()
    assert api.requests == []


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_unfinished_answers_are_rejected_even_if_they_parse(make_model, reason):
    model = make_model(FakeApi(DRAFT, stop_reason=reason))
    with pytest.raises(BadAnswer, match=reason):
        model.draft()
    assert model.spent > 0


def test_answers_of_the_wrong_form_are_rejected(make_model):
    with pytest.raises(BadAnswer):
        make_model(FakeApi("not json")).draft()


def test_unknown_model_is_refused_before_any_request(make_model):
    model = make_model(FakeApi())
    model.name = "some-model"
    with pytest.raises(TestverdictError, match="No price is known"):
        model.draft()


def test_every_request_starts_with_the_same_files(make_model):
    api = FakeApi(DRAFT, {"fixes": []})
    model = make_model(api)
    model.draft()
    model.repair([Trouble("test_add", "def test_add(): ...", "It asserts nothing.")])
    first, second = (request["messages"][0]["content"] for request in api.requests)
    assert first[0] == second[0]
    assert "TOTAL = 41" in first[0]["text"]
    assert "# shared fixture" in first[0]["text"]
    assert "It asserts nothing." in second[1]["text"]
