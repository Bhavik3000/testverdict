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


def test_php_dollar_sign_is_not_interpolated():
    # Expected to fail until the module is fixed: OutputPHPFilter does not
    # escape '$', so PHP would interpolate $price inside the double-quoted
    # string and the variable would not hold the original query.
    result = _render(OutputPHPFilter(), 'select', ' ', '$price')

    assert result == '$sql = "select \\$price";'
