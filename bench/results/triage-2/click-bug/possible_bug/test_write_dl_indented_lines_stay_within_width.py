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


def test_write_dl_indented_lines_stay_within_width():
    formatter = HelpFormatter(indent_increment=10, width=40)

    with formatter.indentation():
        formatter.write_dl([("a", "word " * 30)])

    lines = formatter.getvalue().splitlines()
    assert max(len(line) for line in lines) <= 40
