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
    ("value", "matches"),
    [
        ("1.5", True),
        ("001.500", True),
        ("4.", False),
        (".4", False),
        ("1e5", False),
        ("inf", False),
        ("nan", False),
        ("-1.0", False),
        ("\u0661.0", False),
    ],
)
def test_float_regex(url_map, value, matches):
    assert bool(re.fullmatch(FloatConverter(url_map).regex, value)) is matches
