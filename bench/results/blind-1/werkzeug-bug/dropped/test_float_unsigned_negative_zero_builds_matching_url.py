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


def test_float_unsigned_negative_zero_builds_matching_url(url_map):
    # Fails because of a module bug: -0.0 passes the negative value check, but
    # its "-0.0" URL does not match the unsigned converter's own regex.
    converter = FloatConverter(url_map)
    assert matches(converter, converter.to_url(-0.0))
