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


@pytest.mark.parametrize(
    ("regex", "expected"), [("[a-z]+", True), ("[a-z]+/[a-z]+", False)]
)
def test_subclass_part_isolating_follows_regex(regex, expected):
    custom = type("CustomConverter", (BaseConverter,), {"regex": regex})

    assert custom.part_isolating is expected


@pytest.mark.parametrize(
    ("kwargs", "value", "matches"),
    [
        ({}, "a", True),
        ({}, "", False),
        ({}, "a/b", False),
        ({"minlength": 2}, "a", False),
        ({"minlength": 2}, "abcdef", True),
        ({"maxlength": 3}, "abc", True),
        ({"maxlength": 3}, "abcd", False),
        ({"length": 2}, "a", False),
        ({"length": 2}, "ab", True),
        ({"length": 2}, "abc", False),
    ],
)
def test_unicode_length_limits(url_map, kwargs, value, matches):
    converter = UnicodeConverter(url_map, **kwargs)

    assert bool(re.fullmatch(converter.regex, value)) is matches


@pytest.mark.parametrize(
    ("value", "matches"),
    [("about", True), ("foo,bar", True), ("a.b", True), ("axb", False), ("x", False)],
)
def test_any_matches_only_listed_items(url_map, value, matches):
    converter = AnyConverter(url_map, "about", "foo,bar", "a.b")

    assert bool(re.fullmatch(converter.regex, value)) is matches


def test_any_to_url_validates_value(url_map):
    converter = AnyConverter(url_map, "about", "help")

    assert converter.to_url("help") == "help"

    with pytest.raises(ValueError):
        converter.to_url("other")


def test_path_matches_slashes_but_not_leading_slash(url_map):
    converter = PathConverter(url_map)

    assert re.fullmatch(converter.regex, "a/b/c")
    assert not re.fullmatch(converter.regex, "/a")
    assert converter.part_isolating is False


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
def test_integer_to_python_accepts(url_map, kwargs, value, expected):
    converter = IntegerConverter(url_map, **kwargs)

    assert re.fullmatch(converter.regex, value)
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


@pytest.mark.parametrize("value", ["-1", "\u0661", "1.0"])
def test_integer_unsigned_regex_rejects(url_map, value):
    assert not re.fullmatch(IntegerConverter(url_map).regex, value)


def test_integer_over_str_digit_limit_does_not_match(url_map):
    original = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)

    try:
        with pytest.raises(ValidationError):
            IntegerConverter(url_map).to_python("1" * 641)
    finally:
        sys.set_int_max_str_digits(original)


@pytest.mark.parametrize(
    ("kwargs", "value", "expected"),
    [
        ({}, 12, "12"),
        ({"fixed_digits": 4}, 1, "0001"),
        ({"fixed_digits": 4, "signed": True}, -4, "-0004"),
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
        ({"fixed_digits": 2}, 100),
    ],
)
def test_integer_to_url_rejects(url_map, kwargs, value):
    with pytest.raises(ValidationError):
        IntegerConverter(url_map, **kwargs).to_url(value)


@pytest.mark.parametrize(
    ("value", "matches"),
    [
        ("1.5", True),
        ("001.500", True),
        ("4.", False),
        (".4", False),
        ("1e5", False),
        ("inf", False),
        ("nan", False),
        ("-1.0", False),
        ("\u0661.0", False),
    ],
)
def test_float_regex(url_map, value, matches):
    assert bool(re.fullmatch(FloatConverter(url_map).regex, value)) is matches


def test_float_to_python_limits(url_map):
    converter = FloatConverter(url_map, min=-1.5, max=2.5, signed=True)

    assert converter.to_python("-1.5") == -1.5
    assert converter.to_python("2.5") == 2.5

    for value in ("-1.6", "2.6"):
        with pytest.raises(ValidationError):
            converter.to_python(value)


def test_float_to_python_overflow_and_underflow(url_map):
    converter = FloatConverter(url_map)

    assert converter.to_python("0." + "0" * 400 + "1") == 0.0

    with pytest.raises(ValidationError):
        converter.to_python("1" + "0" * 400 + ".0")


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
