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


def test_validation_error_is_value_error():
    assert issubclass(ValidationError, ValueError)


@pytest.mark.parametrize(
    ("regex", "expected"), [("[a-z]+", True), ("[a-z]+/[a-z]+", False)]
)
def test_subclass_part_isolating_follows_regex(regex, expected):
    cls = type("CustomConverter", (BaseConverter,), {"regex": regex})
    assert cls.part_isolating is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a b", "a%20b"),
        ("a?b#c", "a%3Fb%23c"),
        ("100%", "100%25"),
        ("!$&'()*+,:;=@", "!$&'()*+,:;=@"),
        (42, "42"),
    ],
)
def test_base_to_url_quotes_unsafe_characters(url_map, value, expected):
    assert BaseConverter(url_map).to_url(value) == expected


@pytest.mark.parametrize(
    ("kwargs", "value", "expected"),
    [
        ({}, "a", True),
        ({}, "", False),
        ({}, "a/b", False),
        ({"length": 2}, "en", True),
        ({"length": 2}, "e", False),
        ({"length": 2}, "eng", False),
        ({"minlength": 2, "maxlength": 3}, "a", False),
        ({"minlength": 2, "maxlength": 3}, "ab", True),
        ({"minlength": 2, "maxlength": 3}, "abc", True),
        ({"minlength": 2, "maxlength": 3}, "abcd", False),
    ],
)
def test_unicode_length_limits(url_map, kwargs, value, expected):
    assert matches(UnicodeConverter(url_map, **kwargs), value) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("about", True),
        ("foo,bar", True),
        ("a.b", True),
        ("axb", False),
        ("other", False),
    ],
)
def test_any_matches_only_listed_items(url_map, value, expected):
    converter = AnyConverter(url_map, "about", "foo,bar", "a.b")
    assert matches(converter, value) is expected


def test_any_to_url_validates_value(url_map):
    converter = AnyConverter(url_map, "help", "about")
    assert converter.to_url("help") == "help"

    with pytest.raises(ValueError, match="'nope' is not one of 'about', 'help'"):
        converter.to_url("nope")


def test_path_matches_and_builds_slashes(url_map):
    converter = PathConverter(url_map)
    assert matches(converter, "wiki/sub page")
    assert converter.part_isolating is False
    assert converter.to_url("wiki/sub page") == "wiki/sub%20page"


# Records what the code does now. Nothing in the project says it is right.
def test_path_rejects_leading_slash(url_map):
    assert not matches(PathConverter(url_map), "/wiki")


@pytest.mark.parametrize(
    ("kwargs", "value", "expected"),
    [
        ({}, "007", 7),
        ({"signed": True}, "-0", 0),
        ({"signed": True}, "-12", -12),
        ({"fixed_digits": 4}, "0001", 1),
        ({"fixed_digits": 4, "signed": True}, "-0004", -4),
        ({"min": 2, "max": 5}, "2", 2),
        ({"min": 2, "max": 5}, "5", 5),
    ],
)
def test_integer_to_python(url_map, kwargs, value, expected):
    converter = IntegerConverter(url_map, **kwargs)
    assert matches(converter, value)
    assert converter.to_python(value) == expected


@pytest.mark.parametrize(
    ("kwargs", "value"),
    [
        ({"fixed_digits": 4}, "001"),
        ({"fixed_digits": 4}, "00001"),
        ({"min": 2}, "1"),
        ({"max": 5}, "6"),
        ({"max": 0}, "1"),
    ],
)
def test_integer_to_python_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        IntegerConverter(url_map, **kwargs).to_python(value)


@pytest.mark.parametrize("value", ["-1", "+1", "1.0", "\u0661"])
def test_integer_unsigned_regex_rejects(url_map, value):
    assert not matches(IntegerConverter(url_map), value)


def test_integer_over_str_digit_limit_is_rejected(url_map):
    old_limit = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)

    try:
        with pytest.raises(ValidationError):
            IntegerConverter(url_map).to_python("1" * 641)
    finally:
        sys.set_int_max_str_digits(old_limit)


@pytest.mark.parametrize(
    ("kwargs", "value", "expected"),
    [
        ({}, 7, "7"),
        ({"fixed_digits": 4}, 1, "0001"),
        ({"fixed_digits": 4, "signed": True}, -4, "-0004"),
        ({"fixed_digits": 4}, 9999, "9999"),
        ({"min": 2, "max": 5}, 2, "2"),
        ({"min": 2, "max": 5}, 5, "5"),
    ],
)
def test_integer_to_url(url_map, kwargs, value, expected):
    assert IntegerConverter(url_map, **kwargs).to_url(value) == expected


@pytest.mark.parametrize(
    ("kwargs", "value"),
    [
        ({}, -1),
        ({"min": 2}, 1),
        ({"max": 5}, 6),
        ({"fixed_digits": 4}, 10000),
        ({"fixed_digits": 4, "signed": True}, -10000),
    ],
)
def test_integer_to_url_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        IntegerConverter(url_map, **kwargs).to_url(value)


@pytest.mark.parametrize(
    "value", ["4", "4.", ".4", "1.0e5", "inf", "nan", "-1.0", "\u0661.0"]
)
def test_float_unsigned_regex_rejects(url_map, value):
    assert not matches(FloatConverter(url_map), value)


@pytest.mark.parametrize(
    ("kwargs", "value", "expected"),
    [
        ({}, "001.500", 1.5),
        ({"signed": True}, "-2.5", -2.5),
        ({}, "0." + "0" * 400 + "1", 0.0),
        ({"min": 1.5, "max": 2.5}, "1.5", 1.5),
        ({"min": 1.5, "max": 2.5}, "2.5", 2.5),
    ],
)
def test_float_to_python(url_map, kwargs, value, expected):
    converter = FloatConverter(url_map, **kwargs)
    assert matches(converter, value)
    assert converter.to_python(value) == expected


@pytest.mark.parametrize(
    ("kwargs", "value"),
    [
        ({}, "1" + "0" * 400 + ".0"),
        ({"min": 1.5}, "1.4"),
        ({"max": 2.5}, "2.6"),
    ],
)
def test_float_to_python_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        FloatConverter(url_map, **kwargs).to_python(value)


@pytest.mark.parametrize(
    ("kwargs", "value"),
    [
        ({}, float("inf")),
        ({"signed": True}, float("-inf")),
        ({}, float("nan")),
        ({}, -1.0),
        ({"min": 1.5}, 1.4),
        ({"max": 2.5}, 2.6),
    ],
)
def test_float_to_url_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        FloatConverter(url_map, **kwargs).to_url(value)


@pytest.mark.parametrize(
    "value",
    [
        "12345678-1234-5678-9abc-def012345678",
        "12345678-1234-5678-9ABC-DEF012345678",
    ],
)
def test_uuid_round_trip(url_map, value):
    converter = UUIDConverter(url_map)
    assert matches(converter, value)
    result = converter.to_python(value)
    assert result == uuid.UUID("12345678-1234-5678-9abc-def012345678")
    assert converter.to_url(result) == "12345678-1234-5678-9abc-def012345678"


@pytest.mark.parametrize(
    "value",
    [
        "12345678123456789abcdef012345678",
        "12345678-1234-5678-9abc-def01234567",
        "g2345678-1234-5678-9abc-def012345678",
    ],
)
def test_uuid_regex_rejects_non_uuid_strings(url_map, value):
    assert not matches(UUIDConverter(url_map), value)
