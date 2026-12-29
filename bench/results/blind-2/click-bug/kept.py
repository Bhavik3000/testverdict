import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text

RED = "\x1b[31m"
RESET = "\x1b[0m"


def test_measure_table_returns_widest_cell_per_column():
    rows = [("a", "long value"), (f"{RED}abc{RESET}", "x")]

    assert measure_table(rows) == (3, 10)


# Records what the code does now. Nothing in the project says it is right.
def test_iter_rows_pads_short_rows():
    assert list(iter_rows([("a",), ("b", "c")], 2)) == [("a", ""), ("b", "c")]


def test_wrap_text_applies_indents_within_width():
    result = wrap_text(
        "aaa bbb ccc", width=7, initial_indent="> ", subsequent_indent="  "
    )

    assert result == "> aaa\n  bbb\n  ccc"


def test_wrap_text_ignores_ansi_codes_in_width():
    text = f"{RED}aaa{RESET} {RED}bbb{RESET}"

    assert wrap_text(text, width=7) == text


def test_wrap_text_keeps_paragraphs_separate():
    result = wrap_text("one\ntwo\n\nthree\nfour", width=40, preserve_paragraphs=True)

    assert result == "one two\n\nthree four"


def test_wrap_text_does_not_rewrap_marked_block():
    result = wrap_text("\b\naa\nbb\n\ncc\ndd", width=40, preserve_paragraphs=True)

    assert result == "aa\nbb\n\ncc dd"


@pytest.mark.parametrize(("columns", "expected"), [(200, 78), (70, 68)])
def test_default_width_follows_terminal(monkeypatch, columns, expected):
    monkeypatch.setattr(formatting, "FORCED_WIDTH", None)
    monkeypatch.setattr(
        shutil,
        "get_terminal_size",
        lambda *args, **kwargs: os.terminal_size((columns, 24)),
    )

    assert HelpFormatter().width == expected


def test_forced_width_is_used(monkeypatch):
    monkeypatch.setattr(formatting, "FORCED_WIDTH", 33)

    assert HelpFormatter().width == 33


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, "Usage: cli [OPTIONS] SRC\n"),
        ({"prefix": "Run: "}, "Run: cli [OPTIONS] SRC\n"),
    ],
)
def test_write_usage_prefix(kwargs, expected):
    formatter = HelpFormatter(width=60)

    formatter.write_usage("cli", "[OPTIONS] SRC", **kwargs)

    assert formatter.getvalue() == expected


def test_write_usage_wraps_args_beside_prefix():
    # "Usage: cli " is 11 columns, and the beside-prefix layout needs 20 more,
    # so 31 is the narrowest width that uses it.
    formatter = HelpFormatter(width=31)

    formatter.write_usage("cli", "AAAAAAAA BBBBBBBB CCCCCCCC")

    assert formatter.getvalue() == (
        "Usage: cli AAAAAAAA BBBBBBBB\n           CCCCCCCC\n"
    )


def test_write_usage_long_prog_moves_args_to_next_line():
    formatter = HelpFormatter(width=30)
    prog = "a-very-long-program-name"

    formatter.write_usage(prog, "[OPTIONS]")

    lines = formatter.getvalue().splitlines()
    assert [line.rstrip() for line in lines] == [
        f"Usage: {prog}",
        "           [OPTIONS]",
    ]


def test_write_text_indents_every_line_within_width():
    formatter = HelpFormatter(width=12)
    formatter.indent()

    formatter.write_text("aaaa bbbb cccc")

    assert formatter.getvalue() == "  aaaa bbbb\n  cccc\n"


def test_section_writes_paragraph_heading_and_indents():
    formatter = HelpFormatter(width=40)
    formatter.write_text("intro")

    with formatter.section("Options"):
        formatter.write_text("body")

    formatter.write_text("after")

    assert formatter.getvalue() == "intro\n\nOptions:\n  body\nafter\n"


def test_indentation_is_restored_after_error():
    formatter = HelpFormatter(width=40)

    with pytest.raises(RuntimeError):
        with formatter.indentation():
            raise RuntimeError("boom")

    formatter.write_heading("Next")
    assert formatter.getvalue() == "Next:\n"


# Records what the code does now. Nothing in the project says it is right.
def test_write_paragraph_on_empty_buffer_writes_nothing():
    formatter = HelpFormatter(width=40)

    formatter.write_paragraph()

    assert formatter.getvalue() == ""


def test_write_dl_uses_column_spacing():
    formatter = HelpFormatter(width=40)

    formatter.write_dl([("a", "x"), ("bbb", "y")], col_spacing=4)

    assert formatter.getvalue() == "a      x\nbbb    y\n"


def test_write_dl_term_wider_than_col_max_breaks_line():
    formatter = HelpFormatter(width=40)

    formatter.write_dl([("short", "A"), ("averylongterm", "B")], col_max=5)

    assert formatter.getvalue() == "short  A\naverylongterm\n       B\n"


# Records what the code does now. Nothing in the project says it is right.
def test_write_dl_empty_description():
    formatter = HelpFormatter(width=40)

    formatter.write_dl([("a", ""), ("b", "text")])

    assert formatter.getvalue() == "a\nb  text\n"


def test_write_dl_rejects_three_columns(monkeypatch):
    monkeypatch.setattr("click.formatting.FORCED_WIDTH", None)
    monkeypatch.setenv("COLUMNS", "120")

    # Built outside pytest.raises so setup errors cannot satisfy it.
    assert HelpFormatter().width == 78
    formatter = HelpFormatter(width=40)
    assert formatter.width == 40

    with pytest.raises(TypeError):
        formatter.write_dl([("a", "b", "c")])

    # A two column list is accepted; an empty term has no width of its own,
    # so only the column spacing comes before the value.
    formatter.write_dl([("", "x")], col_spacing=2)
    assert formatter.getvalue() == "  x\n"


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (["--foo", "-f"], ("-f, --foo", False)),
        (["/f"], ("/f", True)),
    ],
)
def test_join_options(options, expected):
    assert join_options(options) == expected
