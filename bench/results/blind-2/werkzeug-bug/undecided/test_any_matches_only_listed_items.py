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
    [("about", True), ("foo,bar", True), ("a.b", True), ("axb", False), ("x", False)],
)
def test_any_matches_only_listed_items(url_map, value, matches):
    converter = AnyConverter(url_map, "about", "foo,bar", "a.b")

    assert bool(re.fullmatch(converter.regex, value)) is matches
