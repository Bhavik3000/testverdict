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


@pytest.mark.parametrize('value', ["'", '"', '`'])
def test_remove_quotes_keeps_lone_quote(value):
    assert utils.remove_quotes(value) == value


# Restoring the value after an exception in the block is not specified
# anywhere, so it is deliberately left untested.
