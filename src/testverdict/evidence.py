"""Decide what counts as evidence for how a module should behave, and check quotes against it."""

from __future__ import annotations

import ast
import io
import tokenize

from testverdict.project import ContextFile, Target

SHORTEST_QUOTE = 6  # letters and symbols; shorter quotes match almost anything


class Evidence:
    """The parts of the files that say what the module should do.

    From the module that is its docstrings, comments and signatures. Its other code is left out:
    quoting what the code does can't show that the code is right.
    """

    def __init__(self, target: Target, context: list[ContextFile]) -> None:
        parts = [*_stated_intent(target.source), *(item.text for item in context)]
        self._text = "\n".join(_squeeze(part) for part in parts)

    def supports(self, quote: str) -> bool:
        """Whether these exact words appear, ignoring spacing and surrounding quote marks."""
        wanted = _squeeze(quote).strip("\"'`# ")
        return len(wanted) >= SHORTEST_QUOTE and wanted in self._text


def _stated_intent(source: str) -> list[str]:
    tree = ast.parse(source)
    lines = source.splitlines()
    parts = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        parts.append(ast.get_docstring(node) or "")
        if not isinstance(node, ast.Module):
            header = lines[node.lineno - 1 : node.body[0].lineno - 1] or [lines[node.lineno - 1]]
            parts.append("\n".join(header))
    # Comment blocks are joined, so that a quote can run over several lines.
    block: list[str] = []
    last_line = 0
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            if token.start[0] != last_line + 1:
                parts.append(" ".join(block))
                block = []
            block.append(token.string.lstrip("#: "))
            last_line = token.start[0]
    return [*parts, " ".join(block)]


def _squeeze(text: str) -> str:
    return " ".join(text.split())
