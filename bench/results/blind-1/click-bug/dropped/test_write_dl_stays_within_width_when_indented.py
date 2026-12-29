import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text


def test_write_dl_stays_within_width_when_indented():
    # Fails because of a module bug: write_dl does not subtract current_indent
    # from the width available to the second column.
    formatter = HelpFormatter(width=40)

    for _ in range(3):
        formatter.indent()

    formatter.write_dl([("-a", "x " * 60)])

    assert max(len(line) for line in formatter.getvalue().splitlines()) <= 40
