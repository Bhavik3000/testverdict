from __future__ import annotations

import re
import sys
import uuid

import pytest

from werkzeug.routing.converters import AnyConverter
from werkzeug.routing.converters import BaseConverter
from werkzeug.routing.converters import FloatConverter
from werkzeug.routing.converters import IntegerConverter
from werkzeug.routing.converters import PathConverter
from werkzeug.routing.converters import UnicodeConverter
from werkzeug.routing.converters import UUIDConverter
from werkzeug.routing.converters import ValidationError
from werkzeug.routing.map import Map


@pytest.fixture()
def url_map() -> Map:
    return Map()


@pytest.mark.parametrize(
    ("kwargs", "value", "matches"),
    [
        ({}, "a", True),
        ({}, "", False),
        ({}, "a/b", False),
        ({"minlength": 2}, "a", False),
        ({"minlength": 2}, "abcdef", True),
        ({"maxlength": 3}, "abc", True),
        ({"maxlength": 3}, "abcd", False),
        ({"length": 2}, "a", False),
        ({"length": 2}, "ab", True),
        ({"length": 2}, "abc", False),
    ],
)
def test_unicode_length_limits(url_map, kwargs, value, matches):
    converter = UnicodeConverter(url_map, **kwargs)

    assert bool(re.fullmatch(converter.regex, value)) is matches
