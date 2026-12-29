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
    ('select', ' ', "'a\nb'"),
    ('select', ' ', '1', ' ', '-- note\n', 'from', ' ', 'foo'),
])
def test_python_newline_inside_token_gives_valid_code(values):
    # Expected to fail until the module is fixed: a newline inside a
    # non-whitespace token is copied unescaped into a single-quoted literal.
    result = _render(OutputPythonFilter(), *values)

    assert 'sql' in _run_python(result)
