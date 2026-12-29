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


def test_path_matches_slashes_but_not_leading_slash(url_map):
    converter = PathConverter(url_map)

    assert re.fullmatch(converter.regex, "a/b/c")
    assert not re.fullmatch(converter.regex, "/a")
    assert converter.part_isolating is False
