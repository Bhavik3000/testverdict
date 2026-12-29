from datetime import date
from datetime import datetime
from datetime import time
from datetime import timedelta
from types import MappingProxyType

import pytest

from tomlkit._utils import escape_string
from tomlkit._utils import merge_dicts
from tomlkit._utils import parse_rfc3339
from tomlkit._utils import validate_comment


@pytest.mark.parametrize(
    "string, expected",
    [
        ("1979-05-27T07:32:00", datetime(1979, 5, 27, 7, 32)),
        ("1979-05-27t07:32:15", datetime(1979, 5, 27, 7, 32, 15)),
        ("1979-05-27 07:32", datetime(1979, 5, 27, 7, 32)),
        ("1979-05-27", date(1979, 5, 27)),
        ("07:32:15", time(7, 32, 15)),
        ("23:59", time(23, 59)),
    ],
)
def test_parse_rfc3339_returns_naive_values(string, expected):
    result = parse_rfc3339(string)

    assert type(result) is type(expected)
    assert result == expected
    if isinstance(result, datetime):
        assert result.tzinfo is None


@pytest.mark.parametrize(
    "suffix, offset",
    [
        ("Z", timedelta()),
        ("z", timedelta()),
        ("+05:30", timedelta(hours=5, minutes=30)),
        ("-07:45", -timedelta(hours=7, minutes=45)),
    ],
)
def test_parse_rfc3339_applies_timezone(suffix, offset):
    result = parse_rfc3339("1979-05-27T07:32:00" + suffix)

    assert result.utcoffset() == offset
    assert result.replace(tzinfo=None) == datetime(1979, 5, 27, 7, 32)


@pytest.mark.parametrize(
    "fraction, microsecond",
    [("5", 500000), ("000001", 1), ("123456", 123456)],
)
def test_parse_rfc3339_reads_fraction_as_part_of_a_second(fraction, microsecond):
    assert parse_rfc3339("07:32:00." + fraction) == time(7, 32, 0, microsecond)
    assert parse_rfc3339("1979-05-27T07:32:00." + fraction) == datetime(
        1979, 5, 27, 7, 32, 0, microsecond
    )


# Records what the code does now. Nothing in the project says it is right.
def test_parse_rfc3339_truncates_extra_fraction_digits():
    assert parse_rfc3339("07:32:00.1234569") == time(7, 32, 0, 123456)


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "string",
    [
        "",
        "not a date",
        "1979-13-01",
        "1979-02-30",
        "24:00:00",
        "07:60",
        "1979-05-27T07:32:00+24:00",
        "1979-05-27Z",
    ],
)
def test_parse_rfc3339_rejects_invalid_strings(string):
    with pytest.raises(ValueError):
        parse_rfc3339(string)


@pytest.mark.parametrize(
    "comment, multiline",
    [
        ("", False),
        ("a plain\tcomment é", False),
        ("first\nsecond", True),
        ("first\r\nsecond", True),
    ],
)
def test_validate_comment_accepts_allowed_text(comment, multiline):
    assert validate_comment(comment, multiline=multiline) is None


@pytest.mark.parametrize("comment", ["a\nb", "a\rb", "a\r\nb"])
def test_validate_comment_rejects_line_breaks_by_default(comment):
    with pytest.raises(ValueError, match="line breaks"):
        validate_comment(comment)


@pytest.mark.parametrize("multiline", [False, True])
@pytest.mark.parametrize("char", ["\x00", "\x0b", "\x0c", "\x1b", "\x7f"])
def test_validate_comment_rejects_control_characters(char, multiline):
    with pytest.raises(ValueError, match="control character"):
        validate_comment(f"a{char}b", multiline=multiline)


@pytest.mark.parametrize("comment", ["a\rb", "a\r", "a\r\r\nb"])
def test_validate_comment_multiline_rejects_bare_carriage_return(comment):
    with pytest.raises(ValueError, match="control character"):
        validate_comment(comment, multiline=True)


@pytest.mark.parametrize(
    "raw, escaped",
    [
        ("\b", r"\b"),
        ("\t", r"\t"),
        ("\n", r"\n"),
        ("\f", r"\f"),
        ("\r", r"\r"),
        ('"', r"\""),
        ("\\", "\\\\"),
        ("\x1b", r"\u001b"),
        ("\x00", r"\u0000"),
        ("\x7f", r"\u007f"),
    ],
)
def test_escape_string_escapes_basic_string_characters(raw, escaped):
    assert escape_string(f"a{raw}b") == f"a{escaped}b"


def test_escape_string_does_not_escape_its_own_output():
    assert escape_string('\\n"\n') == r"\\n\"\n"


def test_escape_string_matches_triple_quote_as_a_whole():
    result = escape_string('a"""b\\c\nd', escape_sequences={'"""', "\\"})

    assert result == 'a""\\"b\\\\c\nd'


@pytest.mark.parametrize(
    "value, expected", [("plain", "plain"), ("line\nbreak", r"line\nbreak")]
)
def test_escape_string_returns_plain_str_for_subclass(value, expected):
    class SubStr(str):
        pass

    result = escape_string(SubStr(value))

    assert type(result) is str
    assert result == expected


def test_merge_dicts_merges_nested_mappings_in_place():
    d1 = {"a": {"b": {"x": 1}}, "keep": 0}
    d2 = {"a": MappingProxyType({"b": {"y": 2}}), "new": 3}

    merge_dicts(d1, d2)

    assert d1 == {"a": {"b": {"x": 1, "y": 2}}, "keep": 0, "new": 3}


def test_merge_dicts_extends_plain_lists():
    d1 = {"aot": [{"a": 1}]}
    d2 = {"aot": [{"a": 2}]}

    merge_dicts(d1, d2)

    assert d1 == {"aot": [{"a": 1}, {"a": 2}]}
    assert d2 == {"aot": [{"a": 2}]}


# Records what the code does now. Nothing in the project says it is right.
def test_merge_dicts_replaces_list_subclasses():
    class WrappedList(list):
        pass

    replacement = WrappedList([3])
    d1 = {"array": WrappedList([1, 2])}

    merge_dicts(d1, {"array": replacement})

    assert d1["array"] is replacement
    assert d1["array"] == [3]


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "old, new",
    [(1, 2), ({"a": 1}, 5), (5, {"a": 1}), ([1], "text")],
)
def test_merge_dicts_overwrites_mismatched_values(old, new):
    d1 = {"k": old}

    merge_dicts(d1, {"k": new})

    assert d1 == {"k": new}
