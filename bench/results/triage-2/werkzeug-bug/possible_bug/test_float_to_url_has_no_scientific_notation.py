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
    ("value", "expected"),
    [
        (1.5, "1.5"),
        (3, "3.0"),
        (1e16, "1" + "0" * 16 + ".0"),
        (1.25e20, "125" + "0" * 18 + ".0"),
        (-1.25e20, "-125" + "0" * 18 + ".0"),
        (1e-7, "0.0000001"),
        (1.5e-7, "0.00000015"),
        (-1e-7, "-0.0000001"),
        (-1.5e-7, "-0.00000015"),
    ],
)
def test_float_to_url_has_no_scientific_notation(url_map, value, expected):
    assert FloatConverter(url_map, signed=True).to_url(value) == expected
