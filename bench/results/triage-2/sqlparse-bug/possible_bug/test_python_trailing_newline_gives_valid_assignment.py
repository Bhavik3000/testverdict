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


def test_python_trailing_newline_gives_valid_assignment():
    code = _render(OutputPythonFilter(), 'select 1', '\n')
    namespace = {}

    exec(code, namespace)

    assert namespace['sql'].rstrip() == 'select 1'
