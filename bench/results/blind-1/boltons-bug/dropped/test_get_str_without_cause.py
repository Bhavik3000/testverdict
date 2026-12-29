import sys
import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


def _raise_zero_division():
    return 1 / 0


def test_get_str_without_cause():
    # Module bug: get_str() reads root_cause, which is only set when there
    # is a cause.
    err = MathError('plain failure')

    assert 'plain failure' in err.get_str()
