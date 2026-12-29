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


@pytest.mark.parametrize('filter_class, expected', [
    (OutputPythonFilter, "sql = 'select 1'"),
    (OutputPHPFilter, '$sql = "select 1";'),
])
def test_single_line_assignment(filter_class, expected):
    assert _render(filter_class(), 'select', ' ', '1') == expected


def test_python_multiline_is_parenthesised_and_aligned():
    code = _render(OutputPythonFilter(), 'select *', '\n', 'from foo')

    assert code == ("sql = ('select * '\n"
                    "       'from foo')")
    assert _python_value(code) == 'select * from foo'


def test_php_multiline_appends_to_variable():
    code = _render(OutputPHPFilter(), 'select *', '\n', 'from foo')

    assert code == ('$sql  = "select * ";\n'
                    '$sql .= "from foo";')


@pytest.mark.parametrize('filter_class, expected', [
    (OutputPythonFilter, ("query = ('select a '\n"
                          "         '  from b')")),
    (OutputPHPFilter, ('$query  = "select a ";\n'
                       '$query .= "  from b";')),
])
def test_indentation_after_line_break_is_kept(filter_class, expected):
    output_filter = filter_class('query')

    assert _render(output_filter, 'select a', '\n  ', 'from b') == expected


@pytest.mark.parametrize('text', [
    "'abc'",
    'a\\b',
    "\\'",
    "'\\'; import os #",
    'trailing\\',
])
def test_python_literal_round_trips_quotes_and_backslashes(text):
    code = _render(OutputPythonFilter(), 'select', ' ', text)

    assert _python_value(code) == 'select ' + text


@pytest.mark.parametrize('text, escaped', [
    ('"abc"', '\\"abc\\"'),
    ('a\\b', 'a\\\\b'),
    ('\\"', '\\\\\\"'),
    ('trailing\\', 'trailing\\\\'),
    ("'abc'", "'abc'"),
])
def test_php_escapes_backslashes_and_double_quotes(text, escaped):
    code = _render(OutputPHPFilter(), text)

    assert code == '$sql = "' + escaped + '";'


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('filter_class, first, second', [
    (OutputPythonFilter, "sql = 'a'", "\nsql2 = 'b'"),
    (OutputPHPFilter, '$sql = "a";', '\n$sql2 = "b";'),
])
def test_later_statements_get_numbered_variables(filter_class, first, second):
    output_filter = filter_class()

    assert _render(output_filter, 'a') == first
    assert _render(output_filter, 'b') == second


# Records what the code does now. Nothing in the project says it is right.
def test_base_filter_does_not_implement_processing():
    with pytest.raises(NotImplementedError):
        OutputFilter().process(_Stmt('select 1'))
