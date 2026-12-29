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


def test_integer_over_str_digit_limit_does_not_match(url_map):
    original = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)

    try:
        with pytest.raises(ValidationError):
            IntegerConverter(url_map).to_python("1" * 641)
    finally:
        sys.set_int_max_str_digits(original)
