import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text


def test_write_dl_nested_respects_width():
    formatter = HelpFormatter(width=40)
    with formatter.indentation():
        with formatter.indentation():
            formatter.write_dl([("-x", "a " * 60)])
    assert max(len(line) for line in formatter.getvalue().splitlines()) <= 40
