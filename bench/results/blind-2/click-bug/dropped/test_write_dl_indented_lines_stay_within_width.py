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
    # Left failing on purpose: this is a bug in the module, not in the test.
    # write_dl does not subtract current_indent when it computes the wrap
    # width (text_width = max(self.width - first_col - 2, 10)), yet it still
    # prefixes each line with that indent, so lines run past the set width.
    formatter = HelpFormatter(indent_increment=10, width=40)

    with formatter.indentation():
        formatter.write_dl([("a", "word " * 30)])

    lines = formatter.getvalue().splitlines()
    assert max(len(line) for line in lines) <= 40
