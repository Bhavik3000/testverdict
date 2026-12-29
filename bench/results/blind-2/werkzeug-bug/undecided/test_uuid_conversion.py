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
    "text",
    [
        "12345678-1234-5678-abcd-1234567890ab",
        "12345678-1234-5678-ABCD-1234567890AB",
    ],
)
def test_uuid_conversion(url_map, text):
    converter = UUIDConverter(url_map)

    assert re.fullmatch(converter.regex, text)
    value = converter.to_python(text)
    assert value == uuid.UUID(text)
    assert converter.to_url(value) == text.lower()
