"""Make small deliberate faults in a module, to see which tests notice.

These decide which tests to keep. They are kept simple and separate from the mutation tool that
scores the benchmark, so that the agent is never graded on the faults it was shown.
"""

from __future__ import annotations

import ast
import random
from collections.abc import Iterator, Mapping, Set
from dataclasses import dataclass

COMPARISONS: dict[type[ast.cmpop], str] = {
    ast.Lt: "<=", ast.LtE: "<", ast.Gt: ">=", ast.GtE: ">", ast.Eq: "!=", ast.NotEq: "==",
    ast.Is: "is not", ast.IsNot: "is", ast.In: "not in", ast.NotIn: "in",
}  # fmt: skip
ARITHMETIC: dict[type[ast.operator], str] = {
    ast.Add: "-", ast.Sub: "+", ast.Mult: "/", ast.Div: "*", ast.FloorDiv: "*", ast.Mod: "*",
    ast.Pow: "*", ast.BitAnd: "|", ast.BitOr: "&", ast.LShift: ">>", ast.RShift: "<<",
}  # fmt: skip


@dataclass(frozen=True)
class Mutant:
    line: int
    description: str
    source: str  # the whole module, with the fault


def all_mutants(source: str) -> list[Mutant]:
    data = source.encode()
    starts = [0]
    for line in data.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))

    def at(line: int, column: int) -> int:
        return starts[line - 1] + column

    found = []
    for node, new in _edits(ast.parse(source)):
        assert node.end_lineno is not None and node.end_col_offset is not None
        start, end = at(node.lineno, node.col_offset), at(node.end_lineno, node.end_col_offset)
        old = data[start:end].decode()
        changed = (data[:start] + new.encode() + data[end:]).decode()
        try:
            compile(changed, "<mutant>", "exec")
        except (SyntaxError, ValueError):
            continue
        short_old, short_new = (" ".join(text.split())[:60] for text in (old, new))
        found.append(
            Mutant(node.lineno, f"line {node.lineno}: {short_old} -> {short_new}", changed)
        )
    return found


def choose(
    mutants: list[Mutant], lines_by_test: Mapping[str, Set[int]], each: int = 6, most: int = 60
) -> list[Mutant]:
    """Pick mutants so that every test gets up to `each` on lines it runs.

    Every test gets one before any gets two, so that when there are too many tests for the limit
    as many as possible are still checked.
    """
    shuffled = random.Random(0).sample(mutants, len(mutants))  # the same order every time
    own = {test: [m for m in shuffled if m.line in lines] for test, lines in lines_by_test.items()}
    chosen: dict[Mutant, None] = {}
    for quota in range(1, each + 1):
        for options in sorted(own.values(), key=len):
            if len(chosen) == most:
                return list(chosen)
            if sum(m in chosen for m in options) < quota:
                unused = next((m for m in options if m not in chosen), None)
                if unused:
                    chosen[unused] = None
    return list(chosen)


def _edits(tree: ast.Module) -> Iterator[tuple[ast.expr | ast.stmt, str]]:
    ignored = _annotations_and_docstrings(tree)
    for node in ast.walk(tree):
        if id(node) in ignored:
            continue
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            new = COMPARISONS[type(node.ops[0])]
            yield node, f"({_text(node.left)} {new} {_text(node.comparators[0])})"
        elif isinstance(node, ast.BinOp) and type(node.op) in ARITHMETIC:
            yield node, f"({_text(node.left)} {ARITHMETIC[type(node.op)]} {_text(node.right)})"
        elif isinstance(node, ast.BoolOp):
            word = " or " if isinstance(node.op, ast.And) else " and "
            yield node, "(" + word.join(_text(value) for value in node.values) + ")"
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            yield node, _text(node.operand)
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                yield node, str(not node.value)
            elif isinstance(node.value, int | float):
                yield node, f"({node.value!r} + 1)"
            elif isinstance(node.value, str) and node.value:
                yield node, repr(node.value + "XX")
        elif isinstance(node, ast.If | ast.While | ast.IfExp):
            yield node.test, f"(not {_text(node.test)})"
        elif isinstance(node, ast.Return) and node.value is not None:
            is_none = isinstance(node.value, ast.Constant) and node.value.value is None
            yield node, "return 0" if is_none else "return None"
        elif isinstance(node, ast.Raise):
            yield node, "pass"


def _text(node: ast.expr) -> str:
    return f"({ast.unparse(node)})"


def _annotations_and_docstrings(tree: ast.Module) -> set[int]:
    roots: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns:
            roots.append(node.returns)
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation:
            roots.append(node.annotation)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            roots.append(node.value)
        if isinstance(node, ast.JoinedStr):  # positions inside f-strings vary by Python version
            roots.append(node)
    return {id(inner) for root in roots for inner in ast.walk(root)}
