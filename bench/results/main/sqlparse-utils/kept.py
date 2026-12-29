"""Tests for sqlparse.utils."""

import pytest

from sqlparse import utils


class FakeToken:
    """Minimal token offering the attributes that imt() reads."""

    def __init__(self, ttype=None, value=''):
        self.ttype = ttype
        self.value = value

    def match(self, ttype, value):
        return self.ttype == ttype and self.value == value


class Group:
    """Minimal token list offering get_sublists()."""

    def __init__(self, name, *children):
        self.name = name
        self.children = children

    def get_sublists(self):
        return iter(self.children)


class SkippedGroup(Group):
    pass


class Holder:
    offset = 10
    indent = 10


@pytest.mark.parametrize('text, expected', [
    ('a\nb', ['a', 'b']),
    ('a\rb', ['a', 'b']),
    ('a\r\nb', ['a', 'b']),
    ('a\n\nb', ['a', '', 'b']),
    ('a\n\rb', ['a', '', 'b']),
])
def test_split_on_each_newline_style(text, expected):
    assert utils.split_unquoted_newlines(text) == expected


@pytest.mark.parametrize('quoted', [
    "'a\nb'",
    '"a\rb"',
    "'a\r\nb'",
    '"it\'s\nhere"',
    "'say \"\nhi'",
])
def test_split_keeps_newlines_inside_strings(quoted):
    text = 'x ' + quoted + ' y\nz'
    assert utils.split_unquoted_newlines(text) == ['x ' + quoted + ' y', 'z']


@pytest.mark.parametrize('quoted', [
    "'a\\'\nb'",
    '"a\\"\nb"',
])
def test_split_escaped_quote_does_not_close_string(quoted):
    assert utils.split_unquoted_newlines(quoted + '\nz') == [quoted, 'z']


def test_split_escaped_backslash_lets_quote_close_string():
    text = "'a\\\\'\nb"
    assert utils.split_unquoted_newlines(text) == ["'a\\\\'", 'b']


@pytest.mark.parametrize('text, expected', [
    ("it's\nfine", ["it's", 'fine']),
    ('a "b\nc\nd', ['a "b', 'c', 'd']),
    ('"a\n\'b\nc\'\nd', ['"a', "'b\nc'", 'd']),
    ('"\\"\\"\\"\nx', ['"\\"\\"\\"', 'x']),
])
def test_split_treats_unclosed_quote_as_plain_text(text, expected):
    assert utils.split_unquoted_newlines(text) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('text, expected', [
    ('', ['']),
    ('a\n', ['a', '']),
])
def test_split_empty_and_trailing_newline(text, expected):
    assert utils.split_unquoted_newlines(text) == expected


@pytest.mark.parametrize('value, expected', [
    ("'abc'", 'abc'),
    ('"abc"', 'abc'),
    ('`abc`', 'abc'),
    ("''", ''),
    ('abc', 'abc'),
    ('\'abc"', '\'abc"'),
    ("'abc", "'abc"),
    ("abc'", "abc'"),
])
def test_remove_quotes_strips_only_surrounding_quotes(value, expected):
    assert utils.remove_quotes(value) == expected


# Records what the code does now. Nothing in the project says it is right.
def test_remove_quotes_none():
    assert utils.remove_quotes(None) is None


def test_recurse_does_not_descend_into_excluded_classes():
    tree = Group(
        'root',
        Group('a', Group('a1')),
        SkippedGroup('skipped', Group('hidden')),
    )
    seen = []

    @utils.recurse(SkippedGroup)
    def visit(tlist):
        seen.append(tlist.name)

    visit(tree)

    assert sorted(seen) == ['a', 'a1', 'root']


# Records what the code does now. Nothing in the project says it is right.
def test_recurse_visits_children_before_parent():
    tree = Group('root', Group('a', Group('a1')), Group('b'))
    seen = []

    @utils.recurse()
    def visit(tlist):
        seen.append(tlist.name)

    visit(tree)

    assert seen == ['a1', 'a', 'b', 'root']


@pytest.mark.parametrize('classes, expected', [
    (int, False),
    (FakeToken, True),
    ((int, FakeToken), True),
    ((int, str), False),
])
def test_imt_instance_class_or_tuple(classes, expected):
    assert utils.imt(FakeToken(), i=classes) is expected


@pytest.mark.parametrize('pattern, expected', [
    (('kw', 'SELECT'), True),
    (('kw', 'FROM'), False),
    ([('kw', 'FROM'), ('kw', 'SELECT')], True),
    ([('kw', 'FROM'), ('name', 'SELECT')], False),
])
def test_imt_match_pattern(pattern, expected):
    token = FakeToken('kw', 'SELECT')
    assert utils.imt(token, m=pattern) is expected


@pytest.mark.parametrize('types, expected', [
    ({'kw', 'kw.dml'}, True),
    ({'name'}, False),
    (('name', 'kw.dml'), True),
    ([{'name'}, {'kw.dml'}], True),
    ([{'name'}, {'punct'}], False),
])
def test_imt_token_type(types, expected):
    assert utils.imt(FakeToken('kw.dml'), t=types) is expected


# Records what the code does now. Nothing in the project says it is right.
def test_imt_any_criterion_is_enough():
    token = FakeToken('kw', 'SELECT')
    result = utils.imt(token, i=int, m=('kw', 'FROM'), t={'kw'})
    assert result is True


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('token', [None, FakeToken('kw')])
def test_imt_without_match_returns_false(token):
    assert utils.imt(token) is False


# Restoring the value after an exception in the block is not specified
# anywhere, so it is deliberately left untested.
# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize('manager, attr, args, inside', [
    (utils.offset, 'offset', (), 10),
    (utils.offset, 'offset', (4,), 14),
    (utils.indent, 'indent', (), 11),
    (utils.indent, 'indent', (3,), 13),
])
def test_offset_and_indent_apply_only_within_block(manager, attr, args,
                                                   inside):
    holder = Holder()
    with manager(holder, *args):
        assert getattr(holder, attr) == inside
    assert getattr(holder, attr) == 10
