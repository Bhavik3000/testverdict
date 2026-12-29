import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text


# Records what the code does now. Nothing in the project says it is right.
def test_measure_table_returns_max_width_per_column():
    rows = [("a", "bbbb"), ("ccc", "d")]

    assert measure_table(rows) == (3, 4)


# Records what the code does now. Nothing in the project says it is right.
def test_iter_rows_pads_short_rows():
    assert list(iter_rows([("a",), ("b", "c")], 2)) == [("a", ""), ("b", "c")]


def test_wrap_text_applies_indents_within_width():
    result = wrap_text(
        "aaaa bbbb cccc", width=11, initial_indent="> ", subsequent_indent="  "
    )

    assert result == "> aaaa bbbb\n  cccc"


@pytest.mark.parametrize(
    ("text", "indent"),
    [
        ("\x1b[31maaaa\x1b[0m bbbb", ""),
        ("aaaa bbbb", "\x1b[32m\x1b[0m"),
    ],
)
def test_wrap_text_ignores_ansi_codes_in_width(text, indent):
    result = wrap_text(text, width=9, initial_indent=indent)

    assert result == indent + text


def test_wrap_text_preserves_paragraphs():
    result = wrap_text("one\ntwo\n\nthree", width=40, preserve_paragraphs=True)

    assert result == "one two\n\nthree"


def test_wrap_text_does_not_rewrap_marked_block():
    result = wrap_text("\b\nfoo\nbar baz", width=40, preserve_paragraphs=True)

    assert result == "foo\nbar baz"


# Records what the code does now. Nothing in the project says it is right.
def test_wrap_text_keeps_paragraph_indentation():
    result = wrap_text(
        "intro\n\n    aaaa bbbb cccc", width=14, preserve_paragraphs=True
    )

    assert result == "intro\n\n    aaaa bbbb\n    cccc"


@pytest.mark.parametrize(
    ("columns", "kwargs", "expected"),
    [
        (200, {}, 78),
        (60, {}, 58),
        (200, {"max_width": 100}, 98),
        (20, {}, 50),
    ],
)
def test_formatter_default_width(monkeypatch, columns, kwargs, expected):
    monkeypatch.setattr(formatting, "FORCED_WIDTH", None)
    monkeypatch.setattr(
        shutil,
        "get_terminal_size",
        lambda *args, **kw: os.terminal_size((columns, 24)),
    )

    assert HelpFormatter(**kwargs).width == expected


def test_formatter_uses_forced_width(monkeypatch):
    monkeypatch.setattr(formatting, "FORCED_WIDTH", 33)

    assert HelpFormatter().width == 33


def test_write_usage_wraps_args_beside_prefix():
    formatter = HelpFormatter(width=40)

    formatter.write_usage("prog", "aaaaaaaaaa bbbbbbbbbb cccccccccc")

    assert formatter.getvalue() == (
        "Usage: prog aaaaaaaaaa bbbbbbbbbb\n            cccccccccc\n"
    )


def test_write_usage_long_prefix_moves_args_to_next_line():
    formatter = HelpFormatter(width=30)

    formatter.write_usage("a-very-long-program-name", "ARGS")

    assert formatter.getvalue() == (
        "Usage: a-very-long-program-name \n           ARGS\n"
    )


def test_write_text_indents_and_keeps_paragraphs():
    formatter = HelpFormatter(width=40)

    with formatter.indentation():
        formatter.write_text("one\ntwo\n\nthree")

    assert formatter.getvalue() == "  one two\n\n  three\n"


def test_sections_are_separated_and_indented():
    formatter = HelpFormatter(width=40)

    with formatter.section("First"):
        formatter.write_text("a")

    with formatter.section("Second"):
        formatter.write_text("b")

    assert formatter.getvalue() == "First:\n  a\n\nSecond:\n  b\n"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("use_section", [True, False])
def test_indentation_is_restored_after_error(use_section, monkeypatch):
    monkeypatch.setattr("click.formatting.FORCED_WIDTH", None)
    monkeypatch.setattr(
        "shutil.get_terminal_size", lambda *args, **kwargs: os.terminal_size((200, 24))
    )

    # A wide terminal gives the clamped default width.
    assert HelpFormatter().width == 78

    formatter = HelpFormatter(width=40)
    assert formatter.width == 40
    context = formatter.section("S") if use_section else formatter.indentation()

    with pytest.raises(RuntimeError):
        with context:
            raise RuntimeError("boom")

    assert formatter.current_indent == 0
    # Nothing precedes the first heading, so no blank line is written.
    assert formatter.getvalue() == ("S:\n" if use_section else "")


def test_write_dl_aligns_second_column():
    formatter = HelpFormatter(width=40)

    formatter.write_dl([("-a", "first"), ("--long", "second")])

    assert formatter.getvalue() == "-a      first\n--long  second\n"


def test_write_dl_wraps_long_description_under_second_column():
    formatter = HelpFormatter(width=30)

    formatter.write_dl([("-a", "aaaaaaaaaa bbbbbbbbbb cccccccccc")])

    assert formatter.getvalue() == "-a  aaaaaaaaaa bbbbbbbbbb\n    cccccccccc\n"


def test_write_dl_term_wider_than_col_max_breaks_line():
    formatter = HelpFormatter(width=40)

    formatter.write_dl([("--very-long", "help")], col_max=5)

    assert formatter.getvalue() == "--very-long\n       help\n"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("description", ["", "   "])
def test_write_dl_blank_description_writes_only_term(description):
    formatter = HelpFormatter(width=40)

    formatter.write_dl([("-a", description)])

    assert formatter.getvalue().rstrip() == "-a"
    assert formatter.getvalue().endswith("\n")


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize("rows", [[("a",)], [("a", "b", "c")]])
def test_write_dl_rejects_wrong_column_count(rows):
    formatter = HelpFormatter(width=40)

    with pytest.raises(TypeError, match="Expected two columns"):
        formatter.write_dl(rows)


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (["--verbose", "-v"], ("-v, --verbose", False)),
        (["/debug"], ("/debug", True)),
        (["--help", "/?"], ("/?, --help", True)),
    ],
)
def test_join_options(options, expected):
    assert join_options(options) == expected
