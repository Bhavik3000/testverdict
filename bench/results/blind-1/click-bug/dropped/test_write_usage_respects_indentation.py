import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text


def test_write_usage_respects_indentation():
    # Fails because of a module bug: write_usage uses current_indent as the
    # right-align width of the prefix instead of adding leading spaces.
    formatter = HelpFormatter(width=60)

    with formatter.indentation():
        formatter.write_usage("prog", "ARGS")

    assert formatter.getvalue() == "  Usage: prog ARGS\n"
