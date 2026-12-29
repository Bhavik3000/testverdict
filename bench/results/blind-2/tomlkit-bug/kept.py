from types import MappingProxyType
from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta

import pytest

from tomlkit._utils import escape_string
from tomlkit._utils import merge_dicts
from tomlkit._utils import parse_rfc3339
from tomlkit._utils import validate_comment


@pytest.mark.parametrize(
    "string, expected",
    [
        ("1979-05-27T07:32:00", datetime(1979, 5, 27, 7, 32)),
        ("1979-05-27t07:32:09", datetime(1979, 5, 27, 7, 32, 9)),
        ("1979-05-27 07:32", datetime(1979, 5, 27, 7, 32)),
        ("1979-05-27T07:32:00.5", datetime(1979, 5, 27, 7, 32, 0, 500000)),
        ("1979-05-27T07:32:00.000001", datetime(1979, 5, 27, 7, 32, 0, 1)),
        ("1979-05-27T07:32:00.123456789", datetime(1979, 5, 27, 7, 32, 0, 123456)),
        ("1979-05-27", date(1979, 5, 27)),
        ("07:32:09", time(7, 32, 9)),
        ("23:59", time(23, 59)),
        ("00:00:00.05", time(0, 0, 0, 50000)),
    ],
)
def test_parse_rfc3339_naive_values(string, expected):
    result = parse_rfc3339(string)

    assert type(result) is type(expected)
    assert result == expected
    if isinstance(result, datetime):
        assert result.tzinfo is None


@pytest.mark.parametrize(
    "suffix, offset, name",
    [
        ("Z", timedelta(), "UTC"),
        ("z", timedelta(), "UTC"),
        ("+05:30", timedelta(hours=5, minutes=30), "+05:30"),
        ("-07:45", -timedelta(hours=7, minutes=45), "-07:45"),
    ],
)
def test_parse_rfc3339_timezones(suffix, offset, name):
    result = parse_rfc3339("1979-05-27T07:32:00" + suffix)

    assert result.replace(tzinfo=None) == datetime(1979, 5, 27, 7, 32)
    assert result.utcoffset() == offset
    assert result.tzname() == name


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "string",
    [
        "",
        "not a date",
        "1979-13-01",
        "1979-02-30",
        "24:00:00",
        "07:60:00",
        "1979-05-27T07:32:00+24:00",
        "1979-05-27T",
    ],
)
def test_parse_rfc3339_rejects_invalid_strings(string):
    with pytest.raises(ValueError):
        parse_rfc3339(string)


@pytest.mark.parametrize(
    "comment, multiline",
    [
        ("", False),
        ("plain\ttext \u00e9", False),
        ("one\ntwo", True),
        ("one\r\ntwo\r\n", True),
    ],
)
def test_validate_comment_accepts_allowed_text(comment, multiline):
    assert validate_comment(comment, multiline=multiline) is None


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("comment", ["a\nb", "a\rb", "a\r\nb"])
def test_validate_comment_rejects_line_breaks_by_default(comment):
    with pytest.raises(ValueError, match="line breaks"):
        validate_comment(comment)


@pytest.mark.parametrize(
    "comment, multiline",
    [
        ("a\x00b", False),
        ("a\x1bb", False),
        ("a\x7fb", False),
        ("a\rb", True),
        ("a\r\r\nb", True),
        ("ok\nbad\x0c", True),
    ],
)
def test_validate_comment_rejects_control_characters(comment, multiline):
    with pytest.raises(ValueError, match="control character"):
        validate_comment(comment, multiline=multiline)


@pytest.mark.parametrize(
    "string, expected",
    [
        ("", ""),
        ("plain \u00e9", "plain \u00e9"),
        ('say "hi"', 'say \\"hi\\"'),
        ("a\\nb", "a\\\\nb"),
        ("\b\t\n\f\r", "\\b\\t\\n\\f\\r"),
        ("\x00\x7f", "\\u0000\\u007f"),
        ("\x1b", "\\u001b"),
    ],
)
def test_escape_string_default_sequences(string, expected):
    assert escape_string(string) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "string, sequences, expected",
    [
        ('a"""b', ['"', '"""'], 'a""\\"b'),
        ('a""b', ['"""'], 'a""b'),
        ('"\n\\', ["\\"], '"\n\\\\'),
    ],
)
def test_escape_string_custom_sequences(string, sequences, expected):
    assert escape_string(string, sequences) == expected


@pytest.mark.parametrize("value", ["plain", "with\nnewline"])
def test_escape_string_returns_plain_str_for_subclass(value):
    class Text(str):
        pass

    result = escape_string(Text(value))

    assert type(result) is str


def test_merge_dicts_merges_nested_tables():
    d1 = {"a": {"b": {"c": 1}, "keep": 2}, "x": 1}
    d2 = {"a": {"b": {"d": 3}}, "x": 5, "new": 6}

    merge_dicts(d1, d2)

    assert d1 == {"a": {"b": {"c": 1, "d": 3}, "keep": 2}, "x": 5, "new": 6}
    assert d2 == {"a": {"b": {"d": 3}}, "x": 5, "new": 6}


# Records what the code does now. Nothing in the project says it is right.
def test_merge_dicts_merges_non_dict_mapping():
    d1 = {"a": {"b": 1}}

    merge_dicts(d1, {"a": MappingProxyType({"c": 2})})

    assert d1 == {"a": {"b": 1, "c": 2}}


def test_merge_dicts_extends_plain_lists():
    d1 = {"t": {"aot": [{"a": 1}]}}

    merge_dicts(d1, {"t": {"aot": [{"a": 2}]}})

    assert d1 == {"t": {"aot": [{"a": 1}, {"a": 2}]}}


# Records what the code does now. Nothing in the project says it is right.
def test_merge_dicts_replaces_list_subclasses():
    class Wrapper(list):
        pass

    replacement = Wrapper([2])
    d1 = {"arr": Wrapper([1])}

    merge_dicts(d1, {"arr": replacement})

    assert d1["arr"] is replacement
    assert d1["arr"] == [2]
