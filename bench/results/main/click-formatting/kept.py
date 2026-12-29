import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text


def test_measure_table_uses_widest_visible_cell():
    rows = [("a", "bbbb"), ("\x1b[31mccc\x1b[0m", "d")]
    assert measure_table(rows) == (3, 4)


def test_iter_rows_pads_short_rows():
    assert list(iter_rows([("a",), ("b", "c")], 2)) == [("a", ""), ("b", "c")]


@pytest.mark.parametrize(
    ("text", "width", "expected"),
    [
        ("aaa bbb ccc", 7, "aaa bbb\nccc"),
        ("use --dry-run", 8, "use\n--dry-run"),
        ("a abcdefghij b", 5, "a\nabcdefghij\nb"),
        ("\x1b[31maaa\x1b[0m bbb", 7, "\x1b[31maaa\x1b[0m bbb"),
    ],
)
def test_wrap_text_line_breaking(text, width, expected):
    assert wrap_text(text, width=width) == expected


def test_wrap_text_applies_initial_and_subsequent_indent():
    result = wrap_text(
        "aaa bbb ccc", width=6, initial_indent="> ", subsequent_indent="  "
    )
    assert result == "> aaa\n  bbb\n  ccc"


def test_wrap_text_two_empty_lines_separate_paragraphs():
    result = wrap_text("one\ntwo\n\n\nthree", preserve_paragraphs=True)
    assert result == "one two\n\nthree"


def test_wrap_text_backspace_block_is_not_rewrapped():
    result = wrap_text(
        "\b\none   two three four\nfive", width=8, preserve_paragraphs=True
    )
    assert result == "one   two three four\nfive"


# Records what the code does now. Nothing in the project says it is right.
def test_wrap_text_keeps_paragraph_indentation():
    result = wrap_text("  aaa bbb ccc", width=9, preserve_paragraphs=True)
    assert result == "  aaa bbb\n  ccc"


# Records what the code does now. Nothing in the project says it is right.
@pytest.mark.parametrize(
    ("columns", "max_width", "expected"),
    [(200, None, 78), (70, None, 68), (200, 100, 98), (20, None, 50)],
)
def test_formatter_width_from_terminal(monkeypatch, columns, max_width, expected):
    monkeypatch.setattr(formatting, "FORCED_WIDTH", None)
    monkeypatch.setattr(
        shutil, "get_terminal_size", lambda *a, **kw: os.terminal_size((columns, 24))
    )
    assert HelpFormatter(max_width=max_width).width == expected


def test_formatter_forced_width(monkeypatch):
    monkeypatch.setattr(formatting, "FORCED_WIDTH", 33)
    assert HelpFormatter().width == 33


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ("", "Usage: p\n"),
        ("[OPTIONS]", "Usage: p [OPTIONS]\n"),
        (
            "aaaa bbbb cccc dddd eeee",
            "Usage: p aaaa bbbb cccc dddd\n         eeee\n",
        ),
    ],
)
def test_write_usage(args, expected):
    formatter = HelpFormatter(width=30)
    formatter.write_usage("p", args)
    assert formatter.getvalue() == expected


def test_write_usage_long_prefix_moves_args_to_next_line():
    formatter = HelpFormatter(width=30)
    formatter.write_usage("a-very-long-program", "ARGS", prefix="Run: ")
    first, second = formatter.getvalue().splitlines()
    assert first.rstrip() == "Run: a-very-long-program"
    assert second.startswith(" ")
    assert second.strip() == "ARGS"


def test_sections_write_headings_paragraphs_and_indentation():
    formatter = HelpFormatter(width=40)
    with formatter.section("Outer"):
        formatter.write_text("body")
        with formatter.section("Inner"):
            formatter.write_text("deep")
    formatter.write_text("after")
    assert formatter.getvalue() == (
        "Outer:\n  body\n\n  Inner:\n    deep\nafter\n"
    )


# Records what the code does now. Nothing in the project says it is right.
def test_indentation_is_restored_after_error():
    formatter = HelpFormatter(indent_increment=3, width=40)
    with pytest.raises(RuntimeError):
        with formatter.indentation():
            assert formatter.current_indent == 3
            raise RuntimeError("boom")
    assert formatter.current_indent == 0


def test_write_text_rewraps_within_width_at_current_indent():
    formatter = HelpFormatter(width=10)
    with formatter.indentation():
        formatter.write_text("aaa\nbbb ccc")
    assert formatter.getvalue() == "  aaa bbb\n  ccc\n"


def test_write_dl_aligns_columns_and_handles_empty_value():
    formatter = HelpFormatter(width=40)
    formatter.write_dl([("-a", "first"), ("--long", "second"), ("-e", "")])
    assert formatter.getvalue() == "-a      first\n--long  second\n-e\n"


def test_write_dl_term_wider_than_col_max_and_continuation():
    formatter = HelpFormatter(width=20)
    formatter.write_dl([("--very-long", "aaaa bbbb cccc")], col_max=5)
    assert formatter.getvalue() == "--very-long\n       aaaa bbbb\n       cccc\n"


@pytest.mark.parametrize("rows", [[("a",)], [("a", "b", "c")]])
def test_write_dl_rejects_wrong_column_count(rows):
    explicit = HelpFormatter(width=40)
    default = HelpFormatter()
    assert explicit.width == 40

    # Match the message so that an unrelated TypeError does not count.
    for formatter in (explicit, default):
        with pytest.raises(TypeError, match="Expected two columns"):
            formatter.write_dl(rows)

    # A valid two item row is accepted. An empty term takes no width, so only
    # the column spacing comes before the value.
    valid = HelpFormatter(width=40)
    valid.write_dl([("", "x")], col_spacing=2)
    assert valid.getvalue() == "  x\n"


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (["--verbose", "-v"], ("-v, --verbose", False)),
        (["/debug"], ("/debug", True)),
        (["--aa", "--bb"], ("--aa, --bb", False)),
    ],
)
def test_join_options(options, expected):
    assert join_options(options) == expected
