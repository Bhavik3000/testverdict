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


def matches(converter: BaseConverter, value: str) -> bool:
    return re.fullmatch(converter.regex, value) is not None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1.5, "1.5"),
        (3, "3.0"),
        (1e16, "1" + "0" * 16 + ".0"),
        (1.5e20, "15" + "0" * 19 + ".0"),
        (-1.5e20, "-15" + "0" * 19 + ".0"),
        (1e-05, "0.00001"),
        (1.5e-07, "0.00000015"),
        (-1e-05, "-0.00001"),
        (-1.5e-07, "-0.00000015"),
    ],
)
def test_float_to_url_avoids_scientific_notation(url_map, value, expected):
    # The small negative cases fail because of a module bug: the minus sign is
    # treated as a digit and ends up after the leading zeros.
    assert FloatConverter(url_map, signed=True).to_url(value) == expected
