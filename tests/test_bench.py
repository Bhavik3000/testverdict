"""The parts of the benchmark that decide its numbers."""

import ast
from pathlib import Path

import pytest

from bench.__main__ import table_row
from bench.catalogue import entries
from testwarden.errors import TestwardenError


def test_every_module_is_pinned_and_has_its_own_tests():
    for entry in entries("tuning"):
        assert len(entry.commit) == 40
        assert Path(entry.own_tests).name.startswith("test_")


def test_an_unknown_set_is_explained():
    with pytest.raises(TestwardenError, match="tuning"):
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
