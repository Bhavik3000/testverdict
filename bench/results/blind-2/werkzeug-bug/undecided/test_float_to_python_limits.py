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


def test_float_to_python_limits(url_map):
    converter = FloatConverter(url_map, min=-1.5, max=2.5, signed=True)

    assert converter.to_python("-1.5") == -1.5
    assert converter.to_python("2.5") == 2.5

    for value in ("-1.6", "2.6"):
        with pytest.raises(ValidationError):
            converter.to_python(value)
