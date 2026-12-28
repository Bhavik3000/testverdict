"""Ask the model for a test suite, within a spending limit."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any, Literal

import anthropic
from pydantic import BaseModel, ConfigDict, ValidationError

from testwarden.errors import TestwardenError
from testwarden.pricing import Usage, affordable_output_tokens, cost, price_for
from testwarden.project import ContextFile, Target

DEFAULT_MODEL = "claude-opus-5-6"
MAX_OUTPUT_TOKENS = 32_000
MIN_OUTPUT_TOKENS = 4_000

SYSTEM_PROMPT = """\
You write pytest tests for Python modules that have none.

The tests exist to catch bugs, including bugs already in the module. Work out each expected value \
from what the code is meant to do, not from tracing what it does. For every test, name the \
evidence for its expected result: a docstring, a type hint, a comment, a name, or documentation. \
If the code seems to contradict that evidence, write the test the evidence supports and let it \
fail. When nothing says what should happen, you may record what the code does now, and you must \
label that test "current_behaviour".

Rules for the test file:
- Use only names that appear in the source you are given, the standard library, and pytest.
- Reuse the project's fixtures and match its test style when examples are given.
- Every test asserts something about the module's results or effects. Mock only what reaches \
outside the process, such as the network or the clock.
- Tests run with no network access, in any order, and must give the same result every time.
- Do not skip tests, mark them as expected failures, or read the module's source file.
- Prefer a few tests that each check a distinct behaviour, including edge cases and errors, over \
many similar ones. Use parametrize for variations.
"""


class TestCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    __test__ = False  # not a pytest class

    name: str
    basis: Literal["docstring", "type_hint", "comment", "name", "docs", "current_behaviour"]
    evidence: str


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    cases: list[TestCase]


@dataclass(frozen=True)
class Plan:
    """A priced request that has not been sent."""

    model: str
    prompt: str
    prompt_tokens: int
    max_output_tokens: int

    @property
    def most_it_can_cost(self) -> float:
        return cost(self.model, Usage(self.prompt_tokens, self.max_output_tokens))


@dataclass(frozen=True)
class DraftResult:
    draft: Draft
    usage: Usage
    cost: float


def build_prompt(target: Target, context: list[ContextFile]) -> str:
    parts = [
        f'<file path="{item.path}" role="{item.label}">\n{item.text}\n</file>' for item in context
    ]
    parts.append(
        f'<file path="{target.module_path.as_posix()}" role="module to test">\n'
        f"{target.source}\n</file>"
    )
    parts.append(
        f"Write a pytest file for `{target.import_name}`. "
        f"It will be saved as {target.suggested_test_path.as_posix()}. "
        "Return the complete file in `code`, and one entry in `cases` for each test function."
    )
    return "\n\n".join(parts)


def plan(client: anthropic.Anthropic, model: str, prompt: str, budget: float) -> Plan:
    """Price the request. Raises if a useful answer would not fit in the budget."""
    price_for(model, 0)  # fail on an unknown model before any request
    counted = client.messages.count_tokens(
        model=model,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_config=_output_config(),
    )
    tokens = counted.input_tokens
    room = min(MAX_OUTPUT_TOKENS, affordable_output_tokens(model, tokens, budget))
    if room < MIN_OUTPUT_TOKENS:
        needed = cost(model, Usage(tokens, MIN_OUTPUT_TOKENS))
        raise TestwardenError(
            f"This module needs a limit of at least ${needed:.2f} with {model}. "
            f"The limit is ${budget:.2f}; raise it with --max-cost."
        )
    return Plan(model, prompt, tokens, room)


def draft(client: anthropic.Anthropic, planned: Plan) -> DraftResult:
    with client.messages.stream(
        model=planned.model,
        max_tokens=planned.max_output_tokens,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": planned.prompt}],
        output_config=_output_config(),
    ) as stream:
        message = stream.get_final_message()

    usage = Usage(
        input_tokens=message.usage.input_tokens,
        output_tokens=message.usage.output_tokens,
        cache_write_tokens=message.usage.cache_creation_input_tokens or 0,
        cache_read_tokens=message.usage.cache_read_input_tokens or 0,
    )
    spent = cost(planned.model, usage)
    if message.stop_reason != "end_turn":
        hint = " Raise --max-cost to allow a longer answer." * (message.stop_reason == "max_tokens")
        raise TestwardenError(
            f"The model stopped before finishing ({message.stop_reason}). "
            f"The request cost ${spent:.2f}.{hint}"
        )

    text = "".join(block.text for block in message.content if block.type == "text")
    try:
        parsed = Draft.model_validate_json(text)
        ast.parse(parsed.code)
    except (ValidationError, SyntaxError) as error:
        raise TestwardenError(
            f"The model's answer was not a valid test file ({type(error).__name__}). "
            f"The request cost ${spent:.2f}."
        ) from error
    return DraftResult(parsed, usage, spent)


def _output_config() -> Any:
    return {
        "effort": "medium",
        "format": {"type": "json_schema", "schema": Draft.model_json_schema()},
    }
