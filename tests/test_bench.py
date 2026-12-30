"""The parts of the benchmark that decide its numbers."""

import ast
from pathlib import Path

import pytest

from bench.__main__ import SavedDraft, bug_fate, table_row
from bench.catalogue import entries
from testverdict.errors import TestverdictError


def test_every_module_is_pinned_and_has_its_own_tests():
    for entry in [*entries("tuning"), *entries("modules"), *entries("bugs")]:
        assert len(entry.commit) == 40
        assert Path(entry.own_tests).name.startswith("test_")


def test_an_unknown_set_is_explained():
    with pytest.raises(TestverdictError, match="tuning"):
        entries("nothing")


def test_faults_are_repeatable_and_change_what_the_code_does():
    scoring = pytest.importorskip("bench.scoring", exc_type=ImportError)
    source = (
        "from typing import overload\n\n\n"
        "@overload\ndef double(x: int | None) -> int: ...\n"
        "def double(x: int | None = None) -> int | None:\n    return x * 2\n"
    )
    found = scoring.faults(source)
    assert found == scoring.faults(source)
    assert len(scoring.faults(source, most=3)) == 3
    changed = [ast.unparse(ast.parse(fault.source).body[-1].body[0]) for fault in found]
    assert "return x + 2" in changed
    assert "return x * 2" not in changed  # only a type annotation or an overload changed


def test_a_module_with_no_kept_tests_scores_zero():
    result = {
        "entry": {"name": "a"},
        "kept": 0,
        "set_aside": {"test_x": "possible_bug"},
        "coverage": None,
        "list_price_usd": 0.054,
    }
    score = {"faults": ["1", "2"], "own": {"caught": [True, False]}}
    assert table_row(result, score) == "| a | 0 | 1 | none | 0 of 2 | 1 of 2 | $0.05 |"


def test_the_blind_run_starts_from_the_same_draft_then_asks_the_model():
    asked = []

    class Backend:
        billed = False

        def count_tokens(self, request):
            return 5

        def send(self, request, max_tokens):
            asked.append(request)
            return "new"

    saved = {"answer": "{}", "stop_reason": "end_turn", "usage": {}, "list_price_usd": 0.05}
    backend = SavedDraft(Backend(), saved)
    assert backend.send(None, 1).text == "{}"
    assert asked == []
    assert backend.send(None, 1) == "new"


def test_the_sets_have_the_planned_size():
    assert [len(entries(name)) for name in ("tuning", "modules", "bugs")] == [4, 12, 10]
    repos = [entry.repo for entry in entries("bugs")]
    assert len(set(repos)) == len(repos)


def test_a_hidden_bug_outweighs_a_found_one():
    score = {"hides_bug": [], "found_bug": [], "undecided": [], "dropped": []}
    assert bug_fate(score) == "not tested"
    assert bug_fate(score | {"dropped": ["test_a"]}) == "thrown away"
    assert bug_fate(score | {"found_bug": ["test_a"], "dropped": ["test_b"]}) == "reported"
    assert bug_fate(score | {"found_bug": ["test_a"], "hides_bug": ["test_b"]}) == "hidden"
