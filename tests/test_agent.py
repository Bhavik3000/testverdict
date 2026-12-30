"""Each guard against a planted bad example, in the real sandbox.

The model's answers are written by hand. These tests show that the agent does the right thing with
an answer, not that a real model would give it.
"""

import subprocess
from dataclasses import replace

import pytest
from test_model import FakeApi

from testverdict import sandbox
from testverdict.agent import Settings, write_tests
from testverdict.backends import ApiBackend
from testverdict.errors import Stalled
from testverdict.model import Model
from testverdict.project import gather_context, load_target

pytestmark = pytest.mark.docker

CART = '''\
"""Prices for a small shop."""


def total(prices, discount=0):
    """Sum the prices, less a percentage discount."""
    return sum(prices) - discount


def label(count):
    if count == 1:
        return "1 item"
    return f"{count} items"


def shipping(amount):
    """Shipping is free from 50 upwards."""
    if amount >= 50:
        return 0
    return 5
'''

GOOD = "def test_good():\n    assert total([10, 20]) == 30\n"
GOOD_CASE = ("test_good", "docstring", "Sum the prices")


@pytest.fixture(scope="module")
def shop(tmp_path_factory):
    root = tmp_path_factory.mktemp("shop")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "cart.py").write_text(CART)
    target = load_target(root / "cart.py")
    return target, sandbox.build_image(target)


@pytest.fixture
def write(shop):
    image = shop[1]

    def run(draft, cases, *answers, settings=None, budget=5.0, seconds=60, focus=(), good=GOOD):
        settings = settings or Settings()
        target = replace(shop[0], focus=focus)
        code = "from cart import label, shipping, total\n\n\n" + "\n\n".join([good, *draft])
        api = FakeApi({"code": code, "cases": [case(*c) for c in [GOOD_CASE, *cases]]}, *answers)
        model = Model(
            ApiBackend(api.client()), "claude-opus-5-6", target, gather_context(target), budget
        )
        outcome = write_tests(target, image, model, sandbox.Limits(seconds=seconds), settings)
        assert api.answers == [], "the agent asked for less than expected"
        assert "test_good" in outcome.kept, "a problem in one test must not cost another"
        assert outcome.final_run.all_passed
        return outcome, api

    return run


def case(name, basis="current_behaviour", evidence=""):
    return {"name": name, "basis": basis, "evidence": evidence}


def verdict(name, verdict, quote=""):
    item = {"name": name, "verdict": verdict, "quote": quote, "reason": "Because."}
    return {"verdicts": [item]}


def fix(name, code, basis="current_behaviour", evidence="", imports=()):
    item = {"name": name, "code": code, "imports": list(imports)}
    return {"fixes": [{**item, "basis": basis, "evidence": evidence}]}


def task(api, number):
    """The part of a request that differs between requests."""
    return api.requests[number]["messages"][0]["content"][1]["text"]


def fates(outcome):
    return {item.name: item.fate for item in outcome.set_aside}


# The bug in `total`: it takes the discount off as an amount, not a percentage.
FINDS_BUG = "def test_discount():\n    assert total([200], discount=10) == 180\n"
HIDES_BUG = "def test_discount():\n    assert total([200], discount=10) == 190\n"
BUG_CASE = ("test_discount", "docstring", "less a percentage discount")


def test_good_tests_are_kept_without_more_requests(write):
    outcome, api = write([], [])
    assert outcome.set_aside == []
    assert len(api.requests) == 1


def test_a_bug_is_reported_and_its_test_is_left_alone(write):
    outcome, _ = write(
        [FINDS_BUG],
        [BUG_CASE],
        verdict("test_discount", "code_wrong", "less a percentage discount"),
    )
    assert fates(outcome) == {"test_discount": "possible_bug"}
    assert "== 180" in outcome.set_aside[0].code
    assert "test_discount" not in outcome.code


def test_without_triage_the_same_bug_is_hidden(write):
    """The comparison that the project is about."""
    outcome, _ = write(
        [FINDS_BUG], [BUG_CASE], fix("test_discount", HIDES_BUG), settings=Settings(triage=False)
    )
    assert outcome.set_aside == []
    assert "== 190" in outcome.code


def test_a_repair_cannot_hide_a_bug_without_evidence(write):
    """Triage gets it wrong here. The limits on repair are the second line of defence."""
    evidence = ("docstring", "less a percentage discount")
    wrong_verdict = verdict("test_discount", "test_wrong")
    hide = fix("test_discount", HIDES_BUG, *evidence)
    outcome, api = write([FINDS_BUG], [BUG_CASE], *[wrong_verdict, hide] * 3, wrong_verdict)
    assert fates(outcome) == {"test_discount": "dropped"}
    assert "190" not in outcome.code
    assert "no quoted evidence" in task(api, 4)


def test_a_made_up_quote_is_not_evidence_of_a_bug(write):
    outcome, _ = write(
        [FINDS_BUG], [BUG_CASE], verdict("test_discount", "code_wrong", "Discounts are percentages")
    )
    assert fates(outcome) == {"test_discount": "undecided"}


def test_a_wrong_test_is_repaired_when_the_evidence_is_against_it(write):
    quote = "Shipping is free from 50 upwards."
    outcome, _ = write(
        ["def test_shipping():\n    assert shipping(50) == 5\n"],
        [("test_shipping", "docstring", quote)],
        verdict("test_shipping", "test_wrong", quote),
        fix("test_shipping", "def test_shipping():\n    assert shipping(50) == 0\n",
            "docstring", quote),
    )  # fmt: skip
    assert outcome.set_aside == []
    assert outcome.kept["test_shipping"].basis == "docstring"


def test_invented_names_are_repaired_before_any_run(write):
    outcome, api = write(
        ["from cart import refund\n\n\ndef test_label():\n    assert refund(1) == '1 item'\n"],
        [("test_label",)],
        fix("test_label", "def test_label():\n    assert label(1) == '1 item'\n"),
    )
    assert "test_label" in outcome.kept
    assert "refund" not in outcome.code
    assert "`refund` does not exist in `cart`" in task(api, 1)


def test_a_call_with_an_invented_argument_is_caught(write):
    _, api = write(
        ["def test_label():\n    assert label(1, plural=False) == '1 item'\n"],
        [("test_label",)],
        fix("test_label", "def test_label():\n    assert label(1) == '1 item'\n"),
    )
    assert "can't be called this way" in task(api, 1)


def test_a_test_that_catches_no_fault_gets_one_rewrite(write):
    weak = "def test_label():\n    assert label(2) != 5\n"
    outcome, api = write([weak], [("test_label",)], fix("test_label", weak))
    assert fates(outcome) == {"test_label": "dropped"}
    assert "still passes when the module is broken" in task(api, 1)


def test_an_unstable_test_is_dropped(write):
    flaky = (
        "import os\n\n\ndef test_label():\n"
        "    assert label(1) == '1 item'\n"
        "    assert not os.environ.get('TESTVERDICT_SEED') == '3'\n"
    )
    outcome, _ = write([flaky], [("test_label",)])
    assert fates(outcome) == {"test_label": "dropped"}
    assert "failed 1 of 5 runs" in outcome.set_aside[0].reason


def test_an_endless_test_does_not_take_the_others_down(write):
    outcome, _ = write(
        ["def test_label():\n    while label(1):\n        pass\n    assert False\n"],
        [("test_label",)],
        seconds=8,
    )
    assert fates(outcome) == {"test_label": "undecided"}


def test_a_pause_of_the_computer_is_not_blamed_on_the_tests(write, monkeypatch):
    calls = []

    def pause_once(target, image, code, limits):
        calls.append(code)
        result = sandbox.run_tests(target, image, code, limits)
        return replace(result, timed_out=True) if len(calls) == 1 else result

    monkeypatch.setattr("testverdict.agent.run_tests", pause_once)
    outcome, _ = write([], [])
    assert list(outcome.kept) == ["test_good"]


def test_a_computer_that_stopped_responding_ends_the_run(write, monkeypatch):
    def never_ends(target, image, code, limits):
        return replace(sandbox.run_tests(target, image, code, limits), timed_out=True)

    monkeypatch.setattr("testverdict.agent.run_tests", never_ends)
    with pytest.raises(Stalled, match="Even an empty test"):
        write([], [])


def test_running_out_of_money_keeps_what_is_finished(write):
    # Enough for the draft. The failing test can't be triaged, so it is shown and not judged.
    outcome, _ = write([FINDS_BUG], [BUG_CASE], budget=0.095)
    assert fates(outcome) == {"test_discount": "undecided"}
    assert "--max-cost" in outcome.set_aside[0].reason


def test_only_tests_of_changed_functions_are_kept(write):
    outcome, api = write(
        ["def test_label():\n    assert label(1) == '1 item'\n"],
        [("test_label",)],
        focus=("total",),
    )
    assert fates(outcome) == {"test_label": "dropped"}
    assert "none of the changed code" in outcome.set_aside[0].reason
    assert "Test only these functions, which changed recently: `total`" in task(api, 0)


def test_a_test_must_catch_a_fault_in_the_changed_function(write):
    """It would catch faults in `total`, but only `label` changed."""
    weak = "def test_label():\n    label(2)\n    assert total([1]) == 1\n"
    checks = "def test_good():\n    assert label(1) == '1 item'\n    assert total([10, 20]) == 30\n"
    outcome, api = write(
        [weak], [("test_label",)], fix("test_label", weak), focus=("label",), good=checks
    )
    assert fates(outcome) == {"test_label": "dropped"}
    assert "still passes when the module is broken" in task(api, 1)
