import os
import shutil

import pytest

from click import formatting
from click.formatting import HelpFormatter
from click.formatting import iter_rows
from click.formatting import join_options
from click.formatting import measure_table
from click.formatting import wrap_text


def test_wrap_text_single_empty_line_does_not_split_paragraphs():
    # The docstring defines paragraphs by "two empty lines", but a single empty
    # line currently splits them. If the wording means two line breaks, the
    # docstring should be reworded and this expectation revisited.
    result = wrap_text("one\n\ntwo", preserve_paragraphs=True)
    assert result.split() == ["one", "two"]
    assert "\n\n" not in result
