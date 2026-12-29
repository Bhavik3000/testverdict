import io

import pytest

from tomlkit.api import TOMLDocument
from tomlkit.api import aot
from tomlkit.api import array
from tomlkit.api import boolean
from tomlkit.api import comment
from tomlkit.api import date
from tomlkit.api import datetime
from tomlkit.api import document
from tomlkit.api import dump
from tomlkit.api import dumps
from tomlkit.api import float_
from tomlkit.api import inline_table
from tomlkit.api import integer
from tomlkit.api import item
from tomlkit.api import key
from tomlkit.api import key_value
from tomlkit.api import load
from tomlkit.api import loads
from tomlkit.api import nl
from tomlkit.api import parse
from tomlkit.api import register_encoder
from tomlkit.api import string
from tomlkit.api import table
from tomlkit.api import time
from tomlkit.api import unregister_encoder
from tomlkit.api import value
from tomlkit.api import ws
from tomlkit.exceptions import ConvertError
from tomlkit.exceptions import UnexpectedCharError


@pytest.mark.parametrize(
    "source",
    ["# top\nb  =  1 # one\n\n[t]\na = 'x'\n", b"# top\nb  =  1\n"],
)
def test_parse_and_loads_give_document_that_keeps_layout(source):
    expected = source.decode() if isinstance(source, bytes) else source

    for doc in (parse(source), loads(source)):
        assert isinstance(doc, TOMLDocument)
        assert dumps(doc) == expected


@pytest.mark.parametrize("stream", [io.StringIO("a = 1\n"), io.BytesIO(b"a = 1\n")])
def test_load_reads_text_and_binary_streams(stream):
    assert load(stream) == {"a": 1}


@pytest.mark.parametrize(
    "sort_keys, expected",
    [(False, "b = 1\na = 2\n"), (True, "a = 2\nb = 1\n")],
)
def test_dump_writes_mapping_with_requested_order(sort_keys, expected):
    fp = io.StringIO()

    dump({"b": 1, "a": 2}, fp, sort_keys=sort_keys)

    assert fp.getvalue() == expected


def test_dumps_sorts_parsed_document():
    doc = parse("b = 1\na = 2\n")

    assert dumps(doc, sort_keys=True) == "a = 2\nb = 1\n"


@pytest.mark.parametrize(
    "factory, expected",
    [(table, "a = 2\nb = 1\n"), (inline_table, "{a = 2, b = 1}")],
)
def test_dumps_sorts_table_items(factory, expected):
    data = factory()
    data.update({"b": 1})
    data.update({"a": 2})

    assert dumps(data, sort_keys=True) == expected


def test_dumps_uses_as_string_of_wrapper_object():
    class Wrapper:
        def __init__(self, doc):
            self.as_string = doc.as_string

    source = "a  =  1 # keep\n"

    assert dumps(Wrapper(parse(source))) == source


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("data", [1, "a = 1", [("a", 1)], None])
def test_dumps_rejects_non_mapping(data):
    with pytest.raises(TypeError):
        dumps(data)


def test_document_returns_new_empty_instance():
    first = document()
    second = document()
    first["a"] = 1

    assert isinstance(second, TOMLDocument)
    assert dumps(second) == ""


@pytest.mark.parametrize(
    "raw, number",
    [
        ("0", 0),
        ("-17", -17),
        ("+99", 99),
        ("1_000", 1000),
        ("0xDEAD_beef", 0xDEADBEEF),
        ("0o755", 493),
        ("0b1010", 10),
    ],
)
def test_integer_from_string_preserves_text(raw, number):
    result = integer(raw)

    assert result == number
    assert result.as_string() == raw


@pytest.mark.parametrize(
    "raw",
    ["", "01", "1__000", "_1", "1_", "0X1F", "+0x1", "-0b1", " 1", "1\n", "1.0"],
)
def test_integer_rejects_invalid_literal(raw):
    with pytest.raises(ValueError):
        integer(raw)


@pytest.mark.parametrize("factory, raw", [(integer, 42), (float_, 1.5)])
def test_number_from_number(factory, raw):
    result = factory(raw)

    assert result == raw
    assert result.as_string() == str(raw)


def test_float_from_string():
    assert float_("2.5") == 2.5


@pytest.mark.parametrize(
    "raw, rendered",
    [("true", "true"), ("false", "false"), (True, "true"), (False, "false")],
)
def test_boolean(raw, rendered):
    assert boolean(raw).as_string() == rendered


@pytest.mark.parametrize(
    "raw, options",
    [
        ('say "hi" \\ bye', {}),
        ("line1\nline2\ttab\x00", {}),
        ('three """ quotes', {"multiline": True}),
        ("\nstarts with newline", {"multiline": True}),
        ("\nstarts with newline", {"literal": True, "multiline": True}),
        ("C:\\new\\table", {"literal": True}),
    ],
)
def test_string_round_trips_through_toml(raw, options):
    rendered = string(raw, **options).as_string()

    assert parse(f"k = {rendered}\n")["k"] == raw


def test_string_without_escaping_uses_text_verbatim():
    assert string("a\\nb", escape=False).as_string() == '"a\\nb"'


@pytest.mark.parametrize(
    "factory, raw",
    [
        (date, "2024-02-29"),
        (time, "23:59:58"),
        (datetime, "2024-02-29T23:59:58+05:30"),
    ],
)
def test_temporal_item_from_string(factory, raw):
    result = factory(raw)

    assert result.as_string() == raw
    assert result.isoformat() == raw


@pytest.mark.parametrize(
    "factory, raw",
    [
        (date, "2024-02-29T00:00:00"),
        (date, "12:00:00"),
        (date, "2023-02-29"),
        (time, "2024-01-01"),
        (time, "2024-01-01T12:00:00"),
        (datetime, "2024-01-01"),
        (datetime, "12:00:00"),
    ],
)
def test_temporal_item_rejects_wrong_or_impossible_value(factory, raw):
    with pytest.raises(ValueError):
        factory(raw)


def test_array_from_string_and_by_extending():
    assert array("[1, 2, 3]").as_string() == "[1, 2, 3]"

    built = array()
    built.extend([1, 2, 3])

    assert built.as_string() == "[1, 2, 3]"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("raw", ["1", '"[]"', "{a = 1}"])
def test_array_rejects_non_array(raw):
    with pytest.raises(ValueError):
        array(raw)


def test_super_table_renders_only_child_header():
    doc = document()
    foo = table(True)
    bar = table()
    bar.update({"x": 1})
    foo.append("bar", bar)
    doc.append("foo", foo)

    assert doc.as_string().rstrip("\n") == "[foo.bar]\nx = 1"


def test_inline_table_renders_on_one_line():
    result = inline_table()
    result.update({"x": 1, "y": 2})

    assert result.as_string() == "{x = 1, y = 2}"


def test_aot_renders_array_of_tables():
    doc = document()
    tables = aot()
    tables.append(item({"x": 1}))
    doc.append("foo", tables)

    assert doc.as_string().rstrip("\n") == "[[foo]]\nx = 1"


def test_key_builds_simple_and_dotted_keys():
    doc = document()
    doc.append(key("foo"), 1)
    doc.append(key(["bar", "baz"]), 2)

    assert doc.as_string().rstrip("\n") == "foo = 1\nbar.baz = 2"


@pytest.mark.parametrize(
    "raw, expected",
    [("1", 1), ("true", True), ("[1, 2, 3]", [1, 2, 3])],
)
def test_value_parses_simple_value(raw, expected):
    assert value(raw) == expected


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("raw", ["1 2", "true x", "[1] ]"])
def test_value_rejects_trailing_content(raw):
    with pytest.raises(UnexpectedCharError):
        value(raw)


@pytest.mark.parametrize("src", ["foo = 1", "foo = 1   ", "foo = 1 # note", "foo = 1\n"])
def test_key_value_allows_trailing_whitespace_or_comment(src):
    k, v = key_value(src)

    assert k.as_string().strip() == "foo"
    assert v == 1


@pytest.mark.parametrize("src", ["foo = 1 bar", "foo = 1\nbar = 2"])
def test_key_value_rejects_extra_content(src):
    with pytest.raises(UnexpectedCharError):
        key_value(src)


def test_whitespace_and_newline_items():
    assert ws(" \t ").as_string() == " \t "
    assert nl().as_string() == "\n"


def test_multiline_comment_prefixes_every_line():
    doc = document()
    doc.add(comment("first\n\nlast"))
    doc.add("a", 1)

    rendered = doc.as_string()

    assert [line.strip() for line in rendered.splitlines()] == [
        "# first",
        "#",
        "# last",
        "a = 1",
    ]
    assert parse(rendered) == {"a": 1}


def test_registered_encoder_is_used_until_unregistered():
    class Custom:
        pass

    def encode_custom(obj, _parent=None, _sort_keys=False):
        if isinstance(obj, Custom):
            return string("custom")
        raise ConvertError("Not a Custom")

    try:
        assert register_encoder(encode_custom) is encode_custom
        assert dumps({"a": Custom()}) == 'a = "custom"\n'
    finally:
        unregister_encoder(encode_custom)

    with pytest.raises(ConvertError):
        item(Custom())


# Records what the code does now. Nothing in the project says it is right.
def test_unregistering_unknown_encoder_is_ignored():
    def never_registered(obj):
        return string("unused")

    assert unregister_encoder(never_registered) is None
