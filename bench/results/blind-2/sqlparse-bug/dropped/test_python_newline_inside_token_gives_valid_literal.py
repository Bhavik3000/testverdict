import ast

import pytest

from sqlparse import sql
from sqlparse import tokens as T
from sqlparse.filters.output import (
    OutputFilter,
    OutputPHPFilter,
    OutputPythonFilter,
)


class _Stmt:
    """Minimal statement: a token list whose str() is the SQL text."""

    def __init__(self, *values):
        self.tokens = [
            sql.Token(T.Whitespace if value.isspace() else T.Text, value)
            for value in values
        ]

    def __str__(self):
        return ''.join(token.value for token in self.tokens)


def _render(output_filter, *values):
    stmt = output_filter.process(_Stmt(*values))
    return ''.join(token.value for token in stmt.tokens)


def _python_value(code):
    """Evaluate the string literal on the right side of the assignment."""
    return ast.literal_eval(code.split('=', 1)[1].strip())


def test_python_newline_inside_token_gives_valid_literal():
    # Expected to fail until output.py is fixed: a newline inside a
    # non-whitespace token is emitted raw into a single-quoted literal.
    code = _render(OutputPythonFilter(), 'select', ' ', "'a\nb'")

    try:
        value = _python_value(code)
    except SyntaxError as exc:
        pytest.fail(f'generated literal is not valid Python ({exc.msg}): {code!r}')

    assert value == "select 'a\nb'"
