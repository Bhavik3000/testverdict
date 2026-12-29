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
    ("kwargs", "value"),
    [
        ({"fixed_digits": 4}, "001"),
        ({"fixed_digits": 4}, "00001"),
        ({"min": 2}, "1"),
        ({"max": 5}, "6"),
        ({"max": 0}, "1"),
    ],
)
def test_integer_to_python_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        IntegerConverter(url_map, **kwargs).to_python(value)
