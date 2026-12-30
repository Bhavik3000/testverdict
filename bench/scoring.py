"""Score a test suite by the share of small faults it catches.

The faults come from Cosmic Ray. The agent never sees them: it chooses tests with its own, simpler
faults. The project's own tests are scored on the same faults, for comparison.
"""

from __future__ import annotations

import ast
import random
from collections.abc import Iterator

from cosmic_ray.mutating import mutate_code
from cosmic_ray.plugins import get_operator, operator_names

from testverdict import sandbox
from testverdict.errors import TestverdictError
from testverdict.mutants import Mutant
from testverdict.project import Target

MOST = 100  # faults for each module, picked at random but always the same ones
BATCH = 25


def faults(source: str, most: int = MOST) -> list[Mutant]:
    original = _meaning(source)
    seen = {original}
    found = []
    for name, number, changed in _mutations(source):
        try:
            meaning = _meaning(changed)
        except SyntaxError:
            continue
        if meaning not in seen:
            seen.add(meaning)
            found.append(Mutant(_first_difference(source, changed), f"{name} {number}", changed))
    if len(found) > most:
        found = random.Random(0).sample(found, most)
    return sorted(found, key=lambda fault: (fault.line, fault.description))


def caught(target: Target, image: str, code: str, tried: list[Mutant]) -> list[bool]:
    """Whether the suite fails on each fault. A crash or an endless loop counts as failing."""
    results: list[bool] = []
    while len(results) < len(tried):
        batch = tried[len(results) : len(results) + BATCH]
        # The seed is a run without a fault. It must pass, and shows how long a run takes.
        first, *runs = sandbox.run_repeatedly(
            target, image, code, seeds=[1], mutants=batch, seconds=600
        ) or [None]
        if first is None or first:
            raise TestverdictError(f"The suite fails without any fault: {sorted(first or [])}")
        if not runs:
            raise TestverdictError("The suite is too slow to score.")
        results += [run is None or bool(run) for run in runs]
    return results


def _mutations(source: str) -> Iterator[tuple[str, int, str]]:
    for name in sorted(operator_names()):
        if name.startswith("core/Variable"):  # these need to be told which variables to change
            continue
        number = 0
        while (changed := mutate_code(source, get_operator(name)(), number)) is not None:
            yield name.removeprefix("core/"), number, changed
            number += 1


class _Bare(ast.NodeTransformer):
    """Remove what has no effect when the code runs, so that changes there are not faults."""

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = None
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        self.generic_visit(node)
        node.annotation = ast.Constant(None)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST | None:
        if ast.dump(node.body[0]) == ast.dump(ast.parse("...").body[0]):
            return None  # an @overload; the real function follows it
        node.returns = None
        return self.generic_visit(node)


def _meaning(source: str) -> str:
    return ast.dump(_Bare().visit(ast.parse(source)))


def _first_difference(old: str, new: str) -> int:
    pairs = zip(old.splitlines(), new.splitlines(), strict=False)
    return next((number for number, (a, b) in enumerate(pairs, 1) if a != b), 1)
