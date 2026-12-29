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


def test_any_item_with_slash_is_not_part_isolating(url_map):
    # Fails because of a module bug: part_isolating is only derived from a class
    # level regex, but AnyConverter sets its regex on the instance.
    converter = AnyConverter(url_map, "a/b", "c")
    assert matches(converter, "a/b")
    assert converter.part_isolating is False
