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
    formatter = HelpFormatter(width=60)

    with formatter.indentation():
        formatter.write_usage("prog", "ARGS")

    assert formatter.getvalue() == "  Usage: prog ARGS\n"
