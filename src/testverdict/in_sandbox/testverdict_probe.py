"""Find names and calls in a test file that don't exist in the installed packages.

Usage: testverdict_probe.py TEST_FILE RESULTS

It reports only what it is sure of. Names that are assigned again in the file are skipped, and so
are values it can't know without running the tests.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import json
import sys
from types import ModuleType
from typing import Any

UNKNOWN = object()


class Probe(ast.NodeVisitor):
    def __init__(self, tree: ast.Module) -> None:
        self.known: dict[str, Any] = {}
        self.problems: list[dict[str, Any]] = []
        self.scope: str | None = None
        self.expects_error = 0
        for node in tree.body:
            self.load_imports(node)
        for name in rebound_names(tree):
            self.known.pop(name, None)

    def report(self, node: ast.AST, name: str, message: str) -> None:
        self.problems.append(
            {"scope": self.scope, "line": getattr(node, "lineno", 0), "name": name,
             "message": message}
        )  # fmt: skip

    def load_imports(self, node: ast.AST) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                try:
                    module = importlib.import_module(alias.name)
                    self.known[name] = module if alias.asname else sys.modules[name]
                except ImportError as error:
                    self.report(node, name, f"`import {alias.name}` fails: {error}")
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                name = alias.asname or alias.name
                try:
                    module = importlib.import_module(node.module)
                    if alias.name != "*":
                        self.known[name] = member(module, alias.name)
                except (ImportError, AttributeError):
                    text = f"`{alias.name}` does not exist in `{node.module}`."
                    self.report(node, name, text)

    def resolve(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Name):
            return self.known.get(node.id, UNKNOWN)
        if isinstance(node, ast.Attribute):
            owner = self.resolve(node.value)
            if isinstance(owner, (ModuleType, type)):
                try:
                    return member(owner, node.attr)
                except AttributeError:
                    return UNKNOWN
        return UNKNOWN

    def visit_FunctionDef(self, node: Any) -> None:
        outer, self.scope = self.scope, self.scope or node.name
        self.generic_visit(node)
        self.scope = outer

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def visit_With(self, node: Any) -> None:
        # A test may call something wrongly on purpose, to check that it raises.
        raises = any("raises" in ast.dump(item.context_expr) for item in node.items)
        for item in node.items:
            self.visit(item)
        self.expects_error += raises
        for statement in node.body:
            self.visit(statement)
        self.expects_error -= raises

    visit_AsyncWith = visit_With

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.generic_visit(node)
        owner = self.resolve(node.value)
        if isinstance(node.ctx, ast.Load) and isinstance(owner, (ModuleType, type)):
            try:
                member(owner, node.attr)
            except AttributeError:
                if not self.expects_error:
                    text = f"`{ast.unparse(node)}` does not exist."
                    self.report(node, node.attr, text)

    def visit_Call(self, node: ast.Call) -> None:
        self.generic_visit(node)
        target = self.resolve(node.func)
        unpacks = any(isinstance(arg, ast.Starred) for arg in node.args)
        unpacks = unpacks or any(keyword.arg is None for keyword in node.keywords)
        if target is UNKNOWN or unpacks or self.expects_error or not callable(target):
            return
        try:
            signature = inspect.signature(target)
        except (TypeError, ValueError):
            return  # some built-in functions have no signature
        try:
            signature.bind(*node.args, **{str(k.arg): None for k in node.keywords})
        except TypeError as error:
            name = ast.unparse(node.func)
            text = f"`{name}{signature}` can't be called this way: {error}."
            self.report(node, name, text)


def member(owner: Any, name: str) -> Any:
    try:
        return getattr(owner, name)
    except AttributeError:
        if isinstance(owner, ModuleType):
            try:
                return importlib.import_module(owner.__name__ + "." + name)
            except ImportError:
                pass
        raise


def rebound_names(tree: ast.Module) -> set[str]:
    """Names given a second meaning anywhere: parameters, assignments, nested imports."""
    names: set[str] = set()
    top = set(map(id, tree.body))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)) and id(node) not in top:
            names.update(a.asname or a.name.split(".")[0] for a in node.names)
    return names


def main() -> None:
    test_file, results_file = sys.argv[1:]
    with open(test_file, encoding="utf-8") as file:
        tree = ast.parse(file.read())
    probe = Probe(tree)
    probe.visit(tree)
    with open(results_file, "w") as file:
        json.dump(probe.problems, file)


if __name__ == "__main__":
    main()
