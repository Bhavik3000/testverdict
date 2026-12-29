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
    ("regex", "expected"), [("[a-z]+", True), ("[a-z]+/[a-z]+", False)]
)
def test_subclass_part_isolating_follows_regex(regex, expected):
    custom = type("CustomConverter", (BaseConverter,), {"regex": regex})

    assert custom.part_isolating is expected
