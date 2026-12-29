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
        ("plain", "plain"),
        ("!$&'()*+,/:;=@", "!$&'()*+,/:;=@"),
        ("a b?c#d%e", "a%20b%3Fc%23d%25e"),
        ("\u00e9", "%C3%A9"),
        (42, "42"),
    ],
)
def test_base_to_url_quotes_path_characters(url_map, value, expected):
    assert BaseConverter(url_map).to_url(value) == expected
