"""Edit a generated test file one test at a time, leaving everything else as it was."""

from __future__ import annotations

import ast
from collections.abc import Collection

from testverdict.errors import TestverdictError

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


def tests_in(code: str) -> dict[str, FunctionNode]:
    """The top-level test functions, by name."""
    return {
        node.name: node
        for node in ast.parse(code).body
        if isinstance(node, FunctionNode) and node.name.startswith("test")
    }


def check_layout(code: str) -> None:
    """Refuse files this module can't edit safely."""
    body = ast.parse(code).body
    if any(isinstance(node, ast.ClassDef) and node.name.startswith("Test") for node in body):
        raise TestverdictError("The model's file has test classes; only functions are supported.")
    names = [
        node.name
        for node in body
        if isinstance(node, FunctionNode) and node.name.startswith("test")
    ]
    if not names:
        raise TestverdictError("The model's file has no top-level test functions.")
    if len(names) != len(set(names)):
        raise TestverdictError("The model's file defines the same test twice.")


def source_of(code: str, name: str) -> str:
    start, end = _span(tests_in(code)[name])
    return "".join(code.splitlines(keepends=True)[start:end])


def replace_test(code: str, name: str, new: str) -> str:
    start, end = _span(tests_in(code)[name])
    lines = code.splitlines(keepends=True)
    return "".join([*lines[:start], new.strip("\n") + "\n", *lines[end:]])


def without(code: str, names: Collection[str]) -> str:
    """Remove tests. Shared imports, fixtures and helpers stay."""
    lines = code.splitlines(keepends=True)
    tests = tests_in(code)
    for start, end in sorted((_span(tests[name]) for name in names), reverse=True):
        while end < len(lines) and not lines[end].strip():
            end += 1
        del lines[start:end]
    return "".join(lines).rstrip("\n") + "\n"


def only(code: str, names: Collection[str]) -> str:
    return without(code, [name for name in tests_in(code) if name not in names])


def label(code: str, names: Collection[str], comment: str) -> str:
    """Put a comment above some of the tests."""
    lines = code.splitlines(keepends=True)
    tests = tests_in(code)
    for start in sorted((_span(tests[name])[0] for name in names), reverse=True):
        lines.insert(start, f"# {comment}\n")
    return "".join(lines)


def add_imports(code: str, imports: list[str]) -> str:
    """Add import lines, after any docstring and `from __future__` lines."""
    present = {ast.unparse(node) for node in ast.parse(code).body}
    new = []
    for line in imports:
        nodes = ast.parse(line).body
        if not nodes or not all(isinstance(n, ast.Import | ast.ImportFrom) for n in nodes):
            raise ValueError(f"not an import: {line}")
        new += [ast.unparse(n) for n in nodes if ast.unparse(n) not in present]
    at = 0
    for index, node in enumerate(ast.parse(code).body):
        docstring = index == 0 and isinstance(node, ast.Expr)
        future = isinstance(node, ast.ImportFrom) and node.module == "__future__"
        if not (docstring or future):
            break
        at = node.end_lineno or 0
    lines = code.splitlines(keepends=True)
    return "".join([*lines[:at], *(f"{line}\n" for line in dict.fromkeys(new)), *lines[at:]])


def drop_imported_name(code: str, name: str) -> str:
    """Remove one imported name, wherever it is imported at the top level."""
    lines = code.splitlines(keepends=True)
    for node in reversed(ast.parse(code).body):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        kept = [a for a in node.names if (a.asname or a.name.split(".")[0]) != name]
        if len(kept) == len(node.names):
            continue
        end = node.end_lineno or node.lineno
        node.names = kept
        lines[node.lineno - 1 : end] = [ast.unparse(node) + "\n"] if kept else []
    return "".join(lines)


def users_of(code: str, name: str) -> list[str]:
    """Tests that use a module-level name, directly or through a fixture or helper."""
    uses = {
        node.name: {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        | {a.arg for n in ast.walk(node) if isinstance(n, FunctionNode) for a in n.args.args}
        for node in ast.parse(code).body
        if isinstance(node, FunctionNode | ast.ClassDef)
    }
    reached = {name}
    while True:
        more = {owner for owner, used in uses.items() if used & reached} - reached
        if not more:
            return [test for test in tests_in(code) if test in reached]
        reached |= more


def _span(node: FunctionNode) -> tuple[int, int]:
    """Zero-based first line, decorators included, and the line after the last."""
    first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
    return first - 1, node.end_lineno or node.lineno
