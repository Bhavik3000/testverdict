"""Everything the agent asks the model, within one spending limit."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from testverdict.backends import Backend, OutOfBudget, PlanUsedUp, Request
from testverdict.errors import TestverdictError
from testverdict.pricing import Usage, affordable_output_tokens, cost, price_for
from testverdict.project import ContextFile, Target

DEFAULT_MODEL = "claude-opus-5-6"
MAX_OUTPUT_TOKENS = 32_000
MIN_OUTPUT_TOKENS = 4_000

SYSTEM_PROMPT = """\
You write pytest tests for Python modules that have none.

The tests exist to catch bugs, including bugs already in the module. Work out each expected value \
from what the code is meant to do, not from tracing what it does. For every test, quote the \
evidence for its expected result: words copied exactly from a docstring, comment, signature or \
documentation in the files you are given. If the code seems to contradict that evidence, write \
the test the evidence supports and let it fail. When nothing says what should happen, you may \
record what the code does now, and you must give that test the basis "current_behaviour".

Rules for the test file:
- Write top-level test functions, not classes.
- Use only names that appear in the source you are given, the standard library, and pytest.
- Reuse the project's fixtures and match its test style when examples are given.
- Every test asserts something about the module's results or effects. Mock only what reaches \
outside the process, such as the network or the clock, and never check only how a mock was called.
- Tests run with no network access, in any order, and must give the same result every time.
- Do not skip tests, mark them as expected failures, or read the module's source file.
- Prefer a few tests that each check a distinct behaviour, including edge cases and errors, over \
many similar ones. Use parametrize for variations.
"""

TRIAGE_TASK = """\
These tests failed. For each one, decide whether the test is wrong or the module is.

Judge only by what the module is meant to do: docstrings, comments, signatures, documentation, \
and how other code uses it. What the code does now is not evidence of what it should do, because \
the question is whether the code is right.

- "code_wrong": the evidence supports what the test expects.
- "test_wrong": the evidence contradicts what the test expects, or the test itself is broken, for \
example by a bad setup or a wrong call.
- "unclear": there is no evidence either way.

In `quote`, copy the exact words that settle it from the files above. Leave it empty if there are \
none.
"""

REPAIR_TASK = """\
Rewrite these tests to fix the problem given for each one.

Return each test as a complete function with the same name, including its decorators. List any \
import lines it newly needs in `imports`. Keep what the test sets out to check: do not remove \
assertions or loosen them. An expected value may change only to one that the quoted evidence \
supports, unless the test's basis is "current_behaviour".
"""

Basis = Literal["docstring", "comment", "signature", "docs", "current_behaviour"]


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    __test__ = False  # not a pytest class


class TestCase(_Answer):
    name: str
    basis: Basis
    evidence: str


class Draft(_Answer):
    code: str
    cases: list[TestCase]


class Verdict(_Answer):
    name: str
    verdict: Literal["test_wrong", "code_wrong", "unclear"]
    quote: str
    reason: str


class Triage(_Answer):
    verdicts: list[Verdict]


class Fix(_Answer):
    name: str
    code: str
    imports: list[str]
    basis: Basis
    evidence: str


class Repair(_Answer):
    fixes: list[Fix]


@dataclass(frozen=True)
class Trouble:
    """One test that needs attention, and why."""

    name: str
    source: str
    problem: str
    case: TestCase | None = None


class BadAnswer(TestverdictError):
    """The model stopped early or its answer can't be used."""


@dataclass
class Model:
    """Talks to one model about one module, within a budget.

    `spent` counts list prices, also when a plan covers the use and nothing is billed.
    """

    backend: Backend
    name: str
    target: Target
    context: list[ContextFile]
    budget: float
    spent: float = 0.0
    cut_short: bool = False  # the plan ran out, so the result is not the best it could be
    log: list[dict[str, Any]] = field(default_factory=list)

    @property
    def material(self) -> str:
        """Every file the model sees. Quotes are checked against this."""
        shown = [*self.context, _module_file(self.target)]
        return "\n\n".join(
            f'<file path="{item.path}" role="{item.label}">\n{item.text}\n</file>' for item in shown
        )

    def draft(self) -> Draft:
        return self._ask(self._draft_task(), Draft)

    def check_budget(self) -> None:
        """Raise now, for free, if the first request would not fit in the budget."""
        self._room_for(self._request(self._draft_task(), Draft))

    def triage(self, failures: list[Trouble]) -> Triage:
        return self._ask(f"{TRIAGE_TASK}\n{_describe(failures)}", Triage)

    def repair(self, troubles: list[Trouble]) -> Repair:
        return self._ask(f"{REPAIR_TASK}\n{_describe(troubles)}", Repair)

    def _draft_task(self) -> str:
        focus = ""
        if self.target.focus:
            names = ", ".join(f"`{name}`" for name in self.target.focus)
            focus = (
                f"Test only these functions, which changed recently: {names}. "
                "The rest of the module is there to explain them. "
            )
        return (
            f"Write a pytest file for `{self.target.import_name}`. {focus}"
            f"It will be saved as {self.target.suggested_test_path.as_posix()}. "
            "Return the complete file in `code`, and one entry in `cases` for each test function."
        )

    def _request(self, task: str, answer: type[BaseModel]) -> Request:
        return Request(self.name, SYSTEM_PROMPT, self.material, task, answer.model_json_schema())

    def _room_for(self, request: Request) -> int:
        """How long the answer may be, so that even the longest one fits in the budget."""
        price_for(self.name, 0)  # fail on an unknown model before any request
        tokens = self.backend.count_tokens(request)
        left = self.budget - self.spent
        room = min(MAX_OUTPUT_TOKENS, affordable_output_tokens(self.name, tokens, left))
        if room < MIN_OUTPUT_TOKENS:
            needed = self.spent + cost(
                self.name, Usage(cache_write_tokens=tokens, output_tokens=MIN_OUTPUT_TOKENS)
            )
            raise OutOfBudget(
                f"The next step with {self.name} needs a limit of at least ${needed:.2f}. "
                f"The limit is ${self.budget:.2f}; raise it with --max-cost."
            )
        return room

    def _ask[Answer: BaseModel](self, task: str, answer: type[Answer]) -> Answer:
        request = self._request(task, answer)
        try:
            reply = self.backend.send(request, self._room_for(request))
        except PlanUsedUp:
            self.cut_short = True
            raise
        self.spent += reply.list_price
        self.log.append(
            {
                "step": answer.__name__.lower(),
                "task": task,
                "answer": reply.text,
                "stop_reason": reply.stop_reason,
                "usage": vars(reply.usage),
                "list_price_usd": reply.list_price,
            }
        )
        if reply.stop_reason != "end_turn":
            raise BadAnswer(f"The model stopped before finishing ({reply.stop_reason}).")
        try:
            return answer.model_validate_json(reply.text)
        except ValidationError as error:
            raise BadAnswer("The model's answer did not have the expected form.") from error


def _module_file(target: Target) -> ContextFile:
    return ContextFile("module to test", target.module_path, target.source)


def _describe(troubles: list[Trouble]) -> str:
    parts = []
    for item in troubles:
        basis = f"{item.case.basis}: {item.case.evidence}" if item.case else "not given"
        parts.append(
            f'<test name="{item.name}">\n{item.source}\n<basis>{basis}</basis>\n'
            f"<problem>\n{item.problem}\n</problem>\n</test>"
        )
    return "\n\n".join(parts)
