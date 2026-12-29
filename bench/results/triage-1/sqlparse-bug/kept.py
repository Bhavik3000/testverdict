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


@pytest.mark.parametrize('filter_class, expected', [
    (OutputPythonFilter, "sql = 'select 1;'"),
    (OutputPHPFilter, '$sql = "select 1;";'),
])
def test_single_line_assignment_with_default_name(filter_class, expected):
    assert _render(filter_class(), 'select', ' ', '1;') == expected


def test_python_multiline_is_parenthesised_and_aligned():
    result = _render(OutputPythonFilter('query'),
                     'select', ' ', '*', '\n  ', 'from', ' ', 'foo')

    assert result == "query = ('select * '\n         '  from foo')"
    assert _run_python(result)['query'] == 'select *   from foo'


def test_php_multiline_appends_to_variable():
    result = _render(OutputPHPFilter('query'),
                     'select', ' ', '*', '\n  ', 'from', ' ', 'foo')

    assert result == ('$query  = "select * ";\n'
                      '$query .= "  from foo";')


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('filter_class, first, second', [
    (OutputPythonFilter, "sql = 'a'", "\nsql2 = 'b'"),
    (OutputPHPFilter, '$sql = "a";', '\n$sql2 = "b";'),
])
def test_later_statements_get_numbered_names(filter_class, first, second):
    output_filter = filter_class()

    assert _render(output_filter, 'a') == first
    assert _render(output_filter, 'b') == second


@pytest.mark.parametrize('value', [
    "'foo'",
    'a\\b',
    "'a\\'",
    "\\' + evil + \\'",
])
def test_python_quotes_and_backslashes_round_trip(value):
    result = _render(OutputPythonFilter(), value)

    assert _run_python(result) == {'sql': value}


@pytest.mark.parametrize('value, escaped', [
    ('"foo"', '\\"foo\\"'),
    ('a\\b', 'a\\\\b'),
    ('\\"', '\\\\\\"'),
    ("'foo'", "'foo'"),
])
def test_php_escapes_backslashes_and_double_quotes(value, escaped):
    assert _render(OutputPHPFilter(), value) == '$sql = "' + escaped + '";'


# Records what the code does now. Nothing in the project says it is right.
def test_base_filter_cannot_process_statements():
    with pytest.raises(NotImplementedError):
        OutputFilter().process(_Statement('select'))
