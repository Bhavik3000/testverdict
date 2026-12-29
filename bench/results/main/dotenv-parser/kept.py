import io

import pytest

from dotenv.parser import (
    Binding,
    Error,
    Original,
    Position,
    Reader,
    parse_stream,
)


def parse(text):
    return list(parse_stream(io.StringIO(text)))


def pairs(text):
    return [(b.key, b.value, b.error) for b in parse(text)]


@pytest.mark.parametrize(
    "text,value",
    [
        ("KEY= # comment", ""),
        ("KEY=\t# comment", ""),
        ("KEY=#novalue", "#novalue"),
        ("KEY=a#b", "a#b"),
        ("KEY=a # comment", "a"),
        ("KEY=a  \t  # comment", "a"),
    ],
)
def test_hash_in_unquoted_value(text, value):
    assert pairs(text) == [("KEY", value, False)]


@pytest.mark.parametrize(
    "text,value",
    [
        (r"KEY='a\\'", "a\\"),
        (r'KEY="a\\"', "a\\"),
        (r"KEY='a\'b'", "a'b"),
        (r'KEY="a\"b"', 'a"b'),
        (r'KEY="a\\n"', "a\\n"),
        (r'KEY="a\\\"b"', 'a\\"b'),
    ],
)
def test_backslash_escapes_following_character(text, value):
    assert pairs(text) == [("KEY", value, False)]


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "text,value",
    [
        (r'KEY="a\nb\tc"', "a\nb\tc"),
        (r"KEY='a\nb'", r"a\nb"),
        (r"KEY=a\nb", r"a\nb"),
        ('KEY="é\\n☃"', "é\n☃"),
    ],
)
def test_escape_decoding_depends_on_quoting(text, value):
    assert pairs(text) == [("KEY", value, False)]


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_each_newline_style_counts_once(newline):
    text = newline.join(["a=1", "b=2", "c=3"])

    bindings = parse(text)

    assert [(b.key, b.value) for b in bindings] == [
        ("a", "1"),
        ("b", "2"),
        ("c", "3"),
    ]
    assert [b.original.line for b in bindings] == [1, 2, 3]


@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"])
def test_multiline_quoted_value_advances_line_number(newline):
    text = f'a="x{newline}y"{newline}b=2'

    bindings = parse(text)

    assert [b.value for b in bindings] == [f"x{newline}y", "2"]
    assert [b.original.line for b in bindings] == [1, 3]


def test_position_advance_counts_mixed_newlines():
    position = Position.start()

    position.advance("a\r\nb\rc\nd")

    assert (position.chars, position.line) == (8, 4)


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "text,expected",
    [
        ("export KEY=1", ("KEY", "1")),
        ("export\tKEY=1", ("KEY", "1")),
        ("export=1", ("export", "1")),
        ("exportKEY=1", ("exportKEY", "1")),
        ("'my key'=1", ("my key", "1")),
        ("KEY", ("KEY", None)),
        ("KEY=", ("KEY", "")),
        ("KEY = a b ", ("KEY", "a b")),
        ("# KEY=1", (None, None)),
    ],
)
def test_binding_forms(text, expected):
    assert pairs(text) == [(*expected, False)]


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    "line",
    ["KEY='abc", 'KEY="abc', 'KEY="abc" junk', "=value", r'KEY="abc\"'],
)
def test_malformed_line_is_reported_and_parsing_continues(line):
    bindings = parse(line + "\nb=2\n")

    assert bindings == [
        Binding(None, None, Original(line + "\n", 1), True),
        Binding("b", "2", Original("b=2\n", 2), False),
    ]


def test_originals_reassemble_the_input():
    text = "# c\r\n\r\na=1 # x\nbad='\nexport b=\"2\"\r"

    assert "".join(b.original.string for b in parse(text)) == text


# Records what the code does now. Nothing in the project says it is right.
def test_leading_byte_order_mark_is_ignored():
    assert parse("\ufeffa=1") == [Binding("a", "1", Original("a=1", 1), False)]


# Records what the code does now. Nothing in the project says it is right.
def test_empty_stream_yields_nothing():
    assert parse("") == []


# Records what the code does now. Nothing in the project says it is right.
def test_reading_past_end_raises_error():
    reader = Reader(io.StringIO("ab"))

    with pytest.raises(Error, match="End of string"):
        reader.read(3)
