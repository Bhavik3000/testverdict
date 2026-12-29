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


def test_float_to_python_overflow_and_underflow(url_map):
    converter = FloatConverter(url_map)

    assert converter.to_python("0." + "0" * 400 + "1") == 0.0

    with pytest.raises(ValidationError):
        converter.to_python("1" + "0" * 400 + ".0")
