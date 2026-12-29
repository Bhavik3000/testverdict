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


def test_float_to_url_rejects_int_too_large_for_float(url_map):
    # Fails because of a module bug: float(value) raises OverflowError before
    # any validation can raise ValidationError.
    with pytest.raises(ValidationError):
        FloatConverter(url_map).to_url(10**400)
