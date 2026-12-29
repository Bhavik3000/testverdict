import sys
import traceback

import pytest

from boltons.excutils import ExceptionCauseMixin, MathError, main


class_under_test = ExceptionCauseMixin


def _fail():
    raise ValueError('boom')


def _wrap_handled(*args):
    try:
        _fail()
    except ValueError as exc:
        return MathError(exc, *args), exc


@pytest.mark.parametrize('args, expected', [
    (('msg',), 'msg (caused by ValueError: boom)'),
    ((), 'caused by ValueError: boom'),
])
def test_str_when_cause_was_never_raised(args, expected):
    # Fails due to a module bug: full_trace is never set for a cause that
    # was not raised, so __str__ raises AttributeError.
    wrapped = MathError(ValueError('boom'), *args)

    assert str(wrapped).strip() == expected
