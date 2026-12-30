import pytest

from testverdict.errors import TestverdictError
from testverdict.pricing import Usage, affordable_output_tokens, cost


def test_each_kind_of_token_has_its_own_price():
    usage = Usage(1_000_000, 1_000_000, 1_000_000, 1_000_000)
    assert cost("claude-opus-5-6", usage) == pytest.approx(4 + 20 + 5 + 0.20)


def test_haiku_costs_more_for_long_prompts():
    assert cost("claude-haiku-5-5", Usage(100_000)) == pytest.approx(0.01)
    assert cost("claude-haiku-5-5", Usage(200_000)) == pytest.approx(0.10)


def test_affordable_output_stays_within_budget():
    tokens = affordable_output_tokens("claude-sonnet-5-6", 10_000, budget=0.10)
    assert tokens == 7_500
    assert cost("claude-sonnet-5-6", Usage(0, tokens, 10_000)) <= 0.10


def test_nothing_is_affordable_when_the_prompt_uses_the_budget():
    assert affordable_output_tokens("claude-opus-5-6", 1_000_000, budget=1.0) == 0


def test_unknown_model_is_refused_because_its_cost_cannot_be_capped():
    with pytest.raises(TestverdictError, match="No price is known"):
        cost("some-model", Usage(1))
