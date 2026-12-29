"""Tests for sqlparse.filters.output."""

import pytest

from sqlparse import sql
from sqlparse import tokens as T
from sqlparse.filters.output import (
    OutputFilter,
    OutputPHPFilter,
    OutputPythonFilter,
)


class _Statement:
    """Minimal statement: a list of tokens with a string form."""

    def __init__(self, *values):
        self.tokens = [
            sql.Token(T.Whitespace if value.isspace() else T.Text, value)
            for value in values
        ]
        self._text = ''.join(values)

    def __str__(self):
        return self._text


def _render(output_filter, *values):
    stmt = output_filter.process(_Statement(*values))
    return ''.join(token.value for token in stmt.tokens)


def _run_python(code):
    namespace = {}
    exec(code, {}, namespace)
    return namespace


@pytest.mark.parametrize('values', [
    ('select', ' ', '1', '\n'),
    ('\n', 'select', ' ', '1'),
])
def test_python_surrounding_newline_gives_valid_code(values):
    # Expected to fail until the module is fixed: has_nl is computed from the
    # stripped statement, so no parentheses are added, yet the leading or
    # trailing newline still splits the literal over two lines.
    result = _render(OutputPythonFilter(), *values)

    assert _run_python(result)['sql'].strip() == 'select 1'
