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
        ({}, 12, "12"),
        ({"fixed_digits": 4}, 1, "0001"),
        ({"fixed_digits": 4, "signed": True}, -4, "-0004"),
        ({"min": 2, "max": 5}, 2, "2"),
        ({"min": 2, "max": 5}, 5, "5"),
    ],
)
def test_integer_to_url(url_map, kwargs, value, expected):
    assert IntegerConverter(url_map, **kwargs).to_url(value) == expected
