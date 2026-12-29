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
    ("kwargs", "value", "expected"),
    [
        ({}, "007", 7),
        ({"signed": True}, "-0", 0),
        ({"signed": True}, "-12", -12),
        ({"fixed_digits": 4}, "0001", 1),
        ({"fixed_digits": 4, "signed": True}, "-0004", -4),
        ({"min": 2, "max": 5}, "2", 2),
        ({"min": 2, "max": 5}, "5", 5),
    ],
)
def test_integer_to_python_accepts(url_map, kwargs, value, expected):
    converter = IntegerConverter(url_map, **kwargs)

    assert re.fullmatch(converter.regex, value)
    assert converter.to_python(value) == expected
