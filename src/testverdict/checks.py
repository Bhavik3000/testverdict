"""Find tests that can't be trusted, by reading them. Nothing here runs the code."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Literal

from testverdict.suite import FunctionNode, tests_in

Kind = Literal["no_assertion", "always_true", "only_mocks", "skipped", "reads_source"]

RAISES = {"raises", "warns", "deprecated_call"}
SKIPS = {"skip", "skipif", "xfail", "importorskip"}
SOURCE_READERS = {"getsource", "getsourcelines", "getsourcefile"}


@dataclass(frozen=True)
class Problem:
    test: str
    kind: Kind
    message: str


def find_problems(code: str, module_file: str) -> list[Problem]:
    """At most one problem per test, the most serious first."""
    helpers = {node.name: node for node in ast.parse(code).body if isinstance(node, FunctionNode)}
    found = (_first_problem(test, helpers, module_file) for test in tests_in(code).values())
    return [problem for problem in found if problem]


def assertion_texts(test: FunctionNode) -> list[str]:
    """What a test checks, in a form that can be compared before and after a rewrite."""
    return sorted(ast.unparse(node) for node in [*_assertions(test), *_mock_assertions(test)])


def _first_problem(
    test: FunctionNode, helpers: dict[str, FunctionNode], module_file: str
) -> Problem | None:
    names = {_last_name(node) for node in ast.walk(test) if isinstance(node, ast.Attribute)}
    names |= {node.id for node in ast.walk(test) if isinstance(node, ast.Name)}
    texts = [
        n.value for n in ast.walk(test) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]

    if skips := names & SKIPS:
        return Problem(test.name, "skipped", f"It uses {min(skips)}, so it may never run.")
    if names & SOURCE_READERS or "__file__" in names or any(module_file in t for t in texts):
        return Problem(
            test.name, "reads_source", "It reads the module's source file, not its behaviour."
        )

    # An assertion in a helper the test calls counts too.
    scopes = [test, *(helpers[name] for name in names if name in helpers and name != test.name)]
    assertions = [item for scope in scopes for item in _assertions(scope)]
    if not assertions:
        if any(_mock_assertions(scope) for scope in scopes):
            return Problem(
                test.name, "only_mocks", "It only checks how a mock was called, not any result."
            )
        return Problem(test.name, "no_assertion", "It asserts nothing.")
    if all(_is_always_true(item) for item in assertions):
        return Problem(test.name, "always_true", "Its assertions are true whatever the code does.")
    return None


def _assertions(scope: ast.AST) -> list[ast.AST]:
    return [node for node in ast.walk(scope) if isinstance(node, ast.Assert) or _is_raises(node)]


def _is_raises(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _last_name(node.func) in RAISES


def _mock_assertions(scope: ast.AST) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(scope)
        if isinstance(node, ast.Call) and _last_name(node.func).startswith("assert_")
    ]


def _is_always_true(assertion: ast.AST) -> bool:
    if not isinstance(assertion, ast.Assert):
        return False
    test = assertion.test
    if isinstance(test, ast.Constant) and not test.value:
        return False  # `assert False` marks a line that must not be reached
    if not any(isinstance(n, ast.Name | ast.Call) for n in ast.walk(test)):
        return True  # built from literals alone
    if isinstance(test, ast.Tuple):
        return True  # `assert (x, "message")`
    return (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq | ast.Is | ast.LtE | ast.GtE)
        and ast.dump(test.left) == ast.dump(test.comparators[0])
        and not any(isinstance(n, ast.Call) for n in ast.walk(test))
    )


def _last_name(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""
