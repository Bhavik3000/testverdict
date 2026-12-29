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
        ({"signed": True}, float("inf")),
        ({"signed": True}, float("-inf")),
        ({"signed": True}, float("nan")),
        ({}, -1.0),
        ({"min": 1.0}, 0.5),
        ({"max": 1.0}, 1.5),
    ],
)
def test_float_to_url_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        FloatConverter(url_map, **kwargs).to_url(value)
